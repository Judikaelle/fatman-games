# Ajout automatique à Steam — conception

## Pourquoi

Les jeux installés par FatMan doivent arriver tout seuls dans Steam, avec le maximum
d'informations (images, icône, dernière partie), pour être lancés depuis Steam
(Big Picture, manette). Aujourd'hui, il faut cliquer « Ajouter à Steam » jeu par jeu,
et seule la jaquette verticale est envoyée.

## Objectifs

- Une option **« Ajouter à Steam »** dans la fenêtre « Installer un jeu », activée par
  défaut et retenue comme les deux autres (`auto_steam` dans `config.json`).
- Quand le jeu passe à l'état *prêt* (choix automatique ou manuel du `.exe`), il est ajouté
  à Steam si l'option était cochée pour ce jeu.
- Steam reçoit tout ce qu'un raccourci non-Steam accepte :
  - `grid/<appid>p.jpg` : jaquette verticale (`cover.jpg`, déjà fait) ;
  - `grid/<appid>_hero.jpg` : grande illustration (`hero.jpg`, téléchargée si absente) ;
  - `grid/<appid>.jpg` : bannière horizontale (`header` / `main_capsule` de la boutique) ;
  - `grid/<appid>_logo.png` : logo, si on le trouve (voir plus bas) ;
  - l'icône (`icon.png`), déjà faite ;
  - `LastPlayTime` = `last_played` de FatMan, pour le tri « Joué récemment » ;
  - `tags` = `{"0": "FatMan"}`, pour la collection (à vérifier dans Steam).
- Un bouton **« Mettre à jour dans Steam »** (menu ⋮ du jeu, et une action globale pour
  tous les jeux déjà dans Steam) renvoie images et métadonnées.

## Non-objectifs

- **Temps de jeu dans Steam** : impossible. Steam ne compte pas le temps des jeux
  non-Steam (vérifié : rien dans `localconfig.vdf` pour le raccourci « Observation »),
  et le temps des vrais jeux Steam est stocké chez Valve. FatMan continue de compter
  le temps des parties lancées depuis Steam et l'affiche dans FatMan.
- Importer les jeux Steam dans FatMan (sens inverse).

## Anti-objectifs

- Fermer Steam sans accord : un jeu Steam ou un téléchargement en cours serait coupé.
- Abîmer `shortcuts.vdf` : écriture atomique et copie `.fatman-bak`, déjà en place, à garder.

## Contrainte

Steam réécrit `shortcuts.vdf` quand il se ferme : on n'écrit que Steam fermé.

## Approches

- **A, retenue : ajout en attente.** Steam fermé → ajout immédiat et silencieux.
  Steam ouvert → le jeu est marqué « en attente de Steam » ; un toast propose
  « Redémarrer Steam maintenant », et sinon l'ajout se fait dès que FatMan voit
  Steam fermé.
- B : fermer et relancer Steam automatiquement. Écartée, parce qu'elle coupe un jeu ou
  un téléchargement Steam.
- Écrire pendant que Steam tourne, puis le laisser relire : impossible, Steam écrase
  le fichier.

## Conception

- `Game` reçoit `steam_pending: bool` (en attente d'écriture dans Steam) et
  `auto_steam: bool` (choix fait à l'installation).
- `steam.add()` prend toutes les images (`cover`, `hero`, `header`, `logo`) et
  `last_played`, et écrit `tags`. Une même fonction sert à l'ajout et à la mise à jour.
- `covers.py` gagne une fonction `fetch_steam_art(game)` qui télécharge `header.jpg`
  (clés boutique `header_2x`, `header`, `main_capsule`) et `logo.png` dans le dossier du jeu.
  Le logo n'est pas dans l'API de la boutique : on essaie l'ancien chemin
  `steam/apps/<id>/logo.png`, puis la copie locale de Steam
  (`appcache/librarycache/<id>/**/logo.png`) si le jeu y est. Sans logo, rien n'est écrit.
- Traitement de la file d'attente : une fonction `flush_pending()` écrit d'un coup tous les
  jeux `steam_pending` (une seule lecture/écriture de `shortcuts.vdf`). Elle est appelée :
  - au démarrage de FatMan, si Steam est fermé ;
  - par le minuteur existant (`_poll_running`), quand Steam passe d'ouvert à fermé ;
  - par le bouton « Redémarrer Steam maintenant » du toast (`_with_steam_closed`).
- Badge discret « En attente de Steam » sur la carte tant que `steam_pending` est vrai.
- Le menu ⋮ propose toujours « Retirer de Steam », qui annule aussi une attente.
- README : option décrite, temps de jeu expliqué.

## Temps de jeu plus lisible dans FatMan

Comme Steam ne peut pas l'afficher, FatMan le montre mieux. Aujourd'hui, sur une carte, la
durée n'apparaît que dans l'infobulle ; la ligne visible dit seulement « Joué hier ».

- **Carte** : la ligne sous le nom affiche les deux informations, avec une petite icône
  d'horloge : `🕑 12 h 30 · hier`. Un jeu jamais lancé affiche « Jamais lancé ». Moins d'une
  minute de jeu affiche « hier » seul.
- **Format des durées** : `45 min`, `3 h 05`, puis `12 h` sans les minutes à partir de
  10 h, où elles n'apportent plus rien.
- **Jeu en cours** : la carte affiche la durée de la session en cours (`En jeu depuis 25 min`),
  rafraîchie chaque minute, en plus du total.
- **Bandeau « Reprendre »** : inchangé sur le fond (dernière partie et total), avec le même
  format de durée.
- L'infobulle garde la date d'installation.

## Laissé au constructeur

- L'emplacement exact du bouton global « Mettre à jour dans Steam ».
- Le format de la bannière (`header` en 460×215, ou `main_capsule` en 616×353 : Steam
  accepte les deux).
- Les tests : VDF avec `tags` et `LastPlayTime`, `flush_pending` sur un faux dossier Steam.
