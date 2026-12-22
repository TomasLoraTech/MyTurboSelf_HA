# MyTurboSelf for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
![Version](https://img.shields.io/badge/version-v0.3.1-orange.svg)

[![Ajouter à HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?repository=kweebix%2FMyTurboSelf_HA)

Intégration personnalisée pour Home Assistant permettant de suivre votre compte TurboSelf (cantine/restauration scolaire).

<p align="center">
  <img src="https://raw.githubusercontent.com/kweebix/MyTurboSelf_HA/main/brand/logo.png" alt="MyTurboSelf Logo" width="200">
</p>

## Caractéristiques

- **Connexion directe** : Utilise l'API de [myturboself.fr](https://myturboself.fr/), sans service intermédiaire.
- **Suivi précis** : Récupère le solde, le prix unitaire du repas et les informations du compte.
- **Planning intelligent** : Configurez vos repas (Petit-déjeuner, Midi, Soir) pour chaque jour de la semaine via des cases à cocher.
- **Calcul de fin prévisionnelle** : Estime la date à laquelle votre compte sera vide en prenant en compte :
  - Votre planning hebdomadaire.
  - Les **jours fériés** (France).
  - Les **vacances scolaires** (Zones A, B, C).
- **Optimisation des ressources** : Fréquence de mise à jour dynamique (toutes les 15 min en période de repas, toutes les 4h la nuit et pendant les vacances).
- **Lien de recharge direct** : Un bouton "Visiter l'appareil" dans Home Assistant vous redirige vers myturboself.fr.
- **Blueprints** : Automatisation prête à l'emploi pour vous alerter quand le solde est bas.

## Capteurs disponibles

| Capteur | Description |
| --- | --- |
| **Solde** | Le montant disponible sur votre compte en €. |
| **Prix du repas** | Le prix d'un repas (détecté automatiquement ou forcé manuellement). |
| **Repas restants** | Le nombre de repas que vous pouvez encore prendre. |
| **Jours de service restants** | Le nombre de jours de cantine couverts par votre solde. |
| **Date de fin prévisionnelle** | Le premier jour où vous n'aurez plus assez de crédit pour vos repas. |

## Installation

### Via HACS (Recommandé)

1. Ouvrez **HACS** dans votre instance Home Assistant.
2. Cliquez sur les trois points en haut à droite et choisissez **Dépôts personnalisés**.
3. Ajoutez l'URL de ce dépôt, sélectionnez **Intégration** comme catégorie et cliquez sur **Ajouter**.
4. Recherchez et installez l'intégration **MyTurboSelf**.
5. Redémarrez Home Assistant.
6. Allez dans **Paramètres > Appareils et services > Ajouter une intégration**.
7. Recherchez **MyTurboSelf** et suivez les instructions.

### Manuelle

1. Copiez le dossier `custom_components/myturboself` dans votre dossier `config/custom_components/`.
2. Redémarrez Home Assistant.
3. Ajoutez l'intégration via l'interface utilisateur.

## Configuration

Lors de l'installation (ou via le bouton "Configurer"), vous pouvez :
- Choisir vos jours et types de repas (**Petit-déjeuner**, **Midi**, **Soir**).
- Activer/Désactiver l'ignorance des **jours fériés**.
- Activer/Désactiver l'ignorance des **vacances scolaires** et choisir votre **Zone (A, B, C)**.
- Définir un **prix de repas manuel** si la détection automatique échoue ou si vous souhaitez forcer un tarif spécifique.

## Blueprints (Modèles d'automatisation)

Cette intégration inclut un **Blueprint** pour vous faciliter la vie :

[![Ouvrir votre instance Home Assistant et afficher le lien vers un modèle d'automatisation (blueprint) dans GitHub.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fkweebix%2FMyTurboSelf_HA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmyturboself_low_balance.yaml)

- **Alerte Repas TurboSelf Bas** : Recevez une notification (ou toute autre action de votre choix) quand votre nombre de repas descend sous un certain seuil.

## Notes

- L'intervalle de mise à jour est de 15 minutes entre 06:00 et 23:00 les jours de repas.
- Il n'y a aucune logique de réservation dans cette intégration.
- Les données viennent de l'API non documentée de myturboself.fr : une évolution du service peut interrompre l'intégration.
- L'ancien portail `espacenumerique.turbo-self.com` n'est plus utilisable : les versions antérieures à la 0.3.0 y affichent à tort « Authentification invalide ».

## Précision des estimations

- Sans tarif manuel, le prix du repas est celui fourni par TurboSelf et le nombre de repas est le solde divisé par ce prix, arrondi à l'entier inférieur.
- Les débits de repas du jour identifiés dans l’historique ne sont pas comptés une seconde fois dans la prévision. Si TurboSelf ne fournit pas ces lignes ou les publie en retard, la prévision peut rester prudente.
- Avec un solde insuffisant, la date indique le prochain jour de repas non couvert. Sans nombre de repas exploitable, les prévisions sont indisponibles.
- Dans `dashboard_card.yaml`, copiez une seule option et remplacez les identifiants `sensor.votre_compte_*` par ceux de votre installation.

## Tests

Avec Python 3.13 : `pip install -r requirements-test.txt`, puis `python -m pytest`.
