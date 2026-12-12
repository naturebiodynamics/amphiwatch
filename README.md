# AmphiWatch

Veille météorologique open source et automatisée pour anticiper les migrations nocturnes d'amphibiens.  
Initié par **Nature Biodynamics**, propulsé par **Open-Meteo** (modèles haute résolution AROME, ICON, UKMO) et **GitHub Actions**.

> **Avertissement déontologique :** Cet outil estime une *probabilité météorologique* de déplacement nocturne. Il complète la connaissance terrain sans la remplacer. Les amphibiens sont des espèces protégées : intervenez uniquement dans un cadre autorisé ou en sauvetage d'urgence, avec gilet haute visibilité, lampe, et à mains propres et humides.

## Ce que fait AmphiWatch

* **Modèle écologique documenté :** 4 profils réutilisables (plaine, piémont/montagne, salamandre d'automne, méditerranéen) basés sur la photopériode dynamique, le dégel sur 3 jours, la température crépusculaire, la pluie, l'humidité et un veto vent.
* **Alertes anti-fatigue :** 1 seul message par épisode migratoire (couvrant J0 et J+1), escalade uniquement en cas de Pic Majeur, hystérésis de 2 nuits calmes et point calme espacé en début de saison.
* **Respect du RGPD et du SINP :** aucune adresse email ni secret dans le dépôt public, coordonnées floutées à 2 décimales (~1,1 km) et validées automatiquement à chaque Pull Request.
* **Multi-canaux sans serveur :** notifications push autonomes via [ntfy.sh](https://ntfy.sh) (abonnés illimités sans inscription), webhooks Discord et emails BCC via Resend pour les coordinateurs.

## Documentation scientifique

L'ensemble des seuils, profils, règles anti-fatigue et références bibliographiques est détaillé dans [METHODOLOGIE_SEUILS.md](METHODOLOGIE_SEUILS.md).

## Suivre un site ou ajouter le vôtre

* **Recevoir les alertes d'un site existant :** consultez son champ `ntfy_topic` dans le dossier [`sites/`](sites/) et abonnez-vous gratuitement sur l'application mobile ou web [ntfy.sh](https://ntfy.sh).
* **Ajouter un nouveau site (3 minutes) :** dupliquez un fichier dans `sites/<votre_id>.json` via une Pull Request (coordonnées arrondies à 2 décimales, zéro email en clair). Le script `validate_config.py` vérifie automatiquement la conformité de votre configuration. La marche à suivre complète figure dans [METHODOLOGIE_SEUILS.md](METHODOLOGIE_SEUILS.md).

## Exécution et tests en local

```bash
pip install requests tzdata
python validate_config.py
python -m unittest test_robot.py
DRY_RUN=1 FORCE_RUN=1 python robot.py
```

## Licences et paternité

* **Code source (`*.py`, `.github/workflows/`) :** licence **[GNU AGPL-3.0](LICENSE)** (libre d'utilisation, de modification et de fork, avec partage à l'identique en cas de mise en service et attribution obligatoire à **Nature Biodynamics**, art. L. 121-1 du Code de la propriété intellectuelle).
* **Profils scientifiques, configurations et documentation (`profils.json`, `i18n.json`, `sites/*.json`, `README.md`, `METHODOLOGIE_SEUILS.md`) :** licence **[CC BY-SA 4.0](LICENSE-DATA)** ([résumé de la licence](https://creativecommons.org/licenses/by-sa/4.0/deed.fr)).
* **Données météo :** [Open-Meteo](https://open-meteo.com/) (**CC BY 4.0**).