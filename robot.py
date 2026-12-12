import glob
import json
import os
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

PROFILS_FILE = "profils.json"
I18N_FILE = "i18n.json"
SITES_GLOB = "sites/*.json"
STATE_FILE = "data_branch/etat_amphiwatch.json"


def charger_json(chemin, defaut=None):
    if not os.path.exists(chemin):
        return {} if defaut is None else defaut
    with open(chemin, "r", encoding="utf-8") as f:
        return json.load(f)


def sauvegarder_json(chemin, donnees):
    dossier = os.path.dirname(chemin)
    if dossier:
        os.makedirs(dossier, exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(donnees, f, indent=2, ensure_ascii=False)


def deep_merge(base, overrides):
    res = json.loads(json.dumps(base))
    for k, v in (overrides or {}).items():
        if isinstance(v, dict) and isinstance(res.get(k), dict):
            res[k] = deep_merge(res[k], v)
        else:
            res[k] = v
    return res


def mmdd_dans_intervalle(mmdd, debut, fin):
    if not debut or not fin:
        return False
    return (debut <= mmdd <= fin) if debut <= fin else (mmdd >= debut or mmdd <= fin)


def get_phase(dt_date, cfg_saison):
    mmdd = dt_date.strftime("%m-%d")
    if mmdd_dans_intervalle(mmdd, cfg_saison["debut_veille"], cfg_saison["fin_veille"]):
        return "veille_active"
    prep = cfg_saison.get("debut_preparation")
    if prep and mmdd_dans_intervalle(mmdd, prep, cfg_saison["debut_veille"]) and mmdd != cfg_saison["debut_veille"]:
        return "preparation"
    return "hors_saison"


def doit_executer_site(now_utc, tz_name, heure_cible, derniere_date_eval, fenetre_h=3, force=False):
    dt_local = now_utc.astimezone(ZoneInfo(tz_name))
    if force:
        return True, dt_local
    if str(dt_local.date()) == derniere_date_eval:
        return False, dt_local
    ecart = (dt_local.hour - heure_cible) % 24
    return (0 <= ecart < fenetre_h), dt_local


def recuperer_meteo(lat, lon, tz_name):
    tz_q = urllib.parse.quote(tz_name, safe="")
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&hourly=temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m"
        "&daily=sunset,daylight_duration"
        "&wind_speed_unit=kmh"
        f"&timezone={tz_q}"
        "&timeformat=unixtime"
        "&past_days=3&forecast_days=3"
    )
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    return r.json()


def _moyenne(valeurs):
    propres = [v for v in valeurs if v is not None]
    if not propres:
        raise ValueError("Série météo vide.")
    return sum(propres) / len(propres)


def _somme(valeurs):
    return sum(v for v in valeurs if v is not None)


def extraire_metriques_soiree(meteo_json, jour_offset=0):
    """Extrait les métriques en unixtime + ZoneInfo (100% immunisé contre les changements d'heure)."""
    tz = ZoneInfo(meteo_json["timezone"])
    hourly = meteo_json["hourly"]
    daily = meteo_json["daily"]

    h_times = hourly["time"]
    h_dts = [datetime.fromtimestamp(ts, tz=tz) for ts in h_times]
    temps = hourly["temperature_2m"]
    rains = hourly["precipitation"]
    rhs = hourly["relative_humidity_2m"]
    winds = hourly["wind_speed_10m"]

    idx_jour = 3 + jour_offset
    date_jour = datetime.fromtimestamp(daily["time"][idx_jour], tz=tz).date()
    sunset_ts = daily["sunset"][idx_jour]
    sunset_dt = datetime.fromtimestamp(sunset_ts, tz=tz)
    jour_h = round(daily["daylight_duration"][idx_jour] / 3600.0, 2)

    idx_sunset = min(range(len(h_times)), key=lambda i: abs(h_times[i] - sunset_ts))

    moyennes_3j = []
    for delta in (3, 2, 1):
        d_cible = date_jour - timedelta(days=delta)
        vals = [t for dt, t in zip(h_dts, temps) if dt.date() == d_cible and t is not None]
        moyennes_3j.append(_moyenne(vals))

    sl_crep = slice(idx_sunset, idx_sunset + 5)
    t_crep = [t for t in temps[sl_crep] if t is not None]
    w_crep = [w for w in winds[sl_crep] if w is not None]

    return {
        "date_soir": str(date_jour),
        "coucher_soleil": sunset_dt.strftime("%H:%M"),
        "duree_jour_h": jour_h,
        "t_moy_3j_min": round(min(moyennes_3j), 1),
        "t_crepuscule": round(_moyenne(t_crep), 1),
        "t_min_soiree": round(min(t_crep), 1),
        "hr_soiree": round(_moyenne(rhs[sl_crep])),
        "vent_max_soiree": round(max(w_crep), 1),
        "pluie_soiree_mm": round(_somme(rains[max(0, idx_sunset - 2):idx_sunset + 5]), 1),
        "pluie_fin_nuit_mm": round(_somme(rains[idx_sunset + 5:idx_sunset + 12]), 1),
        "pluie_24h_mm": round(_somme(rains[max(0, idx_sunset - 19):idx_sunset + 5]), 1),
        "pluie_48h_mm": round(_somme(rains[max(0, idx_sunset - 43):idx_sunset + 5]), 1),
    }


def evaluer_nuit(m, cfg_profil, tr):
    seuils = cfg_profil["seuils"]
    s_mod = seuils["modere"]
    s_pic = seuils["pic_majeur"]
    motifs = tr["motifs"]

    j_min = cfg_profil["saison"].get("duree_jour_min_h", 0.0)
    if j_min > 0 and m["duree_jour_h"] < j_min:
        return 0, motifs["photoperiode"].format(jour_h=m["duree_jour_h"], seuil=j_min), False

    if m["t_moy_3j_min"] < seuils["t_moy_3j_min_degel"]:
        return 0, motifs["degel"].format(t3j=m["t_moy_3j_min"], seuil=seuils["t_moy_3j_min_degel"]), False

    if m["t_crepuscule"] < s_mod["t_crepuscule_min"] or m["t_min_soiree"] < s_mod["t_nuit_min_veto"]:
        return 0, motifs["froid"].format(t_crep=m["t_crepuscule"], t_min=m["t_min_soiree"]), False

    if m["vent_max_soiree"] > s_mod["vent_max_kmh"]:
        return 0, motifs["vent"].format(vent=m["vent_max_soiree"], seuil=s_mod["vent_max_kmh"]), False

    if (
        m["t_moy_3j_min"] >= s_pic["t_moy_3j_min"]
        and s_pic["t_crepuscule_min"] <= m["t_crepuscule"] <= s_pic["t_crepuscule_max_optimal"]
        and m["pluie_soiree_mm"] >= s_pic["pluie_soiree_min_mm"]
        and m["pluie_24h_mm"] <= s_pic["pluie_24h_max_deluge_mm"]
        and m["hr_soiree"] >= s_pic["hr_soiree_min_pct"]
        and m["vent_max_soiree"] <= s_pic["vent_max_kmh"]
    ):
        return 2, motifs["pic"], False

    humide = (
        (m["pluie_soiree_mm"] >= s_mod["pluie_soiree_min_mm"] and m["hr_soiree"] >= s_mod["hr_avec_pluie_min_pct"])
        or (m["pluie_48h_mm"] >= s_mod["pluie_48h_humide_mm"] and m["hr_soiree"] >= s_mod["hr_soiree_min_pct"])
    )
    if humide:
        return 1, motifs["favorable"], False

    if m["pluie_fin_nuit_mm"] >= s_mod["pluie_fin_nuit_min_mm"]:
        return 1, motifs["matin"].format(pluie_fin=m["pluie_fin_nuit_mm"]), True

    return 0, motifs["sec"].format(pluie=m["pluie_soiree_mm"], hr=m["hr_soiree"]), False


def decider_notification(etat_site, niv_j0, niv_j1, aujourd_hui, cfg_psy, cfg_saison):
    etat = dict(etat_site)
    niv_prec = etat.get("niveau_episode", 0)
    niv_fenetre = max(niv_j0, niv_j1)
    nuits_calmes = etat.get("nuits_calmes_consecutives", 0)

    def jours_depuis(cle):
        val = etat.get(cle)
        return (aujourd_hui - date.fromisoformat(val)).days if val else 9999

    type_msg = None
    if niv_fenetre > 0:
        etat["nuits_calmes_consecutives"] = 0
        if niv_prec == 0:
            if jours_depuis("date_derniere_alerte") * 24 >= cfg_psy["cooldown_alerte_heures"] or niv_fenetre == 2:
                type_msg = "PIC_MAJEUR" if niv_fenetre == 2 else "ALERTE_MODEREE"
                etat["niveau_episode"] = niv_fenetre
                etat["nb_episodes_saison"] = etat.get("nb_episodes_saison", 0) + 1
                etat["date_derniere_alerte"] = str(aujourd_hui)
                etat["date_dernier_mail"] = str(aujourd_hui)
        elif niv_fenetre == 2 and niv_prec == 1:
            type_msg = "ESCALADE_PIC_MAJEUR"
            etat["niveau_episode"] = 2
            etat["date_derniere_alerte"] = str(aujourd_hui)
            etat["date_dernier_mail"] = str(aujourd_hui)
    else:
        if niv_prec > 0:
            nuits_calmes += 1
            etat["nuits_calmes_consecutives"] = nuits_calmes
            if nuits_calmes >= cfg_psy["nuits_calmes_pour_fin_episode"]:
                etat["niveau_episode"] = 0
                etat["nuits_calmes_consecutives"] = 0
                if cfg_psy.get("envoyer_fin_episode", True):
                    type_msg = "FIN_EPISODE"
                    etat["date_derniere_alerte"] = str(aujourd_hui)
                    etat["date_dernier_mail"] = str(aujourd_hui)
        else:
            avant_premier = (
                not cfg_psy.get("heartbeat_uniquement_avant_premier_episode", True)
                or etat.get("nb_episodes_saison", 0) == 0
            )
            fin_imp = cfg_saison.get("fin_fenetre_impatience")
            mmdd = aujourd_hui.strftime("%m-%d")
            if avant_premier and fin_imp and mmdd_dans_intervalle(mmdd, cfg_saison["debut_veille"], fin_imp):
                if jours_depuis("date_dernier_mail") >= cfg_psy["heartbeat_silence_jours"]:
                    type_msg = "HEARTBEAT_CALME"
                    etat["date_dernier_mail"] = str(aujourd_hui)

    return type_msg, etat


def construire_message(type_msg, site, m0, r0, m1, r1, tr, cfg_psy):
    sujet = tr["titres"][type_msg].format(nom=site["nom"])
    lignes = [
        f"{site['nom']} ({', '.join(site.get('especes_cibles', []))})",
        "",
        tr["ligne_metriques"].format(
            label=tr["ce_soir"], date=m0["date_soir"], coucher=m0["coucher_soleil"], jour_h=m0["duree_jour_h"],
            niv=r0[0], motif=r0[1], t_crep=m0["t_crepuscule"], t_min=m0["t_min_soiree"], t3j=m0["t_moy_3j_min"],
            pluie=m0["pluie_soiree_mm"], pluie_fin=m0["pluie_fin_nuit_mm"], pluie_48h=m0["pluie_48h_mm"],
            hr=m0["hr_soiree"], vent=m0["vent_max_soiree"],
        ),
        tr["ligne_metriques"].format(
            label=tr["demain_soir"], date=m1["date_soir"], coucher=m1["coucher_soleil"], jour_h=m1["duree_jour_h"],
            niv=r1[0], motif=r1[1], t_crep=m1["t_crepuscule"], t_min=m1["t_min_soiree"], t3j=m1["t_moy_3j_min"],
            pluie=m1["pluie_soiree_mm"], pluie_fin=m1["pluie_fin_nuit_mm"], pluie_48h=m1["pluie_48h_mm"],
            hr=m1["hr_soiree"], vent=m1["vent_max_soiree"],
        ),
        "",
    ]
    if type_msg in ("ALERTE_MODEREE", "PIC_MAJEUR", "ESCALADE_PIC_MAJEUR"):
        lignes.append(tr["action_matin"] if (r0[2] or r1[2]) else tr["action_soir"])
        lignes.append(tr["anti_spam"])
        lignes.append(tr["securite"])
    elif type_msg == "HEARTBEAT_CALME":
        lignes.append(tr["heartbeat_msg"].format(jours=cfg_psy["heartbeat_silence_jours"]))
    elif type_msg == "FIN_EPISODE":
        lignes.append(tr["fin_msg"])

    lignes.append("")
    if site.get("lien_saisie"):
        lignes.append(tr["saisie"].format(url=site["lien_saisie"]))
    lignes.append(tr["pied"])
    return sujet, "\n".join(lignes)


def envoyer_notifications(sujet, corps, site, niveau=1):
    dry_run = os.getenv("DRY_RUN") == "1"
    canaux = site.get("canaux") or {}
    envoye = False

    # 1. Push ntfy.sh (recommandé : 1 requête = abonnés illimités, zéro email, zéro RGPD)
    ntfy_topic = canaux.get("ntfy_topic")
    if ntfy_topic and not dry_run:
        r = requests.post(
            "https://ntfy.sh",
            json={"topic": ntfy_topic, "title": sujet, "message": corps, "priority": 4 if niveau == 2 else 3},
            timeout=15,
        )
        r.raise_for_status()
        envoye = True

    # 2. Webhook Discord (URL stockée dans un secret GitHub)
    discord_secret = canaux.get("discord_webhook_secret")
    discord_url = os.getenv(discord_secret) if discord_secret else None
    if discord_url and not dry_run:
        r = requests.post(discord_url, json={"content": f"**{sujet}**\n{corps}"[:1950]}, timeout=15)
        r.raise_for_status()
        envoye = True

    # 3. Email Resend BCC (réservé aux coordinateurs, adresses séparées par virgules dans un secret GitHub)
    email_secret = canaux.get("email_secret")
    api_key = os.getenv("RESEND_API_KEY")
    dest_brut = os.getenv(email_secret) if email_secret else None
    dest = [e.strip() for e in dest_brut.split(",") if e.strip()] if dest_brut else []
    if dest and api_key and not dry_run:
        expediteur = os.getenv("RESEND_FROM") or "alerte@naturebiodynamics.com"
        r = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"from": expediteur, "to": [expediteur], "bcc": dest, "subject": sujet, "text": corps},
            timeout=15,
        )
        r.raise_for_status()
        envoye = True

    if not envoye:
        print(f"[SIMULATION] {sujet}\n{corps}\n---")


def executer():
    profils_cfg = charger_json(PROFILS_FILE)
    i18n_cfg = charger_json(I18N_FILE)
    etat_global = charger_json(STATE_FILE, defaut={})
    now_utc = datetime.now(timezone.utc)
    force = os.getenv("FORCE_RUN") == "1"

    for chemin in sorted(glob.glob(SITES_GLOB)):
        site = charger_json(chemin)
        if not site.get("actif", False):
            continue

        sid = site["id"]
        etat_site = etat_global.get(sid, {})
        ok, dt_local = doit_executer_site(
            now_utc, site["timezone"], site["heure_envoi_locale"], etat_site.get("derniere_date_eval"), force=force
        )
        if not ok:
            continue

        try:
            aujourd_hui = dt_local.date()
            cfg_profil = deep_merge(profils_cfg["profils"][site["profil"]], site.get("overrides"))
            cfg_psy = deep_merge(profils_cfg["psychologie_defaut"], site.get("psychologie"))
            tr = i18n_cfg[site["langue"]]
            phase = get_phase(aujourd_hui, cfg_profil["saison"])

            # 1. Transitions saisonnières
            if etat_site.get("phase") != phase:
                if phase == "preparation" and site.get("crapauduc_a_poser", False):
                    sujet = tr["titres"]["PREPARATION"].format(nom=site["nom"])
                    corps = f"{tr['prep_msg'].format(debut=cfg_profil['saison']['debut_preparation'])}\n\n{tr['pied']}"
                    envoyer_notifications(sujet, corps, site, niveau=1)
                elif phase == "veille_active":
                    sujet = tr["titres"]["OUVERTURE"].format(nom=site["nom"])
                    corps = (
                        f"{tr['ouverture_msg'].format(fin=cfg_profil['saison']['fin_veille'], profil=site['profil'], hb=cfg_psy['heartbeat_silence_jours'])}\n\n"
                        f"{tr['pied']}"
                    )
                    envoyer_notifications(sujet, corps, site, niveau=1)
                    etat_site.update({
                        "date_dernier_mail": str(aujourd_hui),
                        "niveau_episode": 0,
                        "nuits_calmes_consecutives": 0,
                        "nb_episodes_saison": 0,
                    })
                elif phase == "hors_saison" and etat_site.get("phase") == "veille_active":
                    sujet = tr["titres"]["CLOTURE"].format(nom=site["nom"])
                    corps = f"{tr['cloture_msg'].format(nb=etat_site.get('nb_episodes_saison', 0))}\n\n{tr['pied']}"
                    envoyer_notifications(sujet, corps, site, niveau=1)
                    etat_site["niveau_episode"] = 0
                etat_site["phase"] = phase

            # 2. Évaluation météo quotidienne en veille active
            if phase == "veille_active":
                meteo = recuperer_meteo(site["lat"], site["lon"], site["timezone"])
                m0 = extraire_metriques_soiree(meteo, 0)
                m1 = extraire_metriques_soiree(meteo, 1)
                r0 = evaluer_nuit(m0, cfg_profil, tr)
                r1 = evaluer_nuit(m1, cfg_profil, tr)

                type_msg, etat_site = decider_notification(
                    etat_site, r0[0], r1[0], aujourd_hui, cfg_psy, cfg_profil["saison"]
                )
                if type_msg:
                    sujet, corps = construire_message(type_msg, site, m0, r0, m1, r1, tr, cfg_psy)
                    envoyer_notifications(sujet, corps, site, niveau=max(r0[0], r1[0]))

                etat_site["derniere_eval"] = {
                    "date": str(aujourd_hui),
                    "niv_j0": r0[0],
                    "niv_j1": r1[0],
                    "t_crep_j0": m0["t_crepuscule"],
                    "pluie_j0": m0["pluie_soiree_mm"],
                }

            etat_site["derniere_date_eval"] = str(aujourd_hui)
            etat_global[sid] = etat_site
        except Exception as exc:
            print(f"[ERREUR] Site '{sid}' ignoré sur ce cycle : {exc}")

    sauvegarder_json(STATE_FILE, etat_global)


if __name__ == "__main__":
    executer()