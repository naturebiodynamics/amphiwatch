# AmphiWatch (V2) — Méthodologie, licences et guide d'ajout de site

Outil open source de veille météorologique probabiliste pour anticiper les migrations nocturnes d'amphibiens.  
Initié par **Nature Biodynamics** — Météo : API publique **Open-Meteo** (`/v1/forecast`, sélection `best_match` intégrant AROME HD 1,5 km en France, ICON D2/EU en Europe centrale, UKMO 2 km au Royaume-Uni ; licence CC BY 4.0).

> **Avertissement déontologique :** Cet outil estime une *probabilité météorologique* de déplacement nocturne. Il complète — et ne remplace pas — la connaissance terrain. Les amphibiens sont des espèces intégralement protégées en France : ne les manipulez qu'en cadre autorisé/sauvetage d'urgence, à mains propres et humides, avec gilet haute visibilité.

---

## 1. Profils écologiques et justification des seuils

| Profil | Taxons cibles | Fenêtre & jour min | Dégel 3j | Crépuscule (mod. / pic) | Pluie & HR (mod. / pic) | Vent max |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `plaine_printemps` | *B. spinosus/bufo*, *R. dalmatina*, *T. marmoratus*, *L. helveticus* | `01-10` → `04-30` (jour >= 9 h) | >= 4,0 °C | >= 5 °C / 7–16 °C | >= 0,5 mm (ou 3 mm/48h) & 70–80 % / >= 2 mm (<= 25 mm/24h) & 85 % | 35 / 25 km/h |
| `piemont_montagne_printemps` | *R. temporaria*, *B. spinosus*, *S. salamandra* | `01-10` → `05-15` (jour >= 9 h) | >= 3,5 °C | >= 4,5 °C / 6,5–15 °C | Idem plaine | 35 / 25 km/h |
| `salamandre_automne` | *S. salamandra* | `09-15` → `12-15` (pas de seuil jour) | >= 2,0 °C | >= 4 °C / 7–14 °C | >= 1 mm (ou 5 mm/48h) & 80–85 % / >= 3 mm & 90 % | 30 / 20 km/h |
| `mediterraneen_chaud` | *P. cultripes*, *E. calamita*, *H. meridionalis* | `02-15` → `05-31` (jour >= 10 h) | >= 7,0 °C | >= 9 °C / 10–18 °C | >= 1 mm (ou 4 mm/48h) & 75–80 % / >= 3 mm & 85 % | 30 / 20 km/h |

### Fondements clés (parcimonie)

- **Photopériode dynamique (`daylight_duration`) :** seuil ~9 h de jour (Reading, 1998), adapté automatiquement à la latitude.
- **Dégel 3 jours & crépuscule :** migrations déclenchées après 3 jours moyens >= 4 °C (Dervo et al., 2016) ; locomotion bloquée sous 4 °C (Gittins et al., 1980) ; fenêtre d'activité maximale dans les 3–4 h suivant le coucher du soleil.
- **Humidité, pluie et fin de nuit :** pluie modérée optimale (~6 mm/24 h) et baisse lors des déluges (Dervo et al., 2016) ; détection spécifique des pluies de fin de nuit exposant les migrants au trafic matinal (Laudelout / Natagora, 2014).
- **Veto vent :** bloque les soirées douces mais desséchantes (ex. Vent d'Autan).
- **Variables exclues volontairement :** phase lunaire (effets contradictoires) et température brute du sol (remplacée par la moyenne 3 j, plus homogène entre modèles).

---

## 2. Psychologie anti-fatigue

- **1 seul message par épisode** (couvrant J0 et J+1), même sur une vague pluvieuse de 5 nuits.
- **Escalade autorisée** uniquement si un épisode modéré passe en **Pic Majeur**.
- **Hystérésis de 2 nuits calmes** + **cooldown de 48 h** contre l'effet « yoyo ».
- **Point calme anti-impatience (14 j)** actif uniquement *avant le premier épisode de la saison*.

---

## 3. Ajouter ou ajuster votre site en autonomie (3 minutes)

1. Dupliquez un fichier de `sites/` sous `sites/<votre_id>.json` (via l'éditeur web GitHub → *Pull Request*).
2. **Arrondissez `lat` et `lon` à 2 décimales max (~1,1 km) :** obligatoire pour protéger les habitats sensibles (floutage SINP) et suffisant pour les mailles météo AROME/ICON.
3. **Zéro email ni webhook secret dans le JSON (RGPD) :** choisissez un `ntfy_topic` unique (ex. `asso-amphiwatch-monsecteur`) et invitez vos bénévoles à s'y abonner gratuitement via l'application mobile/web [ntfy.sh](https://ntfy.sh) — aucune inscription, aucune donnée personnelle, 100 % autonome.
4. Pour ajuster un seuil local sans modifier le code, renseignez uniquement la section `"overrides"` de votre JSON. La vérification automatique (`validate_config.py`) contrôle votre proposition avant intégration.
5. **Données naturalistes :** saisissez vos observations opportunistes sur votre portail régional (ex. [biodiv-occitanie.fr](https://biodiv-occitanie.fr)) et vos suivis protocolés **POPAmphibien** uniquement sur le module GeoNature dédié de la SHF ([lashf.org/pop-amphibien/](https://lashf.org/pop-amphibien/)).

---

## 4. Licences et paternité

- **Code source (`*.py`, `.github/workflows/`) :** licence **GNU AGPL-3.0** — libre d'utilisation, de modification et de fork ; toute version modifiée mise en service doit partager son code sous la même licence et conserver l'attribution à **Nature Biodynamics** (art. L. 121-1 du Code de la propriété intellectuelle).
- **Profils scientifiques et documentation (`profils.json`, `i18n.json`, `README.md`, `METHODOLOGIE_SEUILS.md`) :** licence **CC BY-SA 4.0**.
- **Données météo :** Open-Meteo (**CC BY 4.0**).

---

## 5. Références principales

- ANA-CEN Ariège (2021). *Chantiers crapauducs de Tourtouse et Varilhes — Programme Sauvons les amphibiens !*
- Catil J.-M. & Pottier G. (coord.) (2026). *Liste rouge UICN des amphibiens & reptiles d'Occitanie*. Nature En Occitanie / DREAL Occitanie.
- Dervo B.K. et al. (2016). *Effects of temperature and precipitation on breeding migrations of amphibian species*. PMC4864541.
- Gittins S.P., Parker A.G. & Slater F.M. (1980). *Population characteristics of the common toad (Bufo bufo)*. J. Anim. Ecol.
- Laudelout A. (2014). *Préparer une opération de sauvetage de batraciens*. Pôle Raînne / Natagora.
- Reading C.J. (1998). *The effect of winter temperatures on the timing of breeding activity in the common toad*. Oecologia.
- Sinsch U. (1988). *The migratory behaviour of Bufo bufo and Bufo calamita*.