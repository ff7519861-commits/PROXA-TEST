# Proxa

Proxa est un MVP web qui met en relation des clients et des professionnels indépendants en Haïti.

## Lancer le projet sous Windows

Ouvre PowerShell, place-toi dans le dossier qui contient `app.py`, puis lance Flask :

```powershell
cd "C:\Users\ff751\Desktop\Proxa prototype 2\proxa\proxa"
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

Garde PowerShell ouvert et visite http://127.0.0.1:5000.

Si l’environnement `.venv` n’existe pas encore :

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

## Parcours disponibles

- **Pages publiques** : accueil, annuaire indépendant sur `/professionnels`, classements par domaine sur `/categories`, pages `/a-propos` et `/contact`. Les classements n’affichent que les professionnels publics ayant de vrais avis vérifiés après prestation.
- **Client** : recherche par métier ou ville, filtres rapides par disponibilité, notes vérifiées ou proximité, favoris, demandes de prestation, suivi des demandes et avis après une prestation terminée.
- **Espace client** : tableau de bord sur `/client/tableau-de-bord`, rendez-vous, favoris, profil et confidentialité sur des pages séparées. Un client peut activer son espace professionnel depuis son profil tout en conservant le même compte client. La préférence de localisation contrôle l’usage de la géolocalisation de proximité.
- **Espace travailleur** : tableau de bord dédié sur `/travailleur/tableau-de-bord`, gestion des demandes sur `/travailleur/demandes` et création du profil professionnel sur `/edit-profile`. Un compte professionnel peut aussi utiliser l’espace client pour demander des prestations et gérer ses favoris. Le lien vers sa page publique est proposé lorsqu’elle est complète et visible.
- **Messagerie** : un point signale les messages non lus dans la navigation et ouvre directement la conversation la plus récente qui en contient.
- **Vérification d’identité** : le professionnel peut demander une vérification manuelle de sa carte d’identité. La copie fournie est stockée dans un dossier privé local et peut être consultée par l’administration depuis une route protégée. Avant la production, il faudra configurer un stockage privé et durable, ainsi qu’une politique de conservation et de suppression ; ne publie pas cette fonction sans ces protections.
- **Professionnel** : profil public avec métier, ville, zones desservies, tarif (prix fixe, heure, jour ou sur devis), téléphone/WhatsApp, photo facultative, disponibilité et partage GPS facultatif. La position GPS est arrondie à environ 100 m, reste cachée sur le profil et ne sert qu’au tri par distance. Un contact et un tarif sont nécessaires pour publier le profil.
- **Demandes** : le client choisit une date et décrit son besoin ; le professionnel accepte ou refuse. Après acceptation, il peut marquer la prestation comme terminée. Seul le client à l’origine de cette demande peut ensuite déposer un avis.
- **Signalements** : les clients connectés peuvent signaler un profil. Un compte administrateur peut consulter les signalements, masquer un profil ou classer le signalement sans suite.

Les demandes et paiements ne sont pas encaissés par Proxa ; les clients paient le professionnel directement. Les photos sont fournies sous forme d’URL (aucun fichier n’est téléversé).

Le tri « Le plus proche » peut utiliser la ville/quartier saisi ou la position GPS autorisée du client. Le tri GPS compare cette position aux coordonnées que les professionnels ont explicitement choisi de partager ; les autres profils apparaissent ensuite sans distance. La géolocalisation du navigateur nécessite HTTPS (ou une adresse locale sécurisée comme `localhost`). Le statut sur les cartes indique si le professionnel accepte de nouvelles demandes ; il ne prétend pas signaler une présence en ligne en temps réel.

## Compte administrateur

Dans PowerShell, crée le compte depuis le dossier du projet ; le mot de passe est saisi sans être affiché et doit faire au moins 12 caractères :

```powershell
.\.venv\Scripts\python.exe -m flask --app app create-admin admin@exemple.com
```

## Données et migrations

La base SQLite locale se trouve dans `instance/proxa.db` et est créée automatiquement. Au démarrage, Proxa ajoute de manière non destructive les colonnes introduites par cette version aux bases SQLite plus anciennes.

## Préparer le dépôt et la mise en ligne

Avant de créer un dépôt Git ou de téléverser le projet, vérifie que `.gitignore` exclut bien `.venv/`, `instance/`, les fichiers `.env` et les fichiers de base de données. Le dossier `instance/` contient la base SQLite locale, ses sauvegardes et potentiellement des documents privés : ne les publie pas sur GitHub.

Le fichier `render.yaml` prépare un environnement de test gratuit sur Render avec une base PostgreSQL séparée. Après avoir mis le code dans un dépôt GitHub privé, tu peux le relier à Render en choisissant **New > Blueprint** et ce fichier. Vérifie le récapitulatif des prix avant de confirmer : l’offre gratuite a des limites, et sa base peut expirer. N’y migre pas la base locale. La version d’essai demande un consentement à l’inscription et désactive l’envoi de pièces d’identité. Partage son lien uniquement avec les testeurs.

Gunicorn et le pilote PostgreSQL sont inclus dans `requirements.txt`. Render fournit `DATABASE_URL` et une `SECRET_KEY` générée pour ce service. Pour une première mise en production, il faudra créer une base durable séparée, définir les secrets dans l’environnement de l’hébergeur, puis migrer les données locales avec une sauvegarde et une vérification. La migration des données locales ne doit pas être faite avant d’avoir choisi le stockage sécurisé des documents d’identité.

## Avant le Play Store

Cette version est un prototype local, pas encore prête à être publiée. Il faudra notamment déployer le backend, passer à PostgreSQL, définir une `SECRET_KEY` stable dans l’environnement, désactiver le mode debug, configurer HTTPS, préparer la politique de confidentialité et la suppression de compte, puis choisir une approche mobile (PWA ou application Android connectée au backend).

Ne déploie pas le serveur de développement Flask avec `--debug` en production.
