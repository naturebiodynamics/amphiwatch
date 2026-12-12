import glob
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

import robot
import validate_config


def fabriquer_meteo_unix(
    tz_name="Europe/Paris",
    start_date=date(2027, 3, 25),
    t_passe=6.0,
    t_j0=9.5,
    t_j1=9.5,
    pluie_j0=0.0,
    pluie_j0_fin_nuit=0.0,
    pluie_j1=0.0,
    hr_j0=88,
    hr_j1=85,
    vent_j0=10.0,
    vent_j1=10.0,
    jour_h=11.0,
):
    tz = ZoneInfo(tz_name)
    t0 = datetime(start_date.year, start_date.month, start_date.day, 0, 0, tzinfo=tz)
    start_ts = int(t0.timestamp())
    h_times = [start_ts + h * 3600 for h in range(6 * 24 + 2)]

    daily_dates = [start_date + timedelta(days=d) for d in range(6)]
    d_times = [int(datetime(d.year, d.month, d.day, 0, 0, tzinfo=tz).timestamp()) for d in daily_dates]
    sunsets = [int(datetime(d.year, d.month, d.day, 19, 0, tzinfo=tz).timestamp()) for d in daily_dates]
    daylights = [jour_h * 3600.0 for _ in daily_dates]

    temps, rains, rhs, winds = [], [], [], []
    for ts in h_times:
        dt = datetime.fromtimestamp(ts, tz=tz)
        d_idx = (dt.date() - start_date).days
        if d_idx < 3:
            temps.append(t_passe); rhs.append(80); winds.append(10.0); rains.append(0.0)
        elif d_idx == 3:
            temps.append(t_j0); rhs.append(hr_j0); winds.append(vent_j0)
            rains.append(pluie_j0 if dt.hour == 20 else 0.0)
        else:
            temps.append(t_j1); rhs.append(hr_j1); winds.append(vent_j1)
            if d_idx == 4 and dt.hour == 2:
                rains.append(pluie_j0_fin_nuit)
            elif d_idx == 4 and dt.hour == 20:
                rains.append(pluie_j1)
            else:
                rains.append(0.0)

    return {
        "timezone": tz_name,
        "hourly": {
            "time": h_times,
            "temperature_2m": temps,
            "precipitation": rains,
            "relative_humidity_2m": rhs,
            "wind_speed_10m": winds,
        },
        "daily": {"time": d_times, "sunset": sunsets, "daylight_duration": daylights},
    }


class TestAmphiWatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profils = robot.charger_json(robot.PROFILS_FILE)
        cls.i18n = robot.charger_json(robot.I18N_FILE)
        cls.psy = cls.profils["psychologie_defaut"]

    def test_tous_les_sites_du_depot_sont_valides(self):
        for fn in sorted(glob.glob(robot.SITES_GLOB)):
            errs = validate_config.valider_site(robot.charger_json(fn), self.profils, self.i18n, fn)
            self.assertEqual(errs, [], f"Site invalide {fn}: {errs}")

    def test_validateur_bloque_rgpd_sinp_et_overrides(self):
        base = {
            "id": "test_site", "nom": "Test", "lat": 43.64, "lon": 1.22,
            "timezone": "Europe/Paris", "profil": "plaine_printemps", "langue": "fr", "heure_envoi_locale": 12
        }
        self.assertTrue(validate_config.valider_site(dict(base, canaux={"email": "a@b.fr"}), self.profils, self.i18n))
        self.assertTrue(validate_config.valider_site(dict(base, lat=43.6414), self.profils, self.i18n))
        self.assertTrue(validate_config.valider_site(
            dict(base, overrides={"seuils": {"modere": {"t_crepuscule_min": 25.0}}}), self.profils, self.i18n
        ))

    def test_scheduler_multi_fuseaux_et_dst(self):
        # 28 mars 2027 10:25 UTC = 12:25 Europe/Paris (heure d'été) et 11:25 Europe/London
        now = datetime(2027, 3, 28, 10, 25, tzinfo=timezone.utc)
        ok_paris, _ = robot.doit_executer_site(now, "Europe/Paris", 12, None)
        ok_paris_dup, _ = robot.doit_executer_site(now, "Europe/Paris", 12, "2027-03-28")
        ok_london, _ = robot.doit_executer_site(now, "Europe/London", 11, None)
        self.assertTrue(ok_paris)
        self.assertFalse(ok_paris_dup)
        self.assertTrue(ok_london)

    def test_photoperiode_dynamique_et_dst_pic_majeur(self):
        p = self.profils["profils"]["plaine_printemps"]
        # Jour trop court (< 9h, ex. UK janvier) -> bloqué
        mj_court = fabriquer_meteo_unix(tz_name="Europe/London", pluie_j0=4.0, jour_h=8.4)
        niv_c, _, _ = robot.evaluer_nuit(robot.extraire_metriques_soiree(mj_court, 0), p, self.i18n["en"])
        self.assertEqual(niv_c, 0)
        # 28 mars 2027 (jour DST 23h) -> Pic Majeur validé
        mj_dst = fabriquer_meteo_unix(start_date=date(2027, 3, 25), pluie_j0=4.0, jour_h=12.5)
        niv_d, _, _ = robot.evaluer_nuit(robot.extraire_metriques_soiree(mj_dst, 0), p, self.i18n["fr"])
        self.assertEqual(niv_d, 2)

    def test_veto_vent_autan_et_pluie_fin_nuit(self):
        p = self.profils["profils"]["plaine_printemps"]
        mj_vent = fabriquer_meteo_unix(pluie_j0=1.0, vent_j0=48.0)
        self.assertEqual(robot.evaluer_nuit(robot.extraire_metriques_soiree(mj_vent, 0), p, self.i18n["fr"])[0], 0)
        mj_matin = fabriquer_meteo_unix(pluie_j0=0.0, pluie_j0_fin_nuit=3.5, hr_j0=75)
        niv, _, matin = robot.evaluer_nuit(robot.extraire_metriques_soiree(mj_matin, 0), p, self.i18n["fr"])
        self.assertEqual(niv, 1)
        self.assertTrue(matin)

    def test_heartbeat_uniquement_avant_premier_episode(self):
        saison = self.profils["profils"]["plaine_printemps"]["saison"]
        m_avant, _ = robot.decider_notification(
            {"niveau_episode": 0, "nb_episodes_saison": 0, "date_dernier_mail": "2027-01-10"},
            0, 0, date(2027, 1, 24), self.psy, saison
        )
        m_apres, _ = robot.decider_notification(
            {"niveau_episode": 0, "nb_episodes_saison": 1, "date_dernier_mail": "2027-02-20"},
            0, 0, date(2027, 3, 10), self.psy, saison
        )
        self.assertEqual(m_avant, "HEARTBEAT_CALME")
        self.assertIsNone(m_apres)

    def test_dry_run_aucun_appel_reseau(self):
        site = {"nom": "Test", "canaux": {"ntfy_topic": "nbio-test-topic", "email_secret": "DEST_TEST"}}
        with patch.dict(os.environ, {"DRY_RUN": "1", "RESEND_API_KEY": "fake", "DEST_TEST": "a@b.fr"}):
            with patch("requests.post") as mock_post:
                robot.envoyer_notifications("Sujet", "Corps", site, niveau=2)
                mock_post.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)