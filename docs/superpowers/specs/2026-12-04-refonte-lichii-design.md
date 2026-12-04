# Refonte visuelle « façon Lichii » — design

Maquettes de référence : canevas « FatMan — refonte » (planches *Bibliothèque* et *Logo*).

## Intention

À l'ouverture, la fenêtre laisse un grand vide à droite de la grille, et l'interface fait encore « app GTK par défaut ». L'utilisatrice veut une bibliothèque épurée, moderne et belle, dans l'esprit de Lichii :
- fond sombre uniforme ;
- un grand bandeau pour le dernier jeu ;
- une grille de jaquettes qui remplit la largeur ;
- des contrôles discrets.

Elle veut aussi une identité propre à FatMan : une icône « pro », en lien avec le nom, de la même famille que celle de son autre app, GitHub Hub.

## Objectifs

- La grille remplit toute la largeur disponible, quelle que soit la taille de la fenêtre : plus de vide à droite.
- La bibliothèque suit la planche *Bibliothèque* : en-tête, bandeau, grille et palette.
- L'icône validée (le bonhomme, planche *Logo*) remplace l'ancienne.
- Toute l'app passe dans la nouvelle palette sombre, pages de détail, Préférences et Statistiques comprises.

## Non-objectifs

- Pas de vue en liste, ni d'onglets par plateforme (ceux de Lichii).
- Pas de refonte de la mise en page des pages de détail, Préférences et Statistiques : elles prennent seulement les nouvelles couleurs.
- Aucune fonction retirée : tout ce que la carte permet aujourd'hui reste accessible.

## Anti-objectifs (échec même si « ça marche »)

- Une action perdue : réessayer une installation, choisir le .exe, la file d'installation, Steam, désinstaller…
- Des jaquettes floues ou étirées sur écran HiDPI : voir la correction `_CoverArt` du 30/11.
- Une icône qui déborde de sa tuile dans le dock KDE, qui rend les SVG avec Qt : pas de `clipPath`.
- Des textes illisibles : le contraste doit tenir sur le fond sombre.

## Contraintes

- GTK4 et libadwaita ≥ 1.6, PyGObject. Le style passe par le CSS GTK, qui accepte `linear-gradient`, `box-shadow` et `@define-color`.
- Le thème sombre est forcé (`Adw.StyleManager`, `FORCE_DARK`), quel que soit le thème du système.
- GTK ne peut pas être lancé dans l'environnement de travail de Claude : le contrôle visuel revient à l'utilisatrice.
- Tout se fait sur `main` (une seule branche), sans pousser sans demande.

## Approches envisagées

1. **Restyler l'existant en CSS seulement.** C'est rapide, mais ça ne règle ni l'en-tête (barre libadwaita standard) ni le remplissage de la grille.
2. **Refaire la bibliothèque en widgets GTK personnalisés, avec une palette globale en CSS.** C'est l'approche retenue : en-tête, bandeau et cartes sont reconstruits, et les autres pages profitent de la palette.
3. **Passer à une interface web (WebKit) comme GitHub Hub.** Cela casserait l'intégration GTK (glisser-déposer, dialogues, Steam) et demanderait une réécriture complète. Écartée.

## Le design

### Identité

- **Icône :** le bonhomme validé, dans `data/fatman-games.svg` (déjà en place) : buste en poire sans cou, casque, manette, sur une tuile en dégradé de 256 px avec 8 px de marge et un rayon de 58. Pas de `clipPath` : le corps suit lui-même les coins de la tuile.
- **Palette :**

  | Rôle | Couleur |
  |---|---|
  | Fond | `#141019` |
  | Surfaces (pastilles, champs, boutons ronds) | `#1e1826` |
  | Bordures | `#2c2436` |
  | Texte | `#f6f1f9` |
  | Texte secondaire | `#9a8fa6`, ou `#b3a9be` sur les surfaces |
  | Accent : dégradé à 120° | `#ff9a4d` → `#ff4f6d` (55 %) → `#d9338f` |
  | Accent uni (contours, liens) | `#ff4f6d` |
  | État « en cours » | `#ffb547` |
  | État « à faire » | `#ff9db0` |

- **Typographie :**
  - Logotype « FatMan » et titre du bandeau en **Bowlby One** (licence OFL), embarquée dans `data/fonts/` et chargée au démarrage.
  - Tout le reste dans la police du système.
  - Si la police est absente, on retombe sur la police système en gras, sans erreur.

### En-tête (remplace la `Adw.HeaderBar` actuelle)

De gauche à droite :
1. L'icône (36 px) et « FatMan » en Bowlby One.
2. Les filtres en pastilles : *Tous*, *Jamais lancés*, *À configurer*. Ce sont les `library.FILTERS` ; la pastille active est claire sur fond sombre.
3. Un espace flexible.
4. La recherche : champ arrondi, loupe, et l'indication « Ctrl F » quand le champ est vide.
5. Des boutons ronds : *Installer un jeu* (+), *Statistiques*, *Préférences*, puis un menu « … » qui garde *Actualiser* et *Mettre à jour tous les jeux dans Steam*.

L'en-tête reste déplaçable comme une barre de titre et garde les boutons de fenêtre.

### Bandeau « Reprendre »

- Même choix de jeu qu'aujourd'hui (`_hero_game`).
- À gauche :
  - une pastille d'état (*Reprendre* / *Prêt à jouer* / *En cours de jeu*) ;
  - la ligne de faits (dernière partie, temps total) ;
  - le titre en Bowlby One (environ 54 px, sur deux lignes au plus) ;
  - le bouton *Jouer* (ou *Arrêter*) en pilule avec le dégradé d'accent, suivi d'un bouton rond « … » qui ouvre le menu du jeu.
- À droite, la jaquette du jeu (environ 172 × 230), arrondie, avec une ombre.
- Il n'y a plus d'image floutée en fond.
- Le bandeau est masqué pendant une recherche et quand aucun jeu n'est prêt, comme aujourd'hui.

### Barre de la bibliothèque

« Bibliothèque », suivi du nombre de jeux, puis à droite :
- un bouton *Trier* (menu des `library.SORTS`, libellé = tri actif) ;
- un bouton *Taille* (petite / moyenne / grande), mémorisé dans la configuration (`cover_size`).

### Grille

- Les cartes remplissent la largeur : le nombre de colonnes dépend de la largeur disponible et de la taille choisie, et la largeur des cartes s'ajuste pour remplir la ligne.
- Largeur de base par taille : petite 140, moyenne 170, grande 210 px. Gouttière 20 px, rangées espacées de 24 px.
- Chaque carte, sans fond de carte :
  - la jaquette (3:4, coins de 14 px) ;
  - dessous, le nom (gras, une ligne avec points de suspension) ;
  - une ligne d'état en couleur : gris pour le temps de jeu ou « Jamais lancé », jaune `#ffb547` pour « Installation… », rose `#ff9db0` pour un état qui attend une action (choisir le .exe, échec, en file).
- **Pastilles sur la jaquette :** « Patiente… », « En attente », « Échec » et « En jeu » restent en bas à gauche. L'installation affiche une barre de progression fine en dégradé sur la jaquette.
- **Boutons visibles sur la jaquette** *(décidé par l'utilisatrice)* :
  - un jeu qui attend une action garde un petit bouton toujours visible en bas de la jaquette : *Réessayer* (échec d'installation) ou *Choisir le .exe* ;
  - au survol d'un jeu prêt, un bouton Jouer rond (dégradé d'accent) apparaît au centre de la jaquette, ou *Arrêter* si le jeu tourne ;
  - les autres états n'ont pas de bouton visible : leurs actions restent dans le menu.
- **Interactions :**
  - clic : page de détail ;
  - double-clic ou Entrée : jouer (si le jeu est prêt) ;
  - Espace : page de détail ;
  - clic droit ou bouton « … » au survol : le menu du jeu actuel, qui contient aussi toutes les actions de la carte (*Réessayer avec la fenêtre*, *Choisir le .exe*…), même celles qui ont un bouton visible ;
  - focus clavier et survol : contour de 2,5 px `#ff4f6d`, décalé de 3 px.
- **Dernière case :** « Installer un jeu » en pointillés, qui ouvre le sélecteur d'installateur.
- **Jaquettes :** toujours nettes en HiDPI, rendues à la taille réelle de la carte (prolongement de `_CoverArt`).

### Reste de l'app

- La palette s'applique partout via les couleurs nommées de libadwaita (`window_bg_color`, `view_bg_color`, `card_bg_color`, `accent_bg_color` = `#ff4f6d`, etc.).
- Les pages de détail, Préférences et Statistiques gardent leur mise en page.
- La section « À installer » (dossier surveillé) et le pied « espace disque » restent, aux nouvelles couleurs.

## Précisions (relecture)

- **Bandeau :** `_hero_game` ne choisit que des jeux prêts (`READY`). Les états du bandeau se limitent donc à *Reprendre*, *Prêt à jouer* et *En cours de jeu*.
- **Tri et filtres :** les filtres quittent le menu actuel « Trier et filtrer » et deviennent les pastilles de l'en-tête. Le bouton *Trier* ne contient plus que les tris. La pastille du filtre `todo` affiche le libellé court « À configurer » ; `library.FILTERS` garde son texte long pour l'infobulle *(choix de Claude)*.
- **En-tête :** l'en-tête personnalisé n'existe que sur la page Bibliothèque. Les pages de détail, Préférences et Statistiques gardent leur `Adw.HeaderBar` avec le bouton retour. Ctrl+F, Ctrl+O, F5 et Ctrl+Q restent inchangés *(choix de Claude)*.
- **Largeur :** le `Adw.Clamp` passe de 1280 à 1600 px, pour éviter un bandeau démesuré sur écran ultra-large. La grille remplit toute la largeur jusqu'à cette limite *(choix de Claude)*.
- **Jaquettes :** elles sont recalculées quand la largeur des cartes change, avec un cache par largeur arrondie (paliers de 10 px) pour ne pas retravailler l'image à chaque pixel de redimensionnement *(choix de Claude)*.

## Laissé au builder

- Comment mesurer et répartir la largeur (FlowBox avec calcul de colonnes, ou `Gtk.Grid` / layout perso), du moment que le résultat remplit la ligne.
- La façon de charger la police (PangoCairo / fontconfig), avec un repli silencieux.
- Les tests unitaires des parties pures : calcul de colonnes et de largeur, choix de la couleur de ligne d'état, lecture de `cover_size`.

## Police

Le téléchargement de Bowlby One est validé par l'utilisatrice : `BowlbyOne-Regular.ttf` et sa licence `OFL.txt`, depuis le dépôt officiel `google/fonts` sur GitHub, vers `data/fonts/`.
