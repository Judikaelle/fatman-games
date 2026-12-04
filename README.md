# FatMan Games

Bibliothèque de jeux Windows pour Linux (Bazzite, CachyOS, Fedora, Arch…). Tu lui donnes l'installateur d'un jeu (`setup.exe`) : elle l'installe sous Proton **en une seule étape, sans fenêtre Windows**, puis affiche tes jeux **sous forme de cartes avec jaquette**, avec un bouton « Jouer », une entrée dans le menu de ton bureau, le temps de jeu et ses statistiques, les réglages par jeu, la sauvegarde des saves (aussi automatique) et l'ajout à Steam.

GTK4 / libadwaita, Python, `umu-run`. Aucune dépendance à compiler.

## Installation

```bash
git clone https://github.com/Judikaelle/fatman-games.git
cd fatman-games
./install.sh
```

Le script crée :

- la commande `~/.local/bin/fatman-games` (un lien vers le dossier cloné) ;
- l'entrée **FatMan Games** du menu.

Il associe aussi les fichiers `.exe` à l'appli : un double-clic sur un `setup.exe` dans ton gestionnaire de fichiers ouvre la fenêtre d'installation.

### Dépendances

| Distribution | Commande |
|---|---|
| Bazzite / SteamOS-like | rien, tout est déjà présent |
| CachyOS / Arch | `sudo pacman -S --needed python-gobject gtk4 libadwaita umu-launcher icoutils` |
| Fedora | `sudo dnf install python3-gobject gtk4 libadwaita umu-launcher icoutils` |

Il faut aussi un Proton : Proton-CachyOS, GE-Proton ou celui de Steam. Le paquet `proton-cachyos` ou ProtonPlus conviennent. Sans aucun Proton installé, umu télécharge GE-Proton tout seul.

Facultatif : `mangohud` et `gamescope` pour les réglages correspondants, `notify-send` (libnotify) pour les notifications.

## Utilisation

1. **Ajouter un jeu** : glisse le `setup.exe` dans la fenêtre, clique sur **Installer un jeu**, ou double-clique sur le `setup.exe`.
2. **Vérifie le nom** proposé. Il est deviné à partir du nom du dossier : `Hades II v1.0 + 2 DLCs [Repack]` donne `Hades II`.
3. **Choisis les trois options** (l'appli retient tes choix pour la fois suivante) :
   - **Installation automatique** (activée par défaut) : l'installateur tourne sans fenêtre, avec ses options par défaut, en général tout le jeu et ses DLC. La carte affiche la quantité de données écrites et le débit. Désactive l'option pour choisir toi-même les composants (langue, DLC facultatifs) dans l'installateur Windows, en gardant le dossier proposé (`C:\Games\<nom>`).
   - **Supprimer l'installateur à la fin** (désactivée par défaut) : le `setup.exe` et ses archives sont supprimés dès que le jeu est prêt.
   - **Ajouter à Steam** (activée par défaut) : à la fin de l'installation, le jeu est ajouté à Steam avec sa jaquette et ses illustrations (voir plus bas).
4. À la fin, tu reçois une **notification**. Si un `.exe` ressort nettement, il est retenu tout seul et le jeu est prêt. Sinon, l'appli te propose les candidats.
   La **musique de l'installateur est coupée**, fréquente dans les repacks, il **ne peut pas ouvrir son site web**, et la vérification QuickSFV et DirectX ne se lancent pas à la fin.
5. Si l'installation automatique ne donne rien, la carte passe en **Échec**. *Journal d'installation* donne le détail, et **Réessayer avec la fenêtre** relance l'installateur normalement.
6. Le jeu apparaît en carte. Lance-le avec **Jouer** (sur la carte ou sur sa page), depuis le menu du bureau, ou depuis Steam.

### Dossier de téléchargements surveillé

Dans **Préférences > Bibliothèque**, tu peux choisir un dossier à surveiller (désactivé par défaut). Mets-y le dossier de téléchargement de qBittorrent ou de ton navigateur : quand un installateur y est téléchargé en entier (le fichier ne grossit plus et aucun `.!qB`, `.part` ni `.crdownload` n'est à côté), il apparaît dans la section **À installer** en haut de la bibliothèque, avec une notification. **Installer** ouvre la fenêtre d'installation, **Ignorer** le retire de la liste. FatMan ne télécharge rien lui-même, et il ne regarde le dossier (deux niveaux de profondeur, toutes les 30 secondes) que quand il est ouvert.

### File d'installation et espace disque

- **File d'installation** : un seul installateur tourne à la fois. Si tu en ajoutes un autre pendant une installation, il attend dans la file et la carte affiche son rang (« 2ᵉ dans la file »). Le menu « ⋮ » de la carte propose **Installer maintenant** (passer en tête de la file) et **Retirer de la file**. La file est gardée sur le disque : si tu fermes l'appli, elle reprend au lancement suivant. Si l'installateur d'un jeu en attente a disparu entre-temps, le jeu passe en **Échec** (« Installateur introuvable »).
- **Espace disque** : la fenêtre d'installation affiche l'espace libre sur le disque des jeux et prévient (sans jamais bloquer) quand il risque d'être juste : moins de 2,5 fois la taille de l'installateur. Le bas de la bibliothèque indique l'espace pris par les jeux et l'espace libre. La taille d'un jeu est mesurée à l'ouverture de sa page et après chaque installation (elle apparaît aussi dans l'infobulle de la carte), et notée dans ses informations (« … sur le disque »).

### Statistiques

**Statistiques** (bouton rond en haut à droite) ouvre une page avec le temps joué **cette semaine** (depuis lundi), **ce mois-ci** et **au total**, les **5 jeux les plus joués des 30 derniers jours** avec leur jaquette, et un histogramme des **12 derniers mois**. La page d'un jeu a aussi une section **Activité** : sa semaine et ses 12 derniers mois.

Chaque partie est notée dans `sessions.jsonl`, dans le dossier du jeu, quelle que soit la façon de lancer le jeu. **L'historique commence avec cette version** : les parties d'avant n'y sont pas, donc les périodes (semaine, mois, histogramme, plus joués) partent de zéro. Le temps de jeu total d'avant est conservé, c'est lui qui est affiché partout comme total.

### Les cartes

- **Page du jeu** : un clic sur une carte (ou Espace sur une carte sélectionnée au clavier) ouvre la page du jeu ; un double-clic ou Entrée lance le jeu (et ouvre sa page s'il n'est pas prêt). Clic droit, ou le bouton « … » qui apparaît au survol, ouvre le menu du jeu. Retour à la bibliothèque avec la flèche en haut à gauche, la touche Échap, ou le bouton précédent de la souris.
- **Jaquette** : l'appli cherche le nom du jeu sur la boutique Steam (seul le nom est envoyé) et garde l'image dans `cover.jpg`. Sans correspondance, la carte affiche un dégradé avec l'icône du `.exe`. Pour la changer, ouvre la page du jeu et choisis **Changer la jaquette…** : un résultat de la recherche Steam, ou une image de ton disque (PNG, JPEG ou WebP). **Revenir à l'automatique** remet la jaquette trouvée automatiquement ; sans correspondance sur Steam, la carte reprend le dégradé, et hors ligne ta jaquette reste en place. Pas besoin de remplacer `cover.jpg` à la main. Si le jeu est dans Steam, la nouvelle jaquette y est renvoyée.
- **Temps de jeu** et date de dernière partie, comptés quelle que soit la façon de lancer le jeu (appli, menu ou Steam).
- **Badges** : *Installation*, avec une barre de progression ; *En attente*, avec son rang dans la file d'installation ; *Échec*, quand l'installation automatique n'a rien installé, ou quand l'installateur est introuvable ou n'a pas pu démarrer ; *En attente de Steam*, quand le jeu sera ajouté à la fermeture de Steam ; *En jeu*, avec un bouton rond Arrêter sur la jaquette. Quand le `.exe` reste à choisir, la carte propose un bouton **Choisir le .exe** (pas de badge).
- **Recherche** par nom, avec le champ en haut de la fenêtre.
- **Tri, filtres et taille** : les pastilles en haut (*Tous*, *Jamais lancés*, *À configurer*) filtrent la bibliothèque. À droite du compteur « Bibliothèque », *Trier* classe les jeux par dernière partie, nom, temps de jeu ou date d'installation, et *Taille* choisit des jaquettes petites, moyennes ou grandes ; la grille remplit toute la largeur de la fenêtre. Tes choix sont retenus.

### Page du jeu

La page du jeu regroupe toutes les actions, dans l'ordre : le bandeau (Jouer ou Arrêter), les informations, l'**Activité**, la section **Steam**, les **Saves**, puis les réglages, la jaquette et les actions avancées.

| Action | Effet |
|---|---|
| Réglages du jeu… | MangoHud, Gamescope, version de Proton, manette PlayStation, options de lancement, variables d'environnement |
| Ajouter / Retirer / Mettre à jour (section Steam) | Raccourci « jeu non-Steam » avec la jaquette, pour Big Picture et la manette. Mettre à jour renvoie le nom, les images et le lancement vers le raccourci existant |
| Annuler l'ajout / Annuler la mise à jour | Abandonne l'ajout (ou la mise à jour, pour un jeu déjà dans Steam) en attente ; Steam n'est pas touché et le raccourci existant reste |
| Activité | Temps joué cette semaine et histogramme des 12 derniers mois (une fois qu'une partie a été notée) |
| Sauvegarder maintenant | Archive le profil Windows du jeu (voir plus bas) |
| Restaurer (sur chaque sauvegarde) / Toutes les sauvegardes… | Remet en place une sauvegarde, manuelle ou automatique ; les 5 plus récentes sont listées dans *Saves* |
| Changer la jaquette… | Résultat de la recherche Steam, image de ton disque, ou retour à l'automatique (voir « Les cartes ») |
| Ouvrir le dossier | Ouvre `C:\Games` du jeu |
| Journal d'installation / du dernier lancement | Pour comprendre un problème |
| Changer le .exe… | Relance la détection, ou permet de choisir le fichier à la main |
| Forcer l'arrêt | Tue tous les processus Windows du jeu |
| Supprimer l'installateur… | Supprime le `setup.exe` téléchargé (définitif, sans corbeille) |
| Désinstaller… | Supprime le jeu. Les saves sont sauvegardées avant (option cochée par défaut) et le raccourci Steam est retiré. |

Le menu « ⋮ » de la carte ne garde que les actions courantes : Réglages…, les entrées Steam (Ajouter à Steam, Retirer de Steam, Mettre à jour dans Steam, ou Annuler l'ajout / la mise à jour dans Steam), Ouvrir le dossier et Désinstaller….

### Réglages par jeu

- **MangoHud** : affiche les images par seconde, les températures et la charge.
- **Gamescope** : lance le jeu dans une session Gamescope. Les options sont modifiables, par exemple `-f -W 2560 -H 1440 -r 240`.
- **Version de Proton** : celle par défaut, ou n'importe quel Proton installé.
- **Manette PlayStation** (automatique par défaut) : hors Steam, Proton donne une DualSense ou une DualShock au jeu en HID brut. Un jeu qui la gère lui-même (bibliothèque `libScePad` de Sony, SDL, ou mention « DualSense » dans son .exe) la voit telle quelle : boutons PlayStation à l'écran, gâchettes adaptatives, vibrations. Un jeu qui ne lit que XInput ne la verrait pas du tout : en automatique, l'appli ajoute alors `PROTON_PREFER_SDL=1` pour qu'elle apparaisse comme une manette Xbox. On peut forcer l'un ou l'autre mode si la détection se trompe. Sans effet quand le jeu est lancé depuis Steam : Steam Input s'en occupe.
- **Options de lancement** : arguments passés au `.exe`, par exemple `-dx11 -skipintro`.
- **Variables d'environnement** : par exemple `DXVK_HUD=fps PROTON_ENABLE_NVAPI=1`.

Les réglages sont pris en compte au lancement suivant et notés en tête de `last-run.log`.

### Steam

« Ajouter à Steam » écrit le raccourci dans `userdata/<compte>/config/shortcuts.vdf` et envoie dans `config/grid/` la jaquette, le bandeau, l'illustration et le logo. Le jeu est aussi rangé dans une collection « FatMan » (si ta version de Steam la prend en charge), et sa dernière partie est renseignée. Une copie du fichier d'origine est gardée une fois, sous le nom `shortcuts.vdf.fatman-bak`.

Steam réécrit `shortcuts.vdf` quand il se ferme : l'appli n'écrit donc que Steam fermé.

- **Automatique** : avec l'option « Ajouter à Steam », le jeu est ajouté dès qu'il est prêt si Steam est fermé. Si Steam est ouvert, la carte affiche **En attente de Steam**, et le jeu est ajouté dès que tu fermes Steam (dans les 3 secondes) tant que FatMan est ouvert, sinon au prochain lancement de FatMan. Le bouton **Redémarrer Steam** du message ferme Steam, ajoute le jeu et relance Steam. Rien n'est jamais fermé sans ton clic. **Annuler l'ajout à Steam** (menu ⋮) ou **Annuler l'ajout** (page du jeu) abandonne l'attente ; pour un jeu déjà dans Steam, dont la jaquette a changé, c'est **Annuler la mise à jour dans Steam** (menu) ou **Annuler la mise à jour** (page) : la carte affiche alors *Mise à jour Steam en attente*.
- **Manuel** : « Ajouter à Steam », « Retirer de Steam » et « Mettre à jour dans Steam » (menu ⋮) ou « Ajouter », « Retirer » et « Mettre à jour » (page du jeu) demandent de redémarrer Steam s'il est ouvert.
- **Mise à jour** : « Mettre à jour dans Steam » (menu ⋮) ou « Mettre à jour » (page du jeu) renvoie un jeu ; le menu « … » en haut à droite propose « Mettre à jour tous les jeux dans Steam ».
- **Temps de jeu** : Steam ne le voit pas pour ces raccourcis, car le jeu passe par l'appli. FatMan le compte et l'affiche sur la carte.

### Sauvegarde des saves

La plupart des jeux rangent leurs sauvegardes dans le profil Windows du jeu (`Documents`, `AppData`, `Saved Games`). L'appli archive ce profil entier, sans les caches (shaders, fichiers temporaires, rapports de plantage), dans :

```
<dossier des jeux>/_sauvegardes/<id>-AAAAMMJJ-HHMMSS.tar.gz
```

Une sauvegarde est faite automatiquement avant chaque désinstallation, sauf si tu décoches l'option. Après une réinstallation sous le même nom, *Restaurer* dans la section *Saves* de la page du jeu les remet en place.

**Sauvegardes automatiques** : après chaque partie d'au moins **2 minutes**, l'appli archive le profil du jeu, quelle que soit la façon de lancer le jeu. Ces archives portent le suffixe `-auto` :

```
<dossier des jeux>/_sauvegardes/<id>-AAAAMMJJ-HHMMSS-auto.tar.gz
```

Les **5** plus récentes de chaque jeu sont gardées, les plus anciennes sont supprimées. Les sauvegardes manuelles et celles d'avant désinstallation ne sont jamais supprimées. Dans *Saves*, chaque sauvegarde est marquée « automatique » ou « manuelle ». **Préférences > Saves** permet de couper la sauvegarde automatique et de régler le nombre de sauvegardes gardées (de 1 à 50). En cas d'erreur, elle est notée dans `last-run.log` et le temps de jeu est compté quand même.

## Où sont les choses

```
/mnt/GAMES/FatMan/             (ou ~/Games/FatMan s'il n'y a pas de /mnt/GAMES)
├── _sauvegardes/              ← archives des saves (manuelles et automatiques)
└── hades-ii/                  ← un dossier par jeu
    ├── game.json              ← nom, .exe, réglages, temps de jeu
    ├── cover.jpg              ← jaquette
    ├── icon.png               ← icône extraite du .exe
    ├── install.log
    ├── last-run.log
    ├── sessions.jsonl         ← une ligne par partie (statistiques)
    └── pfx/                   ← environnement Windows (préfixe Proton) propre à ce jeu
        └── drive_c/Games/Hades II/
```

- **La liste des jeux correspond au contenu de ce dossier**, il n'y a pas de base de données à part.
- Il y a **un préfixe par jeu** : un jeu ne peut pas abîmer les autres.
- Les entrées du menu sont dans `~/.local/share/applications/fatman-games-*.desktop`.

## Configuration

Les réglages généraux se changent dans **Préférences** (bouton rond en haut à droite, ou `Ctrl+,`) : dossier des jeux, dossier de téléchargements surveillé, Proton par défaut, options d'installation et sauvegardes automatiques. Ils sont enregistrés à chaque changement.

### Raccourcis clavier

| Touche | Action |
|---|---|
| `Ctrl+F`, ou taper directement | Rechercher (revient d'abord à la bibliothèque) |
| `Échap` | Vider la recherche, ou revenir à la bibliothèque |
| `Entrée` sur une carte | Jouer (ouvre la page du jeu s'il n'est pas prêt ou déjà lancé) |
| `Espace` sur une carte | Ouvrir la page du jeu |
| `Ctrl+O` | Installer un jeu |
| `Ctrl+,` | Préférences |
| `F5` | Actualiser |
| `Ctrl+Q` | Quitter |

Les flèches déplacent le focus dans la grille.

Le fichier `~/.config/fatman-games/config.json` reste possible à la main. Il est facultatif :

```json
{
  "games_dir": "/mnt/GAMES/FatMan",
  "proton": "",
  "auto_install": true,
  "delete_installer": false,
  "auto_steam": true,
  "mute_installer": true,
  "block_installer_web": true,
  "skip_installer_extras": true,
  "hide_installer_windows": true,
  "auto_backup": true,
  "auto_backup_keep": 5,
  "sort": "recent",
  "filter": "all",
  "watch_dir": ""
}
```

- `games_dir` : dossier des jeux.
- `auto_install`, `delete_installer`, `auto_steam` : derniers choix de la fenêtre « Installer un jeu », retenus automatiquement.
- `mute_installer` : coupe la musique des installateurs (activé par défaut). Pendant l'installation, l'appli met en sourdine, via `pactl`, les flux audio de l'installateur : ceux qui portent l'étiquette `fatman.install` (posée par `PULSE_PROP`) ou le nom du programme (`setup.tmp`…). Les autres applications ne sont pas touchées, et le jeu garde le son. WirePlumber retient cette sourdine pour le nom `setup.tmp`.
- `block_installer_web` : empêche l'installateur d'ouvrir une page web à la fin (site du repack), en désactivant `winebrowser` pendant l'installation, et retire les lignes que le repack ajoute au fichier `hosts` du préfixe (activé par défaut). Ce `hosts` ne concerne que Wine, jamais Linux.
- `hide_installer_windows` : en installation automatique, l'installateur tourne dans un Gamescope sans affichage (`--backend headless`) : sa fenêtre de progression et les consoles Windows qu'il ouvre même en mode silencieux restent invisibles (activé par défaut, ignoré si Gamescope est absent). « Réessayer avec la fenêtre » n'est jamais caché. Une installation cachée qui n'écrit plus rien et ne travaille plus (ni processeur ni lectures) pendant 10 minutes est arrêtée (installateur figé sur une erreur invisible) et propose ce bouton ; la vérification finale des fichiers, qui relit tout sans rien écrire, n'est donc plus interrompue. Au-delà de 2 heures sans aucune écriture, l'installation est arrêtée même si elle travaille encore.
- `skip_installer_extras` : empêche les programmes que les repacks lancent en fin d'installation de démarrer : la vérification QuickSFV, dont la fenêtre bloque la fin de l'installation, et l'installateur web de DirectX, inutile avec Proton (activé par défaut).
- `auto_backup`, `auto_backup_keep` : sauvegarde automatique des saves après une partie d'au moins 2 minutes, et nombre de sauvegardes automatiques gardées par jeu (voir « Sauvegarde des saves »).
- `sort`, `filter` : tri (`recent`, `name`, `playtime`, `installed`) et filtre (`all`, `never`, `todo`) de la bibliothèque, retenus automatiquement.
- `cover_size` : taille des jaquettes de la bibliothèque (`small`, `medium`, `large`).
- `watch_dir` : dossier de téléchargements surveillé (vide : désactivé).
- `proton` : chemin d'un Proton par défaut. S'il est vide, l'appli choisit Proton-CachyOS s'il est présent, sinon le GE-Proton le plus récent, sinon n'importe quel Proton trouvé dans `~/.local/share/Steam/compatibilitytools.d` ou `/usr/share/steam/compatibilitytools.d`.

## Compatibilité des DLL (jeux Xbox PC, mods)

Certains jeux placent à côté de leur `.exe` une DLL système modifiée : couche de compatibilité des versions **Xbox PC / GDK**, chargeur de mods, injecteur. Wine utilise sa propre version de ces DLL et ignore celle du jeu, ce qui peut faire planter le jeu au démarrage. Un jeu Unreal affiche par exemple *« The Game has crashed and will close »*, avec `GDKRuntimeInitialize` dans le rapport.

À chaque lancement, l'appli regarde donc le dossier du `.exe`. Si elle y trouve l'une de ces DLL, elle dit à Wine d'utiliser celle du jeu (`WINEDLLOVERRIDES=…=n,b`) : `winmm`, `version`, `dinput8`, `winhttp`, `xinput1_3`, `xinput1_4`, `xinput9_1_0`, `dsound`, `xgameruntime`, `dbghelp`, `msvcp140_atomic_wait`.

`dxgi`, `d3d11` et `d3d12` sont volontairement exclus : ce sont ceux de DXVK/VKD3D.

Si un jeu plante au tout premier lancement, relance-le une fois avant de chercher plus loin. Les rapports de plantage des jeux Unreal se trouvent dans `pfx/drive_c/users/steamuser/AppData/Local/<Projet>/Saved/Crashes/`.

## Ligne de commande

```bash
fatman-games                         # ouvre la fenêtre
fatman-games chemin/vers/setup.exe   # ouvre la fenêtre et lance l'installation
fatman-games --list                  # liste les jeux (identifiant, état, nom)
fatman-games --play hades-ii         # lance un jeu et attend sa fin (menu et Steam)
```

## Dépannage

- **La première installation met une minute avant d'afficher quelque chose** : Proton crée l'environnement Windows du jeu.
- **La carte reste sur « Installation » quelques minutes après la fermeture de l'installateur** : Proton attend la fin des derniers processus Windows. C'est normal.
- **« Aucun jeu trouvé »** ou badge **Échec** : l'installation a été annulée ou a échoué (archive corrompue, disque plein : voir *Journal d'installation*), ou le jeu a été installé ailleurs. Utilise *Réessayer avec la fenêtre*, ou *Changer le .exe… → Autre fichier…*.
- **Le jeu ne démarre pas** : consulte *Journal du dernier lancement* et, s'il y en a un, le rapport de plantage. Essaie un autre Proton dans *Réglages*. Si l'installateur a laissé un dossier `_Redist` (Visual C++, DirectX), lance ces programmes dans le même préfixe :
  `WINEPREFIX=<dossier du jeu>/pfx GAMEID=umu-default umu-run chemin/vers/vcredist.exe`
- **« Disque des jeux introuvable »** : le disque qui contient `games_dir` n'est pas monté.

## Désinstaller l'appli

```bash
./uninstall.sh
```

Ce script retire la commande et les entrées du menu. **Les jeux et les sauvegardes restent** dans le dossier des jeux.

## Développement

```
fatman-games            point d'entrée (CLI + fenêtre)
fatman_games/
  config.py             réglages, Proton disponibles
  detect.py             nom du jeu, recherche du .exe, DLL à privilégier
  library.py            un jeu = un dossier + game.json
  proton.py             umu-run : installation, lancement, temps de jeu, arrêt
  covers.py             jaquettes (boutique Steam)
  steam.py              raccourcis « jeux non-Steam » (VDF binaire)
  steamsync.py          ajout à Steam : images, raccourci, file d'attente tant que Steam est ouvert
  timefmt.py            durées et dates affichées sur les cartes
  saves.py              sauvegarde / restauration des saves, sauvegardes automatiques
  stats.py              sessions de jeu (sessions.jsonl) et sommes par période
  disk.py               taille des jeux, espace libre, avertissement avant installation
  installqueue.py       file d'installation (un installateur à la fois, sur disque)
  watch.py              dossier de téléchargements surveillé
  repack.py             suppression de l'installateur téléchargé (avec garde-fous)
  desktop.py            entrées de menu, icônes, notifications
  audio.py              sourdine de la musique des installateurs (PipeWire)
  ui.py                 fenêtre GTK4 / libadwaita (grille de cartes)
  pages/detail.py       page du jeu (actions, Steam, saves, réglages)
  pages/preferences.py  fenêtre Préférences
  pages/stats.py        page Statistiques (histogramme dessiné avec Cairo)
  pages/cover_picker.py choix de la jaquette
tests/test_core.py      python3 -m unittest discover -s tests
```

**Détection du `.exe`** : l'appli écarte les dossiers système et redistribuables, les utilitaires (désinstalleur, rapporteur de plantage, assistants…) et les fichiers de moins de 200 Ko. Elle classe les autres selon leur taille, leur ressemblance avec le nom du jeu, et donne un bonus aux binaires Unreal `-Win64-Shipping` / `-WinGDK-Shipping`.

**Installation automatique** : l'appli lit le début du `setup.exe` pour reconnaître son type, puis passe les options silencieuses correspondantes.

| Type | Reconnu par | Mode automatique |
|---|---|---|
| Inno Setup (la plupart des repacks) | `JR.Inno.Setup` dans le manifeste | `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /DIR=C:\Games\<nom>` |
| NSIS | `Nullsoft.NSIS` | `/S /D=C:\Games\<nom>` |
| MSI | extension `.msi` | `msiexec /i … /qn TARGETDIR=… INSTALLDIR=…` |
| autre | — | pas de mode automatique : l'installateur s'ouvre |

En mode fenêtre, Inno Setup reçoit quand même `/DIR=C:\Games\<nom>`, pour que ce dossier soit proposé par défaut. Le `.exe` est retenu sans question si l'installateur a renvoyé 0 et si le premier candidat devance le deuxième d'au moins 5 points de score, ou s'il est seul. Certains repacks lancent à la fin l'installation de Visual C++ ou DirectX, dont une petite fenêtre peut alors apparaître.

**Suppression de l'installateur** : le dossier téléchargé n'est supprimé en entier que s'il contient le `setup.exe` et ses archives `.bin`, et que ce n'est ni le dossier personnel, ni Téléchargements, Bureau ou Documents, ni le dossier des jeux. Sinon, seuls le `setup.exe` et ses `.bin` sont supprimés.
