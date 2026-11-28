# termhub

Chat texte pour réseau local, dans le terminal. Python 3.8+, aucune dépendance.

Pensé pour les salles de formation : tout le monde est sur le même WiFi, on lance une
commande, et on peut discuter et partager du texte sans échanger de numéros ni créer de comptes.
Il sert aussi à n'importe quel réseau local (bureau, maison, atelier).

> **État** : version 0.1.0. Testé en local sous Linux (serveur, protocole et protections).
> Pas encore validé sur Windows/macOS ni sur un vrai WiFi : voir [Limites connues](#limites-connues).

## Installation

```bash
pipx install termhub
```

`pipx` installe la commande `termhub` dans un environnement isolé. Sans `pipx` : `pip install termhub`.

Pour la version en cours de développement (branche `main`) :

```bash
pipx install git+https://github.com/nanaelie/termhub.git
```

(sous Windows, cette variante demande que Git soit installé).

Sans rien installer : `python termhub.py`, le fichier est autonome.

Mise à jour : `pipx upgrade termhub`. Désinstallation : `pipx uninstall termhub`.

## Démarrage rapide

Chacun lance simplement :

```bash
termhub
```

La première personne démarre le salon (elle en devient l'hôte), les suivantes le trouvent
automatiquement et s'y connectent. Pas d'adresse IP à échanger.

## Utilisation

```bash
termhub                       # cherche un salon ; s'il n'y en a pas, en démarre un
termhub start --max 20        # démarre un salon pour 20 personnes (vous êtes l'hôte/admin)
termhub start --password --name "Salle 1"   # salon protégé par mot de passe
termhub start --headless      # serveur seul, sans chat (machine dédiée)
termhub stop                  # arrête le serveur local
termhub scan                  # liste les salons du réseau
termhub join --host 192.168.1.10 --nick amina   # connexion directe par IP
```

| Option | Commande | Effet |
|---|---|---|
| `--max N` | `start` | nombre maximum de connectés (1 à 500, 30 par défaut) |
| `--name` | `start` | nom du salon affiché aux autres |
| `--password` | `start` | demande un mot de passe (ou variable `TERMHUB_PASSWORD`) |
| `--headless` | `start` | serveur seul, sans client de chat |
| `--port`, `--bind` | `start` | port TCP (5598 par défaut) et adresse d'écoute |
| `--allow-public` | `start` | accepte aussi les IP publiques (déconseillé) |
| `--host`, `--port` | `join` | se connecter directement à une IP |
| `--nick` | `join`, `start` | choisir son pseudo |
| `--no-host` | `join` | ne pas démarrer de salon si aucun n'est trouvé |

La découverte automatique utilise une diffusion UDP (port 5599) ; le chat utilise le port TCP 5598.

## Commandes dans le chat

| Commande | Effet |
|---|---|
| `/help` | aide |
| `/list` | qui est connecté |
| `/nick <nom>` | changer de pseudo |
| `/w <nom> <msg>` | message privé |
| `/me <action>` | action (`* nom action`) |
| `/q` | quitter |
| `/kick <nom>`, `/ban <nom>`, `/say <annonce>`, `/stop` | hôte uniquement |

## Sécurité

- **Texte uniquement** : le protocole ne transporte que des messages ; rien n'est jamais exécuté, aucun fichier n'est échangé.
- **Nettoyage** : tous les caractères de contrôle (séquences ANSI, retours à la ligne, bidi) sont supprimés côté serveur *et* côté client.
- **Limites** : 500 caractères/message, ligne max 2 Ko, anti-flood (rafale de 5, puis 1 msg/s ; déconnexion après 10 refus), 3 connexions max par IP, `--max` connectés au total, 10 s pour se présenter, déconnexion après 5 min d'inactivité.
- **Réseau local seulement** : les IP publiques sont refusées (sauf `--allow-public`, déconseillé).
- **Mot de passe optionnel** : preuve HMAC-SHA256 avec défi aléatoire, le mot de passe ne circule jamais en clair ; 5 échecs = bannissement de l'IP.
- **Pseudos** : 2-16 caractères `A-Za-z0-9_-`, uniques, noms réservés (`admin`, `server`…) interdits, donc pas d'usurpation.
- **Droits d'hôte** : seul un processus local connaissant le jeton secret (fichier `~/.termhub_admin`, droits 600) est admin. Aucun client distant ne peut le devenir.
- Les adresses IP ne sont visibles que de l'hôte (`/list`).

## Limites connues

- Les messages **ne sont pas chiffrés** (comme sur n'importe quel chat LAN sans TLS) : ne pas y mettre de secrets.
- Si l'hôte quitte, le salon s'arrête. Pour un salon permanent : `start --headless` sur une machine dédiée.
- Certains WiFi bloquent la communication entre appareils (« isolation des clients ») : à désactiver sur la box/borne.
- Le pare-feu de l'hôte doit autoriser TCP 5598 et UDP 5599.
- Testé sous Linux uniquement pour l'instant ; les retours sous Windows et macOS sont les bienvenus.

## Développement

```bash
git clone https://github.com/nanaelie/termhub.git
cd termhub
python termhub.py            # lancement direct, sans installation
pip install -e .             # ou installation locale modifiable
```

Les modifications se font sur la branche `dev`, puis une pull request vers `main`.

**Publier une version** :

1. Changer `version` dans `pyproject.toml` (ex. `0.2.0`) et fusionner dans `main`.
2. Créer sur GitHub une release avec le tag correspondant (`v0.2.0`).
3. Le workflow `publish.yml` vérifie que le tag égale la version du paquet, construit, puis publie sur PyPI.
   Un tag qui ne correspond pas bloque la publication.

Le workflow peut aussi être lancé à la main (onglet Actions, « Run workflow ») : il construit le paquet
sans jamais publier.

## Licence

MIT, voir [LICENSE](LICENSE).
