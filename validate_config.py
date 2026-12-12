import glob
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

import robot


def valider_site(site, profils_cfg, i18n_cfg, nom_fichier=""):
    erreurs = []
    brut = json.dumps(site)

    # 1. Garde-fous RGPD et sécurité : aucune donnée personnelle ni secret dans les JSON publics
    if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", brut):
        erreurs.append("RGPD: adresse email en clair interdite dans sites/*.json (utilisez un nom de secret GitHub ou ntfy).")
    if "discord.com/api/webhooks/" in brut or "hooks.slack.com/" in brut or "re_" in brut and "resend" in brut.lower():
        erreurs.append("SECURITE: secret ou URL webhook détecté en clair (utilisez un nom de secret GitHub).")

    # 2. Champs obligatoires et cohérence
    for ch in ("id", "nom", "lat", "lon", "timezone", "profil", "langue", "heure_envoi_locale"):
        if ch not in site:
            erreurs.append(f"Champ obligatoire manquant : {ch}")

    if nom_fichier and site.get("id") and f"{site['id']}.json" != os.path.basename(nom_fichier):
        erreurs.append(f"Le nom de fichier doit correspondre à id='{site.get('id')}.json'.")
    if site.get("profil") not in profils_cfg["profils"]:
        erreurs.append(f"Profil inconnu : {site.get('profil')}")
    if site.get("langue") not in i18n_cfg:
        erreurs.append(f"Langue non supportée : {site.get('langue')}")

    try:
        ZoneInfo(site.get("timezone", ""))
    except Exception:
        erreurs.append(f"Fuseau horaire IANA invalide : {site.get('timezone')}")

    # 3. Floutage SINP : coordonnées arrondies à 2 décimales max (~1,1 km)
    for coord in ("lat", "lon"):
        val = site.get(coord)
        if not isinstance(val, (int, float)):
            erreurs.append(f"Coordonnée invalide : {coord}")
        elif abs(val - round(val, 2)) > 1e-6:
            erreurs.append(f"SINP: {coord}={val} trop précis (arrondir à 2 décimales max, ~1 km).")

    if isinstance(site.get("lat"), (int, float)) and not (-90 <= site["lat"] <= 90):
        erreurs.append("Latitude hors [-90, 90].")
    if isinstance(site.get("lon"), (int, float)) and not (-180 <= site["lon"] <= 180):
        erreurs.append("Longitude hors [-180, 180].")
    if not (isinstance(site.get("heure_envoi_locale"), int) and 0 <= site["heure_envoi_locale"] <= 23):
        erreurs.append("heure_envoi_locale doit être un entier entre 0 et 23.")

    topic = (site.get("canaux") or {}).get("ntfy_topic")
    if topic is not None and not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", str(topic)):
        erreurs.append("canaux.ntfy_topic doit contenir 8 à 64 caractères alphanumériques/tirets.")

    # 4. Bornes scientifiques sur les overrides éventuels
    if site.get("profil") in profils_cfg["profils"]:
        profil = robot.deep_merge(profils_cfg["profils"][site["profil"]], site.get("overrides"))
        s = profil["seuils"]
        if not (0.0 <= s["modere"]["t_crepuscule_min"] <= 18.0):
            erreurs.append("Override aberrant : modere.t_crepuscule_min hors [0, 18]°C.")
        if s["pic_majeur"]["t_crepuscule_min"] < s["modere"]["t_crepuscule_min"]:
            erreurs.append("Override incohérent : pic_majeur.t_crepuscule_min < modere.t_crepuscule_min.")
        if not (50 <= s["modere"]["hr_soiree_min_pct"] <= 100):
            erreurs.append("Override aberrant : modere.hr_soiree_min_pct hors [50, 100]%.")
        if not (5.0 <= s["modere"]["vent_max_kmh"] <= 80.0):
            erreurs.append("Override aberrant : modere.vent_max_kmh hors [5, 80] km/h.")

    return erreurs


def main():
    profils_cfg = robot.charger_json(robot.PROFILS_FILE)
    i18n_cfg = robot.charger_json(robot.I18N_FILE)
    fichiers = sorted(glob.glob(robot.SITES_GLOB))
    if not fichiers:
        print("ERREUR : aucun fichier site trouvé dans sites/.")
        sys.exit(1)

    total_erreurs = 0
    for chemin in fichiers:
        site = robot.charger_json(chemin)
        errs = valider_site(site, profils_cfg, i18n_cfg, chemin)
        if errs:
            print(f"[ECHEC] {chemin} :")
            for e in errs:
                print(f"  - {e}")
            total_erreurs += len(errs)
        else:
            print(f"[OK] {chemin}")

    sys.exit(1 if total_erreurs else 0)


if __name__ == "__main__":
    main()