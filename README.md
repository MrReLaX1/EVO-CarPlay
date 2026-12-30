# EVO-CarPlay

> **Projet vibe codé** avec Claude : les idées et les essais en jeu viennent de moi, le code vient de l'IA. C'est fait pour le plaisir, il peut rester des bugs.
>
> **Vibe-coded** with Claude: the ideas and the in-game testing are mine, the code is the AI's. It's made for fun, so there may still be bugs.

**CarPlay et Android Auto pour Assetto Corsa EVO !**<br>CarPlay and Android Auto for Assetto Corsa EVO!

[Français](#français) | [English](#english)

<p align="center">
  <img src="images/apercu.png" width="100%" alt="EVO-CarPlay sur trois écrans de voiture : la carte, l’accueil et un écran vertical">
</p>

## Français

Ta musique et la carte du jeu, en direct sur l'écran central de ta voiture. Tout se commande en jeu, en cliquant sur l'écran.

- **Musique** : Spotify ou Apple Music, avec pochette, lecture, pause, piste suivante et volume.
- **Radio** : 29 stations françaises en direct, avec leur logo, et le titre en cours quand la station le donne.
- **Son de la voiture** : la musique et la radio sortent des portières et suivent ta tête, comme si tu étais au volant. Ceux qui regardent ton partage du jeu sur Discord les entendent aussi. Pour l'enlever : Réglages, Son, Normal.
- **Carte du monde ouvert** : ta position, les autres joueurs, les points d'intérêt, ton tracé GPS et un zoom.
- **Tes potes** : choisis-les dans la liste des joueurs, leur flèche passe en jaune sur la carte et l'app s'en souvient.
- **Deux styles** : A façon CarPlay, B façon Android Auto. Les écrans verticaux ont leur propre disposition.
- **Mode nuit** : l'écran s'assombrit de 19 h 30 à 7 h 30 (heure du jeu), ou quand tu allumes tes phares. La luminosité se règle aussi.
- **Toucher** : rien à régler, sur 21 voitures, même la tête tournée.
- **Volant fluide à la manette** : quand tu braques à fond au stick, le volant à l'écran tourne en douceur au lieu de sauter d'un bout à l'autre. Ta conduite ne change pas. Choisis sa vitesse dans les réglages de l'app, de 1 (le plus vif) à 5 (le plus doux), ou laisse « Non » si tu joues avec un vrai volant.
- **Fenêtre de l'app** : façon CarPlay elle aussi. Tu y commandes la musique, la radio et le style de l'écran, même jeu fermé.
- **Langue** : français ou anglais, avec le drapeau en bas à gauche de la fenêtre de l'app. L'écran de la voiture suit.
- **Mises à jour** : l'app propose les nouvelles versions publiées ici.

**Nouveau dans la 4.4** : le volant fluide à la manette, avec cinq vitesses au choix dans les réglages de l'app. Il est sur « Non » au départ.<br>**Dans la 4.3** : une nouvelle fenêtre façon CarPlay, avec un petit « i » pour les astuces, les vrais logos des radios, et le CarPlay s'affiche aussi sur les Mercedes-AMG A 45 S, G 63 et GT 63.

<p align="center">
  <img src="images/musique.png" width="49%" alt="La page Musique">
  <img src="images/radio.png" width="49%" alt="La page Radio, une station en direct">
  <img src="images/stations.png" width="49%" alt="La liste des stations de radio">
  <img src="images/reglages.png" width="49%" alt="La page Réglages">
  <img src="images/potes.png" width="49%" alt="La liste des joueurs, où choisir ses potes">
  <img src="images/nuit.png" width="49%" alt="La carte en mode nuit">
</p>

### Installation

1. Télécharge [EVO-CarPlay.exe](https://github.com/MrReLaX1/EVO-CarPlay/raw/4.4/EVO-CarPlay.exe).
2. Ferme le jeu, ouvre l'app et clique « Installer ».
3. Laisse-la ouverte pendant que tu joues : elle envoie ta musique et tes clics à l'écran. Si tu fermes sa fenêtre, elle continue en icône près de l'heure.

<p align="center">
  <img src="images/fenetre.png" width="49%" alt="La fenêtre de l’app EVO-CarPlay">
  <img src="images/volant.png" width="49%" alt="Les réglages de l’app, avec les vitesses du volant fluide">
</p>

Il faut Windows 10 ou 11 et le jeu sur Steam. L'app n'est pas signée : Windows peut afficher un avertissement à la première ouverture.

### Astuces

Elles sont aussi dans l'app, derrière le petit « i » en bas à gauche.

- **L'écran de la voiture reste noir** : dans le jeu, va dans Paramètres, Vidéo, Graphismes et mets tout en bas « Nombre d'affichages de dash » sur « Tous afficher ». Il le faut pour les Mercedes-AMG A 45 S, G 63 et GT 63, et pour toutes les voitures avec les préréglages « Très bas » et « Faible ».
- **Le CarPlay a disparu** : une mise à jour du jeu ou une vérification Steam l'enlève. Ferme le jeu, rouvre l'app et clique « Mettre à jour ».
- **Ta musique s'entend dans tes clips** : sur l'écran de la voiture, va dans Réglages, Son et choisis « Normal ».
- **Spotify ou Apple Music est presque muet** : rouvre l'app, puis relance la musique.
- **Un autre souci** : dans les réglages de l'app, ouvre le « Journal » et envoie-moi le fichier `EVO-CarPlay.log`. Il dit ce qui a coincé. Il contient les titres écoutés, pas ton nom.

<p align="center">
  <img src="images/astuces.png" width="560" alt="La page Astuces de l’app">
</p>

### Ce que fait l'app

L'app modifie un fichier du jeu, `content.kspkg`, et garde les pages d'origine : « Désinstaller », dans ses réglages, remet tout comme avant. Pendant que tu joues, elle lit aussi l'angle de ta tête dans la mémoire du jeu. Elle n'y écrit rien, sauf si tu choisis une vitesse pour le volant fluide : elle y change alors quelques octets, qui ne servent qu'à dessiner le volant et la pédale de frein. Tout s'annule dès que tu remets « Non » ou que tu fermes le jeu. Ce n'est pas un réglage officiel : en ligne, c'est toi qui vois. Avec « Son : Voiture », elle baisse Spotify ou Apple Music, rejoue le son elle-même avec celui du jeu, puis remet tout. À sa première ouverture, elle va chercher les logos des radios sur leurs sites, leurs applis ou Wikimedia : ils appartiennent aux radios et ne sont pas dans ce projet.

<details>
<summary>Les 21 voitures</summary>

Alfa Romeo Giulia GTAm, Alfa Romeo Junior, Alpine A110 S, Audi RS 3, Audi RS 6 Avant, BMW M2, BMW M4 CSL, BMW M8, Chevrolet Camaro ZL1, Hyundai i30 N, Lamborghini Huracán STO, Lamborghini Temerario, Lotus Emira, Mercedes-AMG A 45 S, Mercedes-AMG G 63, Mercedes-AMG GT 63, Porsche 718 Cayman GT4 RS, Porsche 911 GT3 RS, Toyota GR86, Volkswagen Golf GTI, Volkswagen Golf R.
</details>

## English

Your music and the game's map, live on your car's centre screen. Everything is controlled in game, by clicking the screen.

- **Music**: Spotify or Apple Music, with cover, play, pause, next track and volume.
- **Radio**: 29 French stations, live, with their logo, and the current title when the station gives it.
- **Car sound**: the music and the radio come out of the car's doors and follow your head, as heard from the driver's seat. Anyone watching you share the game on Discord hears them too. To turn it off: Settings, Sound, Normal.
- **Open world map**: your position, the other players, the points of interest, your GPS route and a zoom.
- **Your friends**: pick them from the list of players, their arrow turns yellow on the map and the app remembers them.
- **Two styles**: A looks like CarPlay, B like Android Auto. Upright screens have their own layout.
- **Night mode**: the screen dims from 7:30 pm to 7:30 am (game time), or when you turn your lights on. Brightness can be set too.
- **Touch**: nothing to set up, on 21 cars, even with your head turned.
- **Smooth steering wheel with a gamepad**: when you push the stick all the way, the wheel on screen turns smoothly instead of jumping from one side to the other. Your driving stays the same. Pick its speed in the app's settings, from 1 (the quickest) to 5 (the smoothest), or leave it "Off" if you play with a real wheel.
- **The app's window**: it looks like CarPlay too. Control the music, the radio and the screen's style from it, even with the game closed.
- **Language**: English or French, with the flag at the bottom left of the app's window. The car's screen follows.
- **Updates**: the app offers the new versions published here.

**New in 4.4**: the smooth steering wheel with a gamepad, with five speeds to pick from in the app's settings. It is "Off" by default.<br>**In 4.3**: a new window that looks like CarPlay, with a small "i" for the tips, the real logos of the radio stations, and the CarPlay also shows on the Mercedes-AMG A 45 S, G 63 and GT 63.

<p align="center">
  <img src="images/radio-en.png" width="49%" alt="The radio page, a station live">
  <img src="images/stations.png" width="49%" alt="The list of radio stations">
  <img src="images/reglages-en.png" width="49%" alt="The settings page, in English">
  <img src="images/potes-en.png" width="49%" alt="The list of players, to pick your friends from">
</p>

### Install

1. Download [EVO-CarPlay.exe](https://github.com/MrReLaX1/EVO-CarPlay/raw/4.4/EVO-CarPlay.exe).
2. Open the app: it starts in French. Click the flag at the bottom left and pick English.
3. Close the game and click "Install".
4. Keep it open while you play: it sends your music and your clicks to the screen. If you close its window, it keeps running as an icon next to the clock.

<p align="center">
  <img src="images/fenetre-en.png" width="49%" alt="The EVO-CarPlay app's window, its list of languages open">
  <img src="images/volant-en.png" width="49%" alt="The app's settings, with the speeds of the smooth steering wheel">
</p>

You need Windows 10 or 11 and the game on Steam. The app is not signed, so Windows may show a warning the first time you open it.

### Tips

They are in the app too, behind the small "i" at the bottom left.

- **The car's screen stays black**: in the game, go to Settings, Video, Graphics and set "Number of dash displays", at the very bottom, to "Show all". The Mercedes-AMG A 45 S, G 63 and GT 63 need it, and so does every car with the "Very low" and "Low" presets.
- **The CarPlay is gone**: a game update or a Steam file check removes it. Close the game, open the app again and click "Update".
- **Your music is in your clips**: on the car's screen, go to Settings, Sound and pick "Normal".
- **Spotify or Apple Music is almost silent**: open the app again, then start the music.
- **Something else**: in the app's settings, open the "Log" and send me the file `EVO-CarPlay.log`. It says what went wrong. It holds the songs played, not your name.

<p align="center">
  <img src="images/astuces-en.png" width="560" alt="The app's Tips page">
</p>

### What the app does

The app changes one of the game's files, `content.kspkg`, and keeps the original pages: "Uninstall", in its settings, puts everything back. While you play, it also reads the angle of your head in the game's memory. It writes nothing there, unless you pick a speed for the smooth steering wheel: it then changes a few bytes, only used to draw the steering wheel and the brake pedal. It is all undone as soon as you set it back to "Off" or close the game. It is not an official setting, so using it online is up to you. With "Sound: Car", it turns Spotify or Apple Music down, plays the sound itself along with the game's, then puts everything back. The first time it opens, it fetches the stations' logos from their sites, their apps or Wikimedia: they belong to the stations and are not in this project.

<details>
<summary>The 21 cars</summary>

Alfa Romeo Giulia GTAm, Alfa Romeo Junior, Alpine A110 S, Audi RS 3, Audi RS 6 Avant, BMW M2, BMW M4 CSL, BMW M8, Chevrolet Camaro ZL1, Hyundai i30 N, Lamborghini Huracán STO, Lamborghini Temerario, Lotus Emira, Mercedes-AMG A 45 S, Mercedes-AMG G 63, Mercedes-AMG GT 63, Porsche 718 Cayman GT4 RS, Porsche 911 GT3 RS, Toyota GR86, Volkswagen Golf GTI, Volkswagen Golf R.
</details>

## Contributeurs | Contributors

<table>
  <tr>
    <td align="center"><a href="https://github.com/MrReLaX1"><img src="https://github.com/MrReLaX1.png" width="72" alt="MrReLaX"><br><b>MrReLaX</b></a><br>Idées et essais en jeu<br>Ideas and in-game testing</td>
    <td align="center"><a href="https://github.com/claude"><img src="https://github.com/claude.png" width="72" alt="Claude"><br><b>Claude</b></a><br>Code</td>
  </tr>
</table>

---

Projet de fan, sans lien avec Kunos Simulazioni, Apple, Google, Spotify ou les radios.<br>
Fan project, not affiliated with Kunos Simulazioni, Apple, Google, Spotify or the radio stations.
