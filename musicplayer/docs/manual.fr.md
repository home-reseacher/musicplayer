# Lecteur de musique - manuel

## 1. Fonctions
- Lit pratiquement tous les formats audio. Le cœur de décodage est FFmpeg ; le son peut sortir au choix via Qt, ALSA (aplay) ou PulseAudio (pacat).
- Lit les tags ID3 (v1, v2.2, v2.3, v2.4, avec correction des erreurs d'encodage cp1251) et toutes sortes de CUE : fichier unique, un fichier par piste, EAC, CUE intégré, tous encodages.
- Lit les CD audio, les images de disque (BIN+CUE, CCD+IMG, NRG, ISO) et les disques Blu-ray non protégés.
- Lecture sans coupure entre les pistes, mode de lecture sélective avec réglages supplémentaires, avance et retour rapides, affichage des scans et des affiches (s'il y en a).
- Les programmes externes utilisés (ffmpeg, ffprobe, MediaInfo, sidplayfp, vgmstream-cli, 7z, cdparanoia) travaillent « sous le capot ».

## 2. Démarrage rapide
Faites glisser des fichiers ou des dossiers dans la fenêtre ou appuyez sur les boutons correspondants de la barre supérieure. Un double-clic sur une ligne ou la barre d'espace lance la lecture.

## 3. Icônes de la barre supérieure
- **Fichiers** - ajouter des fichiers, CUE et images de disque.
- **Dossier** - ajouter un dossier (avec sous-dossiers) ou un disque Blu-ray (dossier BDMV ou ISO).
- **CD audio** - lire un disque du lecteur (/dev/sr0, D: etc.).
- **Vider** - vider la liste et arrêter la lecture.
- **FFmpeg** - chemin de FFmpeg : automatique, dossier tools seul, PATH seul, dossier personnalisé. Seule une variante qui fonctionne est acceptée.
- **Vérifier les composants** - quels programmes externes ont été trouvés.
- **Journal des erreurs** - le contour est vert sans erreur, rouge s'il y en a. Ouvre le journal (section 9).
- **Réduire / développer** - masque les lignes des réglages et de la lecture sélective (les boutons « Répéter » et « Aléatoire » restent), les pochettes et les indicateurs de niveau : la fenêtre devient plus étroite et plus basse, pour les petits écrans. Si la lecture sélective est activée dans la partie réduite, le contour du bouton est rouge et l'écran affiche un rappel. Sur un petit écran, la vue se réduit d'elle-même au tout premier lancement ; ensuite, à la main seulement.
- **Aide** - ce manuel.

Le bouton « Liste de lecture » (après « Dossier ») lit les listes M3U, M3U8, PLS, XSPF, JSPF, WPL, ZPL, ASX, WAX, WVX, B4S et MPCPL ; les chemins Windows et la casse sont pris en compte. Le bouton « Couleur d'éclairage » (à droite de « Vérifier les composants ») change cycliquement l'éclairage : actuel (turquoise), cyan foncé, rouge, violet, blanc, jaune. Les langues du sélecteur sont désignées par deux lettres.

## 4. Réglages
- **Charge de lecture des tags :** *Min.* (un fil, priorité basse, pauses ; le PC reste réactif ; par défaut), *Moy.* (deux fils, priorité basse), *Std.* (vitesse maximale). Les tags sont mis en cache dans le fichier .mplayer_cache.json du dossier personnel.
- **Fréquence de sortie :** *Source* (chaque piste à sa fréquence ; courte pause au changement de fréquence) ou une fréquence fixe de 44,1 à 192 kHz (tout est converti à une seule fréquence, transitions sans pause).
- **Sortie :** Qt, ALSA (aplay) ou PulseAudio (pacat) - les deux derniers sous Linux seulement.
- **Format :** 16 bits, 32 bits ou float (virgule flottante).
- **Langue** de l'interface ; le choix est mémorisé.
- **Échelle de l'interface** (`UI_SCALE` dans `mplayer/settings.py`) : réglage manuel : 1.0 correspond à 100 % (par défaut), 0.85 à 85 %, etc. ; 0.85 convient aux portables 1366x768. Prend effet au lancement.
- Volume 100% - son inchangé ; en dessous de 100% le son est atténué selon une échelle quadratique (la valeur en dB est affichée sur l'indicateur).

## 5. Lecture sélective
Activez l'interrupteur, cochez les parties du fichier (début, milieu, fin) et la durée : 10, 15, 25, 30 ou 50 s. De chaque morceau sont jouées les parties choisies ; les parties qui se chevauchent sont fusionnées. Si le mode est activé mais qu'aucune partie n'est cochée, le morceau est joué en entier tout de suite et l'interrupteur se désactive de lui-même après 3 secondes. Les boutons de retour/avance rapides appliquent la même logique à un morceau voisin.

## 6. Boutons de lecture
Les boutons n'ont pas de texte ; les info-bulles apparaissent au survol.

- **Précédent / Suivant** (contour orange). Clic : morceau précédent / suivant. Maintien de plus de 2 s : parcours de la liste (d'abord lentement, puis plus vite) ; au relâchement, la ligne sélectionnée est lue.
- **Retour rapide / Avance rapide** (contour jaune). Moins de 3 s : lecture du début, du milieu et de la fin du morceau précédent / suivant, puis la lecture continue dans la liste. Plus de 3 s : défilement dans le morceau courant tant que le bouton est maintenu.
- **Lecture / pause** (contour vert), **Arrêt** (sans contour).
- Si l'on déplace le curseur hors du bord du bouton et qu'on le relâche, l'action en cours est annulée.
- La vitesse de défilement se règle avec les touches [ et ] ou en lançant allplayer --wind 20 ; la valeur permanente est WIND_SPEED dans mplayer/settings.py.

## 7. Boutons de filtre
Six filtres : RG (Replay Gain, EBU R128), ORC (Old Recording Cleaner), VCS (Vinyl Crackles Softener), CR (Cassette Restoration), NRS (Noisy Recording Salvage), MP3AS (MP3 Artifact Softener). La chaîne ffmpeg est construite dans l'ordre fixe RG, ORC, VCS, CR, NRS, MP3AS ; les boutons s'appuient dans n'importe quel ordre. Un bouton a quatre positions. 1) Éteint. 2) Un appui - allumé, éclairage vert (paramètres par défaut). 3) Deuxième appui - éclairage jaune : allumé avec des paramètres modifiés (s'ils ont été changés maintenant ou avant ; sinon le filtre s'éteint). 4) Avec le bouton « Mode expert » enfoncé (le bouton rouge à moitié enfoncé sous le bouton « Suivant », son libellé à gauche), le deuxième appui sélectionne le filtre : éclairage rouge et fenêtre de réglages (les paramètres modifiés s'appliquent s'il y en a, sinon ceux par défaut). Appuyer de nouveau sur le filtre sélectionné ou sur un autre bouton retire la sélection : l'éclairage devient jaune si les paramètres ont été modifiés, sinon le filtre s'éteint. Le bouton « Mode expert » agit comme un volet : à l'appui, le volet au-dessus de la fenêtre de réglages glisse vers la gauche. Tant qu'aucun filtre n'est choisi, la fenêtre affiche un avertissement (« à vos risques et périls ») ; en choisissant un filtre, les réglages le remplacent comme un tambour qui tourne de haut en bas. La fenêtre montre 2-3 paramètres dans les limites de ±50% des valeurs habituelles ; un changement s'entend après environ une demi-seconde.

## 8. Écran, horloge et volume
- À gauche de l'écran : nombre de lignes de la liste, progression de la lecture des tags, nombre d'erreurs et messages.
- À droite : artiste et titre, puis les informations MediaInfo : format, avec / sans perte, fréquence, profondeur de bits, canaux, débit et mode (VBR/CBR), taille du fichier ; album, numéro de piste, année, genre, encodeur ; fréquence et format de sortie actuels.
- Les indicateurs de temps et de volume ont l'aspect de l'écran et se trouvent en bas à droite de la fenêtre. Le curseur de temps se fait glisser ou on clique dans sa rainure ; le volume se règle au curseur ou à la molette.

Tous les réglages (filtres et boutons, lecture sélective, source et dossier, langue, éclairage, taille de fenêtre) sont enregistrés à la sortie ; la liste du dernier lancement est restaurée, sauf les CD.

Les boutons « Répéter » et « Aléatoire » (avant le bloc « Lecture sélective ») fonctionnent comme sur les lecteurs matériels et ne se gênent pas. « Répéter » tourne en cycle : arrêt, un morceau (éclairage vert), toute la liste ou le disque (éclairage jaune). « Aléatoire » (éclairage vert) : chaque morceau une fois par tour, puis la lecture s'arrête ; avec la répétition de la liste, les tours se suivent sans arrêt. La répétition d'un morceau l'emporte sur l'ordre aléatoire. « Suivant » et « Précédent » respectent les deux modes : avec la répétition de la liste, « Suivant » sur le dernier morceau passe au premier ; en ordre aléatoire, « Précédent » revient au morceau lu auparavant.

Les boutons de filtre sont disposés en deux colonnes de trois : RG et ORC, VCS et CR, NRS et MP3AS. RG est l'égalisation du volume. Elle ne se commute qu'avec le « Mode expert » activé : un appui allume et sélectionne RG (éclairage rouge, le réglage dans la fenêtre est un commutateur à quatre positions), un deuxième appui éteint ce filtre ; un RG allumé mais non sélectionné est marqué par un éclairage orange. Les positions : 1/R128 - norme EBU R128 (loudnorm), égalise tout l'enregistrement ; 2/DAN - normalisation dynamique (dynaudnorm), le meilleur compromis, par défaut ; 3/DAN-L - pareil, plus doux ; 4/CMP+DAN - compresseur et normalisation dynamique, l'égalisation la plus forte. Les info-bulles des positions apparaissent au survol.

Les deux indicateurs de niveau (L et R ; par défaut barres à LED, les aiguilles s'activent avec la constante METER_STYLE dans `mplayer/settings.py`) montrent le niveau avant le réglage de volume : par défaut le VU classique (moyenne, inertie d'environ 300 ms) ; le PPM de crête s'active avec la constante METER dans `mplayer/settings.py`. La couleur de l'échelle ne dépend pas de l'éclairage de l'écran.

L'info-bulle avec le chemin complet du fichier dans la liste apparaît après 3 secondes, le curseur restant immobile sur une ligne (HOVER_SECONDS dans `mplayer/settings.py`).

Les enregistrements multicanaux sont mixés en stéréo ; constante DOWNMIX dans `mplayer/settings.py` : « standard » - mixage ordinaire, « voice » - centre plus fort (voix plus intelligible).

Pour le casque, HEADPHONES : « crossfeed » (mélange partiel des canaux) ou « earwax » (élargissement de l'image) ; désactivé par défaut. Agit à partir du morceau suivant. « hrir » - haut-parleurs virtuels (un réglage spécial fondé sur une base de données psychoacoustiques) : HRIR_DIR est le dossier de fichiers du type `*_distcm_300_el_0_az_30.wav`. Prenez la version anechoic (anéchoïque). HRIR_EARS - numéros de canal de l'oreille gauche et droite dans le fichier (0 et 1 par défaut), HRIR_GAIN - gain, dB. La stéréo est jouée comme deux enceintes à ±30°, les enregistrements multicanaux comme du 5.1. Pour le casque uniquement.

Les filtres se changent à la volée sans coupure du son : le changement s'entend après environ une demi-seconde. Au prochain lancement, la lecture continue à l'endroit où le programme a été fermé (RESUME dans `mplayer/settings.py`).

## 9. Journal des erreurs
Affiche les erreurs de lecture. L'éclairage du bouton est rouge s'il y a des erreurs dans le journal. **Enregistrer le journal** l'écrit dans un fichier texte. **Effacer le journal** supprime les entrées et l'éclairage du bouton devient vert. Vider la liste de musique n'efface pas le journal.

## 10. Vue de la liste
- **Liste** (vue fixe) : n°, titre, artiste, album, durée ; le tiers droit de la fenêtre montre les scans de disques et les affiches de l'album ou de l'artiste courant. Ils sont cherchés dans le dossier de l'album et dans les sous-dossiers Scans, Covers, Artwork, Arts, Booklet, Posters, Сканы, Обложки, Афиши ; pour CD1/CD2, aussi un niveau plus haut ; si l'album n'a pas d'images, dans le dossier de l'artiste. Une image reste fixe ; plusieurs changent toutes les 10 s (un clic les fait défiler à la main).
- Clic droit sur une ligne : « Lire » et « Informations sur le fichier » (rapport complet de MediaInfo).

## 11. Raccourcis
Espace - lecture / pause. *[* et *]* - vitesse de défilement. Double-clic - lire le morceau sélectionné. La molette ne fonctionne que dans la liste de musique, sur les boutons de réglage des filtres et sur le réglage de volume.

## 12. Limites
- Les disques protégés contre la copie ne sont pas pris en charge. MDS/MDF, CHD, CD+G et .toc de cdrdao ne sont pas pris en charge.
- La sortie est toujours en stéréo : les enregistrements multicanaux sont mixés en deux canaux. Les SID jouent 3 minutes.
- Les messages des programmes externes et la fenêtre « Informations sur le fichier » ne sont pas traduits.
