# EVO-CarPlay

> **Projet vibe codé** avec Claude : les idées et les essais en jeu viennent de moi, le code vient de l'IA. C'est fait pour le plaisir, il peut rester des bugs.
>
> **Vibe-coded** with Claude: the ideas and the in-game testing are mine, the code is the AI's. It's made for fun, so there may still be bugs.

**CarPlay et Android Auto pour Assetto Corsa EVO !**<br>CarPlay and Android Auto for Assetto Corsa EVO!

[Français](#français) | [English](#english)

> Cette page décrit la version 4.0. La dernière est la [4.1](https://github.com/MrReLaX1/EVO-CarPlay/tree/4.1).
>
> This page is about version 4.0. The latest one is [4.1](https://github.com/MrReLaX1/EVO-CarPlay/tree/4.1).

<p align="center">
  <img src="images/apercu.png" width="100%" alt="EVO-CarPlay sur trois écrans de voiture : la carte, l’accueil et un écran vertical">
</p>

## Français

Ta musique et la carte du jeu, en direct sur l'écran central de ta voiture. Tout se commande en jeu, en cliquant sur l'écran.

- **Musique** : Spotify ou Apple Music, avec pochette, lecture, pause, piste suivante et volume.
- **Son de la voiture** : la musique peut sortir des portières et suivre ta tête, comme si tu étais au volant. Ceux qui regardent ton partage du jeu sur Discord l'entendent aussi.
- **Carte du monde ouvert** : ta position, les autres joueurs, les points d'intérêt, ton tracé GPS et un zoom.
- **Tes potes** : choisis-les dans la liste des joueurs, leur flèche passe en jaune sur la carte et l'app s'en souvient.
- **Deux styles** : A façon CarPlay, B façon Android Auto. Les écrans verticaux ont leur propre disposition.
- **Mode nuit** : l'écran s'assombrit de 19 h 30 à 7 h 30 (heure du jeu), ou quand tu allumes tes phares. La luminosité se règle aussi.
- **Toucher** : rien à régler, sur 21 voitures, même la tête tournée.
- **Mises à jour** : l'app propose les nouvelles versions publiées ici.

**Nouveau dans la 4.0** : le son de la voiture et tes potes en jaune. Les deux se choisissent dans les réglages, sur l'écran de la voiture.

<p align="center">
  <img src="images/musique.png" width="49%" alt="La page Musique">
  <img src="images/reglages.png" width="49%" alt="La page Réglages">
  <img src="images/potes.png" width="49%" alt="La liste des joueurs, où choisir ses potes">
  <img src="images/nuit.png" width="49%" alt="La carte en mode nuit">
</p>

### Installation

1. Télécharge [EVO-CarPlay.exe](https://github.com/MrReLaX1/EVO-CarPlay/raw/4.0/EVO-CarPlay.exe).
2. Ferme le jeu, ouvre l'app et clique « Installer ».
3. Laisse-la ouverte pendant que tu joues : elle envoie ta musique et tes clics à l'écran. Si tu fermes sa fenêtre, elle continue en icône près de l'heure.

<p align="center">
  <img src="images/application.png" width="560" alt="La fenêtre de l’app EVO-CarPlay">
</p>

Il faut Windows 10 ou 11 et le jeu sur Steam. L'app n'est pas signée : Windows peut afficher un avertissement à la première ouverture.

L'app modifie un fichier du jeu, `content.kspkg`, et garde les pages d'origine : « Désinstaller » remet tout comme avant. Pendant que tu joues, elle lit aussi l'angle de ta tête dans la mémoire du jeu, sans rien y changer. Avec « Son : Voiture », elle baisse Spotify ou Apple Music, rejoue le son elle-même avec celui du jeu, puis remet tout. Si l'un des deux reste presque muet après un plantage, rouvre l'app et relance la musique. Un clip qui n'enregistre que le son du jeu peut aussi contenir ta musique. Si une mise à jour du jeu enlève l'écran, rouvre l'app, jeu fermé, et clique « Mettre à jour ».

<details>
<summary>Les 21 voitures</summary>

Alfa Romeo Giulia GTAm, Alfa Romeo Junior, Alpine A110 S, Audi RS 3, Audi RS 6 Avant, BMW M2, BMW M4 CSL, BMW M8, Chevrolet Camaro ZL1, Hyundai i30 N, Lamborghini Huracán STO, Lamborghini Temerario, Lotus Emira, Mercedes-AMG A 45 S, Mercedes-AMG G 63, Mercedes-AMG GT 63, Porsche 718 Cayman GT4 RS, Porsche 911 GT3 RS, Toyota GR86, Volkswagen Golf GTI, Volkswagen Golf R.
</details>

## English

Your music and the game's map, live on your car's centre screen. Everything is controlled in game, by clicking the screen.

- **Music**: Spotify or Apple Music, with cover, play, pause, next track and volume.
- **Car sound**: the music can come out of the car's doors and follow your head, as heard from the driver's seat. Anyone watching you share the game on Discord hears it too.
- **Open world map**: your position, the other players, the points of interest, your GPS route and a zoom.
- **Your friends**: pick them from the list of players, their arrow turns yellow on the map and the app remembers them.
- **Two styles**: A looks like CarPlay, B like Android Auto. Upright screens have their own layout.
- **Night mode**: the screen dims from 7:30 pm to 7:30 am (game time), or when you turn your lights on. Brightness can be set too.
- **Touch**: nothing to set up, on 21 cars, even with your head turned.
- **Updates**: the app offers the new versions published here.

**New in 4.0**: the car sound ("Son : Voiture") and your friends in yellow ("Potes"). Both are in the settings, on the car's screen.

### Install

The app is in French, so the button names below are too.

1. Download [EVO-CarPlay.exe](https://github.com/MrReLaX1/EVO-CarPlay/raw/4.0/EVO-CarPlay.exe).
2. Close the game, open the app and click "Installer".
3. Keep it open while you play: it sends your music and your clicks to the screen. If you close its window, it keeps running as an icon next to the clock.

You need Windows 10 or 11 and the game on Steam. The app is not signed, so Windows may show a warning the first time you open it.

The app changes one of the game's files, `content.kspkg`, and keeps the original pages: "Désinstaller" (uninstall) puts everything back. While you play, it also reads the angle of your head in the game's memory, without changing anything there. With "Son : Voiture", it turns Spotify or Apple Music down, plays the sound itself along with the game's, then puts everything back. If either stays almost silent after a crash, open the app again and start the music. A clip that only records the game's sound may also contain your music. If a game update removes the screen, open the app again with the game closed and click "Mettre à jour" (update).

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

Projet de fan, sans lien avec Kunos Simulazioni, Apple, Google ou Spotify.<br>
Fan project, not affiliated with Kunos Simulazioni, Apple, Google or Spotify.
