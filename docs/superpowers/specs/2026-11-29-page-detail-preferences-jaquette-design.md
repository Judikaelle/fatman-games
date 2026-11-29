# Page de détail, préférences, choix de la jaquette — conception

Propositions 1 à 3. À construire après le plan « ajout automatique à Steam »,
qui ajoute au passage un menu principal dans la barre de titre
(`open-menu-symbolic`) que cette conception réutilise.

## Pourquoi

Le menu ⋮ de chaque carte rassemble 12 actions, et une bonne partie des
informations d'un jeu n'est visible nulle part (temps de jeu détaillé, saves,
état dans Steam). Les réglages généraux s'éditent à la main dans `config.json`.
Une jaquette mal trouvée ne se corrige qu'en remplaçant un fichier. Le but :
une appli plus moderne, où l'on voit tout d'un jeu au même endroit et où rien
n'exige d'ouvrir un fichier.

## Objectifs

1. **Page de détail du jeu** ouverte par un clic sur la jaquette.
2. **Fenêtre Préférences** pour tous les réglages de `config.json`.
3. **Changer la jaquette** depuis l'appli : autre résultat de la boutique
   Steam, image du disque, ou retour à l'automatique.

## Non-objectifs

- Modifier la façon dont les jeux sont installés ou lancés.
- Déplacer les jeux quand on change le dossier des jeux.
- Une source d'images autre que la boutique Steam (SteamGridDB, etc.).

## Anti-objectifs

- Une page qui cache le bouton Jouer ou ajoute un clic pour lancer un jeu :
  « Jouer » reste sur la carte.
- Perdre une action existante en allégeant le menu ⋮ : tout ce qui en sort
  doit être sur la page de détail.

## Approches

- **Retenue : navigation libadwaita (`Adw.NavigationView`).** La bibliothèque
  est la page racine ; la page de détail glisse par-dessus, avec le bouton
  retour, Échap et le bouton « précédent » de la souris. C'est le modèle de
  GNOME Logiciels et de Steam.
- Écartée : un panneau latéral (`Adw.OverlaySplitView`). Il rétrécit la grille et
  laisse peu de place à la grande illustration.
- Écartée : une boîte de dialogue par jeu. Elle ressemble à l'actuelle fenêtre
  Réglages et ne permet pas une vraie page.

## Conception

### Code

`ui.py` fait déjà 1 200 lignes. Les nouvelles vues vont dans des modules à part :
`fatman_games/pages/detail.py`, `fatman_games/pages/preferences.py`,
`fatman_games/pages/cover_picker.py`. Ils reçoivent la fenêtre et appellent ses
actions (`win.play`, `win.steam`…) plutôt que de les dupliquer.

### 1. Page de détail

- **Ouverture** : clic simple sur la jaquette (ou Espace quand la carte a le
  focus). *Changement* : le double-clic sur la jaquette ne lance plus le jeu,
  puisque le premier clic ouvre la page. Jouer = bouton de la carte, ou Entrée.
- **En-tête** : la grande illustration (`hero.jpg`, sinon la jaquette floutée,
  sinon le dégradé actuel), le logo (`logo.png`) ou à défaut le nom en grand,
  et un grand bouton Jouer / Arrêter.
- **Ligne d'informations** : temps total, dernière partie, installé le, taille
  sur le disque (voir la conception 4-9), Proton utilisé.
- **Groupes** (`Adw.PreferencesGroup`, une colonne de 720 px au maximum) :
  - *Steam* : état (dans Steam, en attente, absent) et boutons Ajouter / Mettre à
    jour / Retirer.
  - *Saves* : les 5 dernières sauvegardes avec leur date (« Restaurer »),
    « Sauvegarder maintenant », « Toutes les sauvegardes… » (dialogue actuel).
  - *Réglages* : une ligne qui ouvre la fenêtre Réglages actuelle.
  - *Jaquette* : « Changer la jaquette… » (point 3).
  - *Avancé* : Ouvrir le dossier, Journal d'installation, Journal du dernier
    lancement, Changer le .exe…, Forcer l'arrêt, Supprimer l'installateur…,
    Désinstaller… (en rouge).
- La page se met à jour quand le jeu démarre ou s'arrête, comme les cartes.
- **Menu ⋮ allégé** : Réglages…, Ajouter à Steam / Retirer de Steam,
  Ouvrir le dossier, Désinstaller…. Le reste n'est plus que sur la page.

### 2. Préférences

- Entrée « Préférences » dans le menu principal, raccourci `Ctrl+,`.
- `Adw.PreferencesDialog`, enregistrement immédiat dans `config.json` :
  - *Bibliothèque* : dossier des jeux (sélecteur de dossier). Un message
    prévient que les jeux déjà installés restent dans l'ancien dossier.
  - *Proton* : Proton par défaut (même liste que dans les réglages par jeu,
    « Automatique » en premier).
  - *Installation* : installation automatique, supprimer l'installateur,
    ajouter à Steam, couper la musique, bloquer les pages web, ne pas lancer les
    extras, cacher les fenêtres. Chaque ligne reprend l'explication du README en
    sous-titre court.
  - *Saves* : sauvegarde automatique après chaque partie et nombre gardé
    (conception 4-9).

### 3. Changer la jaquette

- Dialogue avec un champ de recherche pré-rempli avec le nom du jeu et la liste
  des résultats de la boutique Steam (`storesearch`, déjà utilisé) : vignette,
  nom, année si disponible. Seul le texte cherché est envoyé, comme aujourd'hui.
- Choisir un résultat : `steam_appid` est remplacé, `cover.jpg`, `hero.jpg`,
  `header.jpg` et `logo.png` sont retéléchargés. Si le jeu est dans Steam, il
  est mis en attente de mise à jour (`steam_pending`), ce qui lui envoie les
  nouvelles images.
- « Choisir une image… » : sélecteur de fichier (PNG, JPEG, WebP), image
  convertie en JPEG par GdkPixbuf dans `cover.jpg`. Le jeu est marqué
  `cover_custom = true` pour ne plus jamais être écrasé automatiquement.
- « Revenir à l'automatique » : remet `cover_custom` à faux et relance la
  recherche.

## Laissé au constructeur

- Les tailles exactes, les espacements et les animations de la page de détail.
- Le flou de la jaquette de secours (GSK ou image réduite puis agrandie).
- L'emplacement des tests : la logique pure (choix des images de l'en-tête,
  téléchargement après changement d'appid) est testée ; les vues GTK sont
  vérifiées à la main.

## Décisions prises après relecture (choix de Claude)

- **Changement de jaquette** : choisir un autre résultat remplace les quatre images ;
  une image que le nouveau jeu n'a pas (logo, illustration) est supprimée, pour ne
  jamais mélanger deux jeux. « Choisir une image… » ne remplace que `cover.jpg` et
  garde l'illustration et le logo. `cover_custom` empêche seulement d'écraser
  `cover.jpg` ; la mise à jour dans Steam envoie la jaquette personnalisée.
  « Revenir à l'automatique » sans résultat : la carte reprend le dégradé.
- **Clavier sur la grille** : Entrée et Espace ne valent que si une carte a le focus ;
  dans le champ de recherche, ils tapent du texte.
- **Dépendance** : construit après la fusion de la branche `steam-auto-ajout`, sur ses
  noms réels (`steamsync`, `steam_pending`, menu principal).
