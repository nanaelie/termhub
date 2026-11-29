# termhub

termhub est un chat texte en ligne de commande pour communiquer sur un réseau local. Il permet à plusieurs personnes connectées au même Wi-Fi ou réseau Ethernet de rejoindre un salon sans créer de compte ni échanger leurs adresses IP.

- Python 3.8 ou plus récent
- Aucune dépendance externe
- Communication par TCP et découverte automatique par UDP
- Messages texte uniquement

## Installation

Avec pipx :

```bash
pipx install termhub
```

Ou avec pip :

```bash
pip install termhub
```

Pour installer la version de développement :

```bash
pipx install git+https://github.com/nanaelie/termhub.git@dev
```

Il est également possible de lancer le fichier directement, sans installation :

```bash
python termhub.py
```

## Démarrage rapide

Sur chaque ordinateur du réseau, exécutez :

```bash
termhub
```

Le premier utilisateur démarre automatiquement un salon et en devient l'hôte. Les autres utilisateurs détectent ce salon et le rejoignent.

Pour choisir un pseudo :

```bash
termhub --nick amina
```

## Commandes

### Gestion du salon

```bash
termhub
termhub start
termhub start --name "Salle de formation" --max 20
termhub start --password
termhub start --headless
termhub scan
termhub join --host 192.168.1.10 --nick amina
termhub stop
```

| Commande / option | Description |
|---|---|
| `termhub` | Recherche un salon ou en démarre un si aucun n'est trouvé. |
| `start` | Démarre un salon. |
| `start --name NOM` | Définit le nom du salon. |
| `start --max N` | Définit le nombre maximal de participants (1 à 500, 30 par défaut). |
| `start --password` | Demande un mot de passe au démarrage. |
| `TERMHUB_PASSWORD` | Permet de fournir le mot de passe via une variable d'environnement. |
| `start --headless` | Démarre le serveur sans ouvrir le client de chat. |
| `start --port PORT` | Définit le port TCP du salon (5598 par défaut). |
| `start --bind ADRESSE` | Définit l'adresse réseau d'écoute. |
| `start --allow-public` | Autorise les connexions depuis des adresses IP publiques. À éviter sur un réseau non maîtrisé. |
| `join --host IP` | Rejoint directement un serveur par son adresse IP. |
| `join --port PORT` | Définit le port du serveur distant. |
| `join --nick NOM` | Choisit un pseudo. |
| `join --no-host` | N'ouvre pas de salon si aucun salon n'est détecté. |
| `scan` | Affiche les salons détectés sur le réseau. |
| `stop` | Arrête le serveur local lancé depuis cet ordinateur. |

### Commandes dans le chat

| Commande | Description |
|---|---|
| `/help` | Affiche l'aide. |
| `/list` | Affiche les participants connectés. |
| `/nick NOM` | Change de pseudo. |
| `/w NOM MESSAGE` | Envoie un message privé. |
| `/me ACTION` | Envoie une action. |
| `/q` | Quitte le salon. |
| `/kick NOM` | Expulse un participant (hôte uniquement). |
| `/ban NOM` | Bannit l'adresse IP d'un participant (hôte uniquement). |
| `/say MESSAGE` | Envoie une annonce à tous les participants (hôte uniquement). |
| `/stop` | Arrête le salon (hôte uniquement). |

## Fonctionnement réseau

La découverte automatique des salons utilise UDP sur le port 5599. Les échanges du chat utilisent TCP sur le port 5598.

Le pare-feu de l'ordinateur qui héberge le salon doit autoriser ces deux ports sur le réseau local. Certains routeurs Wi-Fi activent l'isolation des clients, ce qui empêche les appareils de communiquer entre eux. Cette option doit être désactivée pour utiliser termhub.

## Sécurité et limites

- Le protocole transporte uniquement du texte. Aucun fichier n'est envoyé et aucune commande reçue n'est exécutée.
- Les caractères de contrôle et de formatage sont filtrés pour empêcher l'injection de séquences de terminal.
- Les messages sont limités à 500 caractères.
- Le serveur applique une limite de débit et limite le nombre de connexions par adresse IP.
- Les connexions provenant d'adresses IP publiques sont refusées par défaut.
- Le mot de passe, lorsqu'il est activé, est vérifié avec une preuve HMAC-SHA256 et un défi aléatoire. Il n'est pas transmis en clair.
- Les messages ne sont pas chiffrés. N'utilisez pas termhub pour transmettre des informations confidentielles.
- Le salon s'arrête lorsque son hôte quitte le programme. Utilisez le mode `--headless` sur une machine dédiée pour maintenir un salon actif.

## Développement

```bash
git clone https://github.com/nanaelie/termhub.git
cd termhub
git switch dev
python termhub.py
pip install -e .
```

Les changements sont développés sur la branche `dev`, puis proposés à la branche `main` par pull request.

## Publication

1. Mettre à jour la version dans `pyproject.toml`.
2. Fusionner les changements dans `main`.
3. Créer une release GitHub avec un tag correspondant à la version, par exemple `v0.2.0`.
4. Le workflow de publication vérifie la correspondance entre le tag et la version du paquet avant de publier sur PyPI.

## Licence

Ce projet est distribué sous licence MIT. Voir le fichier [LICENSE](LICENSE).
