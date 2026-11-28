# termhub

Chat texte en réseau local, dans le terminal. Python 3.8+, aucune dépendance.

## Installation

```bash
pipx install git+https://github.com/nanaelie/termhub.git   # recommandé
# ou
pip install git+https://github.com/nanaelie/termhub.git
```

Sans installer : `python termhub.py` (le fichier est autonome).
Mise à jour : `pipx upgrade termhub` — désinstallation : `pipx uninstall termhub`.

## Utilisation

```bash
termhub                 # cherche un salon ; s'il n'y en a pas, en démarre un
termhub start --max 20  # démarre un salon (vous êtes l'hôte/admin)
termhub start --password --name "Salle 1"   # salon protégé par mot de passe
termhub start --headless                    # serveur seul, sans chat
termhub stop            # arrête le serveur local
termhub scan            # liste les salons du réseau
termhub join --host 192.168.1.10 --nick amina   # connexion directe par IP
```

Le premier qui lance `termhub` démarre le serveur, les suivants le trouvent
automatiquement (diffusion UDP sur le port 5599, chat sur le port TCP 5598).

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
- **Limites** : 500 caractères/message, ligne max 2 Ko, anti-flood (rafale de 5, puis 1 msg/s ; déconnexion après 10 refus), 3 connexions max par IP, `--max` connexions au total, délai de 10 s pour se présenter, déconnexion après 5 min d'inactivité.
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
