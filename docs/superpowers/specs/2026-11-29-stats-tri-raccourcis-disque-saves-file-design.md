# Statistiques, tri, raccourcis, espace disque, saves auto, file d'installation, dossier surveillé — conception

Propositions 4 à 9. À construire après la conception 1-3 (page de détail,
préférences), qu'elle complète.

## Pourquoi

Du confort au quotidien : savoir combien on joue, retrouver un jeu dans une
grande bibliothèque, aller vite au clavier, ne pas remplir le disque par
surprise, ne jamais perdre une partie, et pouvoir déposer plusieurs
installateurs d'un coup.

## Non-objectifs

- Synchroniser les statistiques ou les saves dans le cloud.
- Reconstituer l'historique passé : il commence à la mise à jour, le total
  existant de chaque jeu est gardé.
- Installer plusieurs jeux en parallèle.

## Anti-objectifs

- Une sauvegarde automatique qui ralentit la fin d'une partie de façon
  visible ou remplit le disque.
- Une file d'installation qui perd des jeux si l'appli est fermée.

## 4. Historique et statistiques

- **Enregistrement** : à la fin de chaque partie, `proton.play` ajoute une ligne
  `{"start": …, "end": …}` à `sessions.jsonl` dans le dossier du jeu. Tous les
  lancements passent par là : l'appli, le menu du bureau et Steam.
- **Calculs** dans un nouveau module `fatman_games/stats.py` (fonctions pures,
  testées) : temps de la semaine en cours, du mois, total ; les 5 jeux les plus
  joués sur 30 jours ; le temps par mois sur les 12 derniers mois. Une session
  à cheval sur deux mois est coupée à minuit.
- **Page « Statistiques »** (menu principal, même navigation que la page de
  détail) : trois tuiles (cette semaine, ce mois, total), les 5 jeux en barres
  horizontales avec leur jaquette, un histogramme des 12 mois dessiné avec Cairo
  (`Gtk.DrawingArea`, pas de nouvelle dépendance), sur le modèle des couleurs de
  l'appli.
- Page de détail : la même chose pour un seul jeu (cette semaine, 12 mois).

## 5. Tri et filtres

- Un bouton à droite du titre « Bibliothèque » ouvre un menu :
  - *Trier par* : Dernière partie (défaut, comme aujourd'hui), Nom, Temps de
    jeu, Date d'installation ;
  - *Afficher* : Tous, Jamais lancés, À configurer ou en échec.
- Le choix est retenu dans `config.json` (`sort`, `filter`). Le compteur
  « N jeux » tient compte du filtre.

## 6. Raccourcis clavier

| Touche | Action |
|---|---|
| `Ctrl+F`, ou taper directement | Rechercher |
| `Échap` | Vider la recherche, ou revenir à la bibliothèque |
| `Entrée` sur une carte | Jouer |
| `Espace` sur une carte | Ouvrir la page du jeu |
| `Ctrl+O` | Installer un jeu |
| `Ctrl+,` | Préférences |
| `F5` | Actualiser |
| `Ctrl+Q` | Quitter |

Les flèches déplacent déjà le focus dans la grille. Le tableau va dans le README.

## 7. Espace disque

- **Taille de chaque jeu** : mesurée en arrière-plan (`repack.size`, déjà
  utilisé pour la progression) après l'installation et à l'ouverture de la page
  de détail, gardée dans `game.json` (`disk_size`). Affichée sur la page de
  détail et dans l'infobulle de la carte.
- **Avant une installation** : la fenêtre « Installer un jeu » indique l'espace
  libre du disque des jeux (`shutil.disk_usage`). Si cet espace est inférieur à
  deux fois et demie la taille du dossier de l'installateur (estimation pour un
  repack compressé), un avertissement apparaît, sans bloquer.
- En pied de bibliothèque : « 412 Go utilisés · 1,2 To libres ».

## 8. Sauvegarde automatique des saves

- À la fin d'une partie d'au moins 2 minutes, dans `proton.play` (donc aussi
  depuis le menu et Steam), le profil est archivé comme aujourd'hui, sous le nom
  `<id>-auto-AAAAMMJJ-HHMMSS.tar.gz`.
- On garde les 5 dernières sauvegardes **automatiques** de chaque jeu ; les
  sauvegardes manuelles et celles d'avant désinstallation ne sont jamais
  supprimées.
- La sauvegarde tourne après la fin du jeu. Une erreur (disque plein) est notée
  dans `last-run.log` sans empêcher le temps de jeu d'être compté.
- Réglages dans les Préférences : `auto_backup` (activé par défaut) et
  `auto_backup_keep` (5).
- La liste de restauration distingue « automatique » et « manuelle ».

## 9. File d'installation

- Un seul installateur tourne à la fois. Les autres prennent le nouvel état
  `queued`, avec le badge « En attente » et leur position (« 2ᵉ dans la file »).
- Déposer plusieurs `setup.exe` d'un coup ouvre la fenêtre « Installer un jeu »
  pour chacun, l'un après l'autre (nom et options), puis les met en file.
- La file est sur le disque (état `queued` et chemin de l'installateur dans
  `game.json`, ordre par date de mise en file) : si l'appli est fermée, elle
  reprend au prochain lancement.
- Menu ⋮ d'un jeu en attente : « Retirer de la file » (supprime le dossier du
  jeu, vide à ce stade) et « Installer maintenant » (passe en tête de file).

## 10. Dossier de téléchargements surveillé

Pour les téléchargements faits avec qBittorrent (ou un navigateur, ou tout autre
outil) : FatMan repère un installateur arrivé dans un dossier et propose de
l'installer. Aucun client torrent intégré, aucune source ni recherche de contenu :
FatMan ne fait que regarder un dossier que tu choisis.

- **Réglage** : « Dossier de téléchargements surveillé » dans les Préférences
  (`watch_dir`, vide = désactivé, ce qui est le cas par défaut).
- **Détection** : à l'ouverture de FatMan puis toutes les 30 secondes tant qu'il est
  ouvert, FatMan parcourt ce dossier sur deux niveaux (le dossier d'un torrent et
  son contenu) à la recherche d'un installateur reconnu (`installer_kind`) ou d'un
  `setup*.exe`. Un installateur n'est proposé que s'il est complet : sa taille n'a
  pas changé entre deux passages et son dossier ne contient aucun fichier en cours
  de téléchargement (`.!qB`, `.part`, `.crdownload`).
- **Proposition** : une section « À installer » apparaît au-dessus de la
  bibliothèque, avec une ligne par installateur (nom deviné comme aujourd'hui,
  taille) et deux boutons, Installer (ouvre la fenêtre « Installer un jeu » habituelle,
  qui le met en file) et Ignorer. Une notification « Prêt à installer : <nom> » est
  envoyée une seule fois.
- **Mémoire** : les installateurs proposés, ignorés ou déjà utilisés par un jeu
  (`installer` dans `game.json`) ne sont plus proposés. La liste des ignorés est dans
  `~/.config/fatman-games/seen.json`.
- **Non-objectif** : surveiller quand FatMan est fermé (pas de service en arrière-plan).

## Laissé au constructeur

- L'apparence exacte de l'histogramme et des tuiles.
- La façon de mesurer la taille sans figer l'interface (fil d'arrière-plan déjà
  utilisé pour la progression).
- Le découpage en tâches : 4, 5-6, 7, 8 et 9 sont indépendants les uns des
  autres une fois la conception 1-3 en place.

## Décisions prises après relecture (choix de Claude)

- **Total de jeu** : `playtime` de `game.json` reste la seule source du total (toujours
  incrémenté) ; `sessions.jsonl` ne sert qu'aux périodes (semaine, mois, 12 mois, top 5).
- **Seuil de 2 minutes** des saves automatiques : même durée de session que celle
  ajoutée au total. Les lancements depuis Steam et le menu passent par
  `fatman-games --play`, qui attend la fin du jeu : saves et sessions y sont aussi faites.
- **Saves automatiques** : même contenu que la sauvegarde manuelle actuelle (profil
  `steamuser` sans les caches).
- **Taille** : `repack.size([game.dir])`, soit tout le dossier du jeu (préfixe compris).
  Le pied de page additionne les `disk_size` gardés.
- **File** : un installateur libère la file dès que son processus se termine, même si le
  jeu attend ensuite le choix du `.exe` ou est en échec. L'installateur n'est pas copié ;
  s'il a disparu au moment de son tour, le jeu passe en *Échec* avec « Installateur
  introuvable » et la file continue.
