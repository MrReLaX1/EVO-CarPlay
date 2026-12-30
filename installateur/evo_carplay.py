"""EVO-CarPlay.exe: puts the app on the game's car screens or takes it out (outils\\installation.py), and runs the PC part
(pc\\ecp_pc.py) from the moment it opens; closing the window leaves it at work behind an icon by the clock. When GitHub has
a newer version (outils\\maj.py), its main button gets that one first, which then starts by itself and goes on.
The window looks like the car's screen: a dock (music, radio, settings and, at its foot, an « i » for the tips and the language: the
window's and the car's screens', ANGLAIS and ecp_pc.LANGUE), a page, and a card that says where the app stands, with one light per game page it is hooked to.
What is clicked there for the music, the radio or the car's style goes to the PC part in the words of the car's screen
(ecp_pc.FENETRE). « Journal », in the settings, shows the log to send when something does not work. Off until it is switched on there:
the smooth steering wheel for gamepads (pc\\volant.py), put in the running game's memory as soon as one runs.
fabriquer.py builds the exe. ECP_JEU and ECP_ACE stand in for the game's package and Saved Games\\ACE (tests)."""
import base64
import collections
import contextlib
import ctypes
import io
import json
import os
import platform
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font
import traceback
from pathlib import Path

ICI = Path(__file__).resolve().parent  # in the exe: where it unpacked itself
if not getattr(sys, 'frozen', False):
    sys.path[:0] = [str(ICI.parent / 'pc'), str(ICI.parent / 'outils')]

import pystray  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageStat, ImageTk  # noqa: E402

import ecp_pc  # noqa: E402
import installation as inst  # noqa: E402
import maj  # noqa: E402
import radio  # noqa: E402
import volant  # noqa: E402

NOM = 'EVO-CarPlay'
VERSION = '4.4.1'  # its tag on GitHub: only a higher one is offered
EXE = Path(sys.executable) if getattr(sys, 'frozen', False) else None
N = len(inst.PAGES)
# the window, in units of 1/96 inch: a dock, a page beside it and, under the page, a card
LARGEUR, HAUTEUR = 960, 564
DOCK, PAGE, CARTE = (14, 0, 98, 550), (112, 0, 946, 432), (112, 446, 946, 550)
HAUT_PAGE = 66  # where a page starts, under its title
POCHETTE = 146, 72, 288  # the cover: left, top, side
VOLUME = 820, 0, 96  # its line: left, -, width
FOND = '#0c0e14'  # at the top of the window, and so its title bar's
BLANC, CLAIR, AMBRE, ENCRE, DIRECT = '#ffffff', '#dad8de', '#ffc069', '#12141b', '#c4122f'
VOYANTS = ['#30d158'] * 8 + ['#ff453a'] * 7 + ['#4a8cff'] * 7
VERT = VOYANTS[0]
TUILES = {'musique': ('#ff8a65', '#f2416b', '#b5179e', .55), 'radio': ('#ffd166', '#f8961e', '#f3622c', .45), 'reglages': ('#9aa3ad', '#7b858f', '#5d6670', .5)}
# ecp.js's icons, on a grid of 48: lines, filled shapes, discs (x, y, radius), frames (a box and its radius)
ICONES = {
    'musique': ([[(19, 35), (19, 12), (38, 8), (38, 31)]], [], [(14, 35, 5), (33, 31, 5)]),
    'radio': ([[(13, 17), (34, 8)], [(29, 25), (34, 25)], [(29, 32), (34, 32)]], [], [(18, 28.5, 5)], [(7, 17, 41, 40, 5)]),
    'reglages': ([[(8, y), (40, y)] for y in (14, 24, 34)], [], [(17, 14, 4), (31, 24, 4), (21, 34, 4)]),
    'prev': ([[(12, 11), (12, 37)]], [[(38, 11), (17, 24), (38, 37)]]),
    'next': ([[(36, 11), (36, 37)]], [[(10, 11), (31, 24), (10, 37)]]),
    'lecture': ([], [[(16, 10), (39, 24), (16, 38)]]),
    'pause': ([], [[(14, 11), (18, 11), (18, 37), (14, 37)], [(30, 11), (34, 11), (34, 37), (30, 37)]]),
    'son': ([[(32, 18), (33.6, 21), (34, 24), (33.6, 27), (32, 30)]], [[(9, 19), (16, 19), (25, 11), (25, 37), (16, 29), (9, 29)]]),
    'gauche': ([[(29, 11), (16, 24), (29, 37)]],), 'droite': ([[(19, 11), (32, 24), (19, 37)]],),
    'info': ([[(24, 21), (24, 37)]], [], [(24, 11.5, 3)]),
    'haut': ([[(8, 32), (24, 15), (40, 32)]],), 'coche': ([[(7, 25), (19, 36), (41, 11)]],)}
ASTUCES = {  # what to do when something is not as it should be: the « i » of the dock
    'fr': [
        ('L’écran de la voiture reste noir', 'Dans le jeu : Paramètres, Vidéo, Graphismes. Tout en bas, mets « Nombre d’affichages de dash » sur '
                                             '« Tous afficher ». Il le faut pour les Mercedes-AMG A 45 S, G 63 et GT 63.'),
        ('Le CarPlay a disparu', 'Une mise à jour du jeu ou une vérification Steam l’enlève. Ferme le jeu, rouvre l’app et clique « Mettre à jour ».'),
        ('Ma musique s’entend dans mes clips', 'Sur l’écran de la voiture : Réglages, Son, « Normal ».'),
        ('Spotify ou Apple Music est presque muet', 'Rouvre l’app, puis relance la musique.')],
    'en': [
        ('The car’s screen stays black', 'In the game: Settings, Video, Graphics. At the very bottom, set “Number of dash displays” to “Show all”. '
                                         'Needed for the Mercedes-AMG A 45 S, G 63 and GT 63.'),
        ('The CarPlay is gone', 'A game update or a Steam file check removes it. Close the game, open the app again and click “Update”.'),
        ('My music is in my clips', 'On the car’s screen: Settings, Sound, “Normal”.'),
        ('Spotify or Apple Music is almost silent', 'Open the app again, then start the music.')]}
LANGUES = {'fr': 'Français', 'en': 'English'}
REGLAGE = inst.SAUVEGARDE.parent / 'langue.txt'  # the one chosen; it goes with the rest when the app is taken out of the game
VOLANT = REGLAGE.with_name('volant.txt')  # there when the smooth steering wheel is on: which of its settings (volant_garde)
ANGLAIS = {
    'Recherche du jeu': 'Looking for the game', 'Installation': 'Installing', 'Désinstallation': 'Uninstalling', 'Téléchargement': 'Downloading',
    'Jeu introuvable': 'Game not found', 'Assetto Corsa EVO n’est pas dans tes jeux Steam.': 'Assetto Corsa EVO is not among your Steam games.',
    'Jeu illisible': 'Can’t read the game', 'Pas installé': 'Not installed', '{} voitures': '{} cars', 'Installé': 'Installed',
    'EVO-CarPlay PC arrêté': 'EVO-CarPlay PC has stopped',
    'EVO-CarPlay PC déjà ouvert dans une autre fenêtre': 'EVO-CarPlay PC is already open in another window',
    'À mettre à jour': 'Update needed', '{} écran à reposer': '{} screen to put back', '{} écrans à reposer': '{} screens to put back',
    'Version {} disponible': 'Version {} available', 'Nouvelle version prête': 'New version ready',
    'Installer': 'Install', 'Mettre à jour': 'Update', 'Désinstaller': 'Uninstall',
    'Tout retirer du jeu ?': 'Remove everything from the game?', 'Oui, tout retirer': 'Yes, remove all',
    'Ouvrir': 'Open', 'Quitter': 'Quit', 'EVO-CarPlay PC reste en marche ici.': 'EVO-CarPlay PC keeps running here.',
    'Téléchargement impossible, réessaie plus tard.': 'Download failed, try again later.',
    'Ferme d’abord la fenêtre EVO-CarPlay PC.': 'Close the EVO-CarPlay PC window first.', 'Ferme le jeu d’abord.': 'Close the game first.',
    'Ses fichiers sont inaccessibles : ferme le jeu, puis rouvre cette fenêtre.': 'Its files can’t be opened: close the game, then open this window again.',
    '{} écran pas installé : {}': '{} screen not installed: {}', '{} écrans pas installés : {}': '{} screens not installed: {}',
    '{} écran pas retiré : {}': '{} screen not removed: {}', '{} écrans pas retirés : {}': '{} screens not removed: {}',
    'absente du jeu': 'not in the game', 'HUD du jeu': 'Game HUD', 'Journal': 'Log',
    'Rien en lecture': 'Nothing playing', 'Radio': 'Radio', 'Réglages': 'Settings', 'Style': 'Style', 'Retirer du jeu': 'Remove from the game',
    'EN DIRECT': 'LIVE', 'En direct': 'Live', 'En pause': 'Paused', 'Connexion': 'Connecting', 'Injoignable': 'Unavailable',
    'Station injoignable': 'Station unavailable', 'Astuces': 'Tips',
    'Volant fluide à la manette': 'Smooth steering wheel with a gamepad',
    '1 = le plus vif, 5 = le plus doux.': '1 = the quickest, 5 = the smoothest.', 'Non': 'Off',
    'Pas possible avec cette version du jeu.': 'Not possible with this version of the game.', 'Windows refuse l’accès au jeu.': 'Windows denies access to the game.'}
JOURNAL = Path(tempfile.gettempdir(), NOM + '.log')


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def melange(a, b, t):
    return '#%02x%02x%02x' % tuple(round(x + (y - x) * t) for x, y in zip(rgb(a), rgb(b)))


def arrondi(w, h, r):
    """The antialiased mask of a rounded rectangle."""
    m = Image.new('L', (w * 4, h * 4))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), r * 4, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def uni(couleur, masque, alpha=1.0):
    """One colour through that shape."""
    im = Image.new('RGBA', masque.size, couleur)
    im.putalpha(masque.point(lambda v: round(v * alpha)) if alpha < 1 else masque)
    return im


def chanson(ecp):
    """What the PC part last wrote for the car's screen (this one or the .bat's); {} when nothing plays or none runs."""
    for f in sorted(ecp.glob('m-*.json'), reverse=True)[:3]:
        try:
            if time.time() * 1000 - int(f.stem[2:]) * ecp_pc.TRANCHE < 3000:
                return json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):  # just deleted
            pass
    return {}


def pochette(ecp, art):
    try:
        return Image.open(io.BytesIO(base64.b64decode((ecp / f'art-{art}.txt').read_text().split(',', 1)[1]))).convert('RGB')
    except (OSError, ValueError, IndexError):
        return None


def langue_gardee():
    try:
        langue = REGLAGE.read_text(encoding='utf-8').strip()
    except (OSError, ValueError):
        langue = ''
    return langue if langue in LANGUES else 'fr'


def volant_garde():
    """0: off, else one of volant.RESTES, from 1; the 4.4 left an empty file, for what is now the third."""
    try:
        n = VOLANT.read_text(encoding='utf-8').strip()
    except (OSError, ValueError):
        return 0
    return int(n) if n in map(str, range(1, len(volant.RESTES) + 1)) else 3


class Journal:
    """The log: kept from one start to the next, its older half dropped past 400 KB. It is made to be sent: the user's folder, which bears
    their name, becomes ~."""

    def __init__(self):
        with contextlib.suppress(OSError):
            t = JOURNAL.read_bytes()
            if len(t) > 400_000:
                JOURNAL.write_bytes(t[t.find(b'\n', len(t) // 2) + 1:])
        self.f, moi = open(JOURNAL, 'a', encoding='utf-8', errors='replace', buffering=1), str(Path.home())
        self.moi = moi.replace('\\', '\\\\'), moi  # as Python quotes it, then as it is

    def write(self, t):
        for moi in self.moi:
            t = t.replace(moi, '~')
        return self.f.write(t)

    def flush(self):
        self.f.flush()


def montrer_journal():
    """In its folder, ready to be dropped in a message."""
    subprocess.Popen(['explorer', '/select,', str(JOURNAL)])


class Dessins:
    """Everything drawn: the window's picture, and what lies on it. k = pixels per unit."""

    def __init__(self, k):
        self.k = k
        self.marque = Image.open(ICI / 'marque.png').convert('RGBA')

    def px(self, v):
        return round(v * self.k)

    def aplat(self, w, h, r, couleur, alpha=1.0, bord=0.0, survol=False):
        """A rounded plate one may see through; bord: how much of a white edge; survol: the mouse is on it."""
        w, h, r = self.px(w), self.px(h), self.px(r)
        im = uni(couleur, arrondi(w, h, r), alpha)
        if survol:  # a white one darkens, the others light up
            im.alpha_composite(uni('#000000' if couleur == BLANC else '#ffffff', arrondi(w, h, r), .09))
        if bord:
            tour = arrondi(w, h, r)
            tour.paste(0, (1, 1), arrondi(w - 2, h - 2, r - 1))
            im.alpha_composite(uni('#ffffff', tour, bord))
        return im

    # ---------------- the window's picture

    def nuit(self, droite='#2a427c', gauche='#6d2140'):
        """Behind everything when nothing plays: the car screen's night, blue on one side, the mark's red on the other. A station's colour
        takes their place while it is on."""
        w, h = self.px(LARGEUR), self.px(HAUTEUR)
        im = Image.new('RGB', (w, h), FOND)
        lueur = Image.radial_gradient('L').point(lambda v: max(0, 255 - v * 143 // 100))  # white at its corners only
        for couleur, x, y, rx, ry in ((droite, 787, 168, 620, 460), (gauche, 250, 588, 560, 420)):
            im.paste(couleur, (self.px(x - rx), self.px(y - ry)), lueur.resize((self.px(2 * rx), self.px(2 * ry)), Image.BICUBIC))
        return im

    def flou(self, photo):
        """Behind everything when a song plays: the upper part of its cover, blurred, and always about as dark: white reads on it."""
        w, h = photo.size
        im = photo.crop((round(w * .107), round(h * .037), round(w * .747), round(h * .413))).resize((120, 71), Image.LANCZOS)
        im = ImageEnhance.Color(im.filter(ImageFilter.GaussianBlur(9))).enhance(1.35)
        moyen, vif = ImageStat.Stat(im.convert('L')).mean[0], max(haut for _, haut in im.getextrema())
        im = ImageEnhance.Brightness(im).enhance(min(1.5, 62 / max(1, moyen), 165 / max(1, vif)))
        return im.resize((self.px(LARGEUR), self.px(HAUTEUR)), Image.BICUBIC)

    def decor(self, photo, page, rangs=(), teinte=''):
        """The window's picture: that background (a station's: its colour, teinte), panes of dark glass (one for the settings, rangs being how
        high each of its rows is), and the cover on its page."""
        im = self.nuit(*(melange(teinte, FOND, t) for t in (.25, .45))) if teinte else self.flou(photo) if photo else self.nuit()
        rampe = Image.linear_gradient('L').resize((im.width, self.px(114)))
        im.paste(FOND, (0, 0), ImageChops.invert(rampe))  # the title bar's colour at the top
        im = ImageChops.add(im, Image.effect_noise(im.size, 1.2).convert('RGB'), 1, -128)  # hides the bands of so soft a gradient
        for x0, y0, x1, y1 in [DOCK, CARTE] + [(PAGE[0], HAUT_PAGE, PAGE[2], HAUT_PAGE + sum(rangs))] * bool(rangs):
            im.paste(*self.verre(im, x0, y0, x1, y1))
        for i in range(1, len(rangs)):
            y = self.px(HAUT_PAGE + sum(rangs[:i]))
            boite = self.px(PAGE[0] + 26), y, self.px(PAGE[2] - 26), y + 1
            im.paste(Image.blend(im.crop(boite), Image.new('RGB', (boite[2] - boite[0], 1), '#ffffff'), .14), boite)
        if page == 'musique' and photo:
            x, y, c = POCHETTE
            ombre = Image.new('L', im.size)
            ombre.paste(arrondi(self.px(c), self.px(c), self.px(20)), (self.px(x), self.px(y + 22)))
            im.paste('#000000', mask=ombre.filter(ImageFilter.GaussianBlur(self.px(24))).point(lambda v: v * 45 // 100))
            im.paste(photo.resize((self.px(c),) * 2, Image.LANCZOS), (self.px(x), self.px(y)), arrondi(self.px(c), self.px(c), self.px(20)))
        return im

    def verre(self, im, x0, y0, x1, y1):
        """(that part of im seen through dark glass, its place, its shape)"""
        boite = self.px(x0), self.px(y0), self.px(x1), self.px(y1)
        w, h, r = boite[2] - boite[0], boite[3] - boite[1], self.px(28)
        sombre = Image.blend(im.crop(boite), Image.new('RGB', (w, h), '#0a0c12'), .5)
        bord = Image.blend(sombre, Image.new('RGB', (w, h), '#ffffff'), .1)
        bord.paste(sombre.crop((1, 1, w - 1, h - 1)), (1, 1), arrondi(w - 2, h - 2, r - 1))
        return bord, boite[:2], arrondi(w, h, r)

    def sans_pochette(self):
        """The note on its gradient, as the car's screen shows it."""
        im = self.diagonale(512, '#ff9a68', '#f2416b', '#5b3cc4', .5)
        im.paste(self.icone('musique', 230 / self.k), (141, 141), self.icone('musique', 230 / self.k))
        return im

    def enseigne(self, couleur):
        """A station's colour, as a cover: the window writes its name on it when its logo is not there."""
        return self.diagonale(512, melange(couleur, '#ffffff', .22), couleur, melange(couleur, '#000000', .35), .5)

    # ---------------- on it

    def logo(self):
        return self.marque.resize((self.px(138),) * 2, Image.LANCZOS)

    @staticmethod
    def diagonale(n, a, b, c, milieu):
        """A square going from a to c through b, at 155 degrees as the car's screen draws them."""
        petit, k = Image.new('RGB', (32, 32)), .4226 + .9063
        for y in range(32):
            for x in range(32):
                t = ((x - 15.5) * .4226 + (y - 15.5) * .9063) / 31 / k + .5
                petit.putpixel((x, y), rgb(melange(a, b, t / milieu) if t < milieu else melange(b, c, (t - milieu) / (1 - milieu))))
        return petit.resize((n, n), Image.BICUBIC)

    def icone(self, nom, taille, couleur='#ffffff', epais=3.6):
        lignes, pleins, disques, cadres = (*ICONES[nom], [], [], [])[:4]
        n = self.px(taille)
        m = Image.new('L', (n * 4, n * 4))
        d, k = ImageDraw.Draw(m), n * 4 / 48
        e = epais * k / 2
        for points in lignes + [p + p[:2] for p in pleins]:
            p = [(x * k, y * k) for x, y in points]
            d.line(p, fill=255, width=round(2 * e), joint='curve')
            for x, y in p:
                d.ellipse((x - e, y - e, x + e, y + e), fill=255)
        for points in pleins:
            d.polygon([(x * k, y * k) for x, y in points], fill=255)
        for x, y, r in disques:
            d.ellipse([v * k for v in (x - r, y - r, x + r, y + r)], fill=255)
        for x0, y0, x1, y1, r in cadres:
            d.rounded_rectangle((x0 * k - e, y0 * k - e, x1 * k + e, y1 * k + e), r * k + e, outline=255, width=round(2 * e))
        return uni(couleur, m.resize((n, n), Image.LANCZOS))

    def poser_icone(self, im, *a):
        i = self.icone(*a)
        im.alpha_composite(i, ((im.width - i.width) // 2, (im.height - i.height) // 2))
        return im

    def tuile(self, nom, actif, eteint, survol=False):
        """An app of the dock: the one on show has a ring; eteint: not to be opened now."""
        t, m, r = self.px(56), self.px(6), self.px(16)
        im = Image.new('RGBA', (t + 2 * m, t + 2 * m))
        if actif:
            e = self.px(3)
            im.paste('#ffffff', mask=arrondi(t + 2 * m, t + 2 * m, r + m))
            im.paste('#14161e', (m - e, m - e), arrondi(t + 2 * e, t + 2 * e, r + e))
        fond = self.diagonale(t, *TUILES[nom])
        im.paste(ImageEnhance.Brightness(fond).enhance(1.1) if survol else fond, (m, m), arrondi(t, t, r))
        self.poser_icone(im, nom, 32)
        if eteint:
            im.putalpha(im.getchannel('A').point(lambda v: v * 35 // 100))
        return im

    def rond(self, nom, taille, icone, couleur='', alpha=1.0, encre='#ffffff', survol=False):
        """A round button; without a colour, only the mouse shows it is round."""
        if couleur:
            im = self.aplat(taille, taille, taille / 2, couleur, alpha, survol=survol)
        else:
            im = self.aplat(taille, taille, taille / 2, '#ffffff', .13 if survol else 0)
        return self.poser_icone(im, nom, icone, encre)

    def barre(self, w, part, poignee=False):
        """A line filled up to part; poignee: with what it is moved by."""
        im = Image.new('RGBA', (self.px(w) + 2 * self.px(8), self.px(18)))
        m, h, y = self.px(8), self.px(6), (im.height - self.px(6)) // 2
        ligne = arrondi(self.px(w), h, h / 2)
        im.alpha_composite(uni('#ffffff', ligne, .28), (m, y))
        plein = round(self.px(w) * part)
        if plein:
            blanc = uni('#ffffff', ligne)
            im.paste(blanc.crop((0, 0, plein, h)), (m, y), ligne.crop((0, 0, plein, h)))
        if poignee:
            r = self.px(14)
            im.alpha_composite(uni('#ffffff', arrondi(r, r, r / 2)), (max(0, min(im.width - r, m + plein - r // 2)), (im.height - r) // 2))
        return im

    def voyant(self, couleur, force):
        """A light: 0 off, 1 lit at rest, 2 full."""
        w, h, m, r = self.px(12), self.px(26), self.px(14), self.px(6)
        verre = Image.new('L', (w + 2 * m, h + 2 * m))
        verre.paste(arrondi(w, h, r), (m, m))
        if not force:
            return uni('#ffffff', verre, .16)
        halo = (.55, 1.1)[force - 1]
        im = uni(couleur, verre.filter(ImageFilter.GaussianBlur(self.px(5))).point(lambda v: min(255, int(v * halo))))
        im.alpha_composite(uni(melange(couleur, '#ffffff', (0, .4)[force - 1]), verre))
        return im

    def temoin(self):
        return self.aplat(9, 9, 4.5, VERT)

    def anneau(self, w, h, r):
        """Around what the keyboard is on."""
        m, e = 5, max(2, self.px(2.5))
        dehors = arrondi(self.px(w + 2 * m), self.px(h + 2 * m), self.px(r + m))
        dehors.paste(0, (e, e), arrondi(dehors.width - 2 * e, dehors.height - 2 * e, self.px(r + m) - e))
        return uni('#ffffff', dehors)

    def station(self, couleur, active, logo, survol=False):
        """logo: where its picture is; without one, a square of its colour for its first letter."""
        im = self.aplat(199.5, 110, 22, BLANC) if active else self.aplat(199.5, 110, 22, '#0a0c12', .5, .1, survol)
        c = self.px(62)
        carre = Image.open(logo).resize((c, c), Image.LANCZOS) if logo else Image.new('RGB', (c, c), couleur)
        im.paste(carre, (self.px(14), self.px(24)), arrondi(c, c, self.px(17)))
        return im

    def style(self, lequel, choisi, survol=False):
        """A tiny screen of each style, to pick one from."""
        im = self.aplat(152, 84, 20, '#ffffff', .1, survol=survol)
        if choisi:
            tour = arrondi(im.width, im.height, self.px(20))
            tour.paste(0, (self.px(2),) * 2, arrondi(im.width - 2 * self.px(2), im.height - 2 * self.px(2), self.px(18)))
            im.alpha_composite(uni('#ffffff', tour))
        blocs = [(6, 6, 13, 48, 5, '#3a4150')] if lequel == 'a' else [(6, 6, 51, 34, 6, '#8ab4f8'), (62, 6, 28, 34, 6, '#3a4150'), (6, 45, 84, 9, 4, '#3a4150')]
        im.alpha_composite(self.aplat(96, 60, 11, '#10131b'), (self.px(12), self.px(12)))
        for x, y, w, h, r, c in blocs:
            im.alpha_composite(self.aplat(w, h, r, c), (self.px(12 + x), self.px(12 + y)))
        if lequel == 'a':
            w, h = self.px(66), self.px(48)
            im.paste(self.diagonale(w, '#ff8a65', '#da5081', '#b5179e', .5).resize((w, h)), (self.px(36), self.px(18)), arrondi(w, h, self.px(6)))
        return im

    def bascule(self, oui, survol=False):
        """A switch."""
        im = self.aplat(60, 34, 17, VERT if oui else BLANC, 1.0 if oui else .22, survol=survol)
        im.alpha_composite(self.aplat(28, 28, 14, BLANC), (self.px(29 if oui else 3), self.px(3)))
        return im

    def drapeau(self, langue):
        w, h = 540, 360
        im = Image.new('RGB', (w, h), '#ffffff' if langue == 'fr' else '#012169')
        d = ImageDraw.Draw(im)
        if langue == 'fr':
            d.rectangle((0, 0, w / 3, h), fill='#0055a4')
            d.rectangle((w * 2 / 3, 0, w, h), fill='#ef4135')
        else:
            u, bords = h / 30, ((-w, -h, 2 * w, 2 * h), (2 * w, -h, -w, 2 * h))
            for b in bords:
                d.line(b, fill='#ffffff', width=round(6 * u))
            rouge, moities = Image.new('L', im.size), Image.new('L', im.size)  # the red diagonals, on one side of the white ones only
            for b in bords:
                ImageDraw.Draw(rouge).line(b, fill=255, width=round(4 * u))
            for x, y, a, b in ((w, h / 2, w, h), (w / 2, h, 0, h), (0, h / 2, 0, 0), (w / 2, 0, w, 0)):
                ImageDraw.Draw(moities).polygon([(w / 2, h / 2), (x, y), (a, b)], fill=255)
            im.paste('#c8102e', mask=ImageChops.multiply(rouge, moities))
            for couleur, e in (('#ffffff', 5 * u), ('#c8102e', 3 * u)):
                d.rectangle((w / 2 - e, 0, w / 2 + e, h), fill=couleur)
                d.rectangle((0, h / 2 - e, w, h / 2 + e), fill=couleur)
        w, h = self.px(27), self.px(18)
        im = im.resize((w, h), Image.LANCZOS).convert('RGBA')
        im.putalpha(arrondi(w, h, self.px(4)))
        return im

    def choix(self, langue, survol=False):
        """The flag and its arrow, at the foot of the dock."""
        im = self.aplat(64, 44, 14, '#ffffff', .13, survol=survol)
        im.alpha_composite(self.drapeau(langue), (self.px(10), self.px(13)))
        im.alpha_composite(self.icone('haut', 11, epais=8), (self.px(43), self.px(17)))
        return im

    def liste(self):
        return self.aplat(196, 14 + 46 * len(LANGUES), 20, '#232733', bord=.16)

    def ligne(self, langue, choisie, survol=False):
        """A language of the open list, ticked when in use; its name is the window's."""
        im = self.aplat(182, 46, 14, '#ffffff', .13 if choisie else 0, survol=survol)
        im.alpha_composite(self.drapeau(langue), (self.px(13), self.px(14)))
        if choisie:
            im.alpha_composite(self.icone('coche', 18, epais=6), (self.px(150), self.px(14)))
        return im


Zone = collections.namedtuple('Zone', 'boite action item repos vif rayon')  # a place to click: its box, what it does, its item and its two pictures


class Fenetre:
    def __init__(self, sonnette, suite=False):
        """suite: just updated, it goes on with the game's files."""
        self.root = r = tk.Tk()
        r.withdraw()
        r.title(NOM)
        r.iconbitmap(default=str(ICI / 'icone.ico'))
        r.resizable(False, False)
        r.protocol('WM_DELETE_WINDOW', self.fermer)
        r.protocol('WM_SAVE_YOURSELF', self.quitter)  # Windows is shutting down: the player's sound is put back first
        # never larger than the screen, whatever Windows' scale
        self.d = d = Dessins(min(r.winfo_fpixels('1i') / 96, (r.winfo_screenwidth() - 40) / LARGEUR, (r.winfo_screenheight() - 110) / HAUTEUR))
        p = d.px
        r.geometry(f'{p(LARGEUR)}x{p(HAUTEUR)}+{(r.winfo_screenwidth() - p(LARGEUR)) // 2}+{(r.winfo_screenheight() - p(HAUTEUR)) // 3}')
        self.file, self.sonnette = queue.Queue(), sonnette
        self.jeu, self.occupe, self.erreur, self.poses, self.fichiers = None, None, '', 0, ''
        self.pc, self.arret, self.apres, self.ailleurs, self.prevenu = None, threading.Event(), 0, False, False
        self.retrait, self.demande, self.joue, self.regard = None, 0, False, 0
        self.nouvelle, self.relance, self.bilan = None, False, ''
        # the smooth steering wheel: its setting (0: off), why it can't be, and the game it is in, by its process number
        self.volant, self.souci, self.adouci, self.verrou = volant_garde(), '', 0, threading.Lock()
        # on show: the page, that of the stations, the list of languages; s: what the PC part says; vif: until when it is asked often
        self.page, self.feuille, self.depliee, self.visible, self.s, self.style, self.vif = 'musique', 0, False, False, {}, 'a', 0
        self.titre, self.detail, self.couleur, self.temoin, self.action, self.retirable = '', '', CLAIR, False, '', False
        self.cle, self.decor, self.photo_lue, self.voulu = None, None, ('', None), (0, 0)  # voulu: the volume just asked for, and until when it is shown
        self.zones, self.photos, self.souris, self.survol, self.appui, self.cadre = {}, {}, None, None, None, None

        connues = set(tkinter.font.families())
        famille = lambda *noms: next((n for n in noms if n in connues), 'Segoe UI')
        grand, texte = famille('Segoe UI Variable Display'), famille('Segoe UI Variable Text')
        demi = famille('Segoe UI Variable Text Semibold', 'Segoe UI Semibold')
        self.polices = {nom: tkinter.font.Font(family=f, size=-p(taille), weight=gras) for nom, f, taille, gras in (
            ('titre 1', grand, 42, 'bold'), ('titre 2', grand, 34, 'bold'), ('titre 3', grand, 27, 'bold'), ('page', grand, 30, 'bold'), ('etat', grand, 23, 'bold'),
            ('artiste', texte, 20, 'normal'), ('ligne', texte, 18, 'normal'), ('petit', texte, 14, 'normal'), ('temps', texte, 13, 'normal'),
            ('heure', demi, 18, 'normal'), ('bouton', demi, 16, 'normal'), ('source', demi, 14, 'normal'), ('direct', demi, 13, 'normal'), ('lettre', texte, 20, 'bold'))}
        self.c = c = tk.Canvas(r, width=p(LARGEUR), height=p(HAUTEUR), highlightthickness=0, bd=0, bg=FOND)
        c.pack()
        self.image = Image.new('RGB', (p(LARGEUR), p(HAUTEUR)), FOND)
        self.fond = ImageTk.PhotoImage(self.image)
        c.create_image(0, 0, image=self.fond, anchor='nw')
        self.lampes = {(v, f): ImageTk.PhotoImage(d.voyant(v, f)) for v in set(VOYANTS) for f in (0, 1, 2)}
        self.voyants = [c.create_image(0, 0, image=self.lampes[v, 0]) for v in VOYANTS]
        for ev, f in (('<Motion>', self.viser), ('<Leave>', self.viser), ('<Button-1>', self.appuyer), ('<B1-Motion>', self.glisser), ('<ButtonRelease-1>', self.lacher)):
            c.bind(ev, f)
        for ev, f in (('<Tab>', lambda e: self.suivante(1)), ('<Shift-Tab>', lambda e: self.suivante(-1)), ('<space>', lambda e: self.agir(self.cadre)),
                      ('<Return>', lambda e: self.agir(self.cadre)), ('<Escape>', lambda e: self.deplier(False)), ('<Left>', lambda e: self.pousser(-5)),
                      ('<Right>', lambda e: self.pousser(5)), ('<FocusOut>', lambda e: self.deplier(False)), ('<Map>', lambda e: setattr(self, 'visible', True)),
                      ('<Unmap>', lambda e: setattr(self, 'visible', False))):
            r.bind(ev, f)
        self.langue = ecp_pc.LANGUE = langue_gardee()

        r.update_idletasks()
        barre = int(r.wm_frame(), 16)
        teinte = lambda s: ctypes.c_int(int(s[5:7] + s[3:5] + s[1:3], 16))
        for attribut, v in ((20, ctypes.c_int(1)), (35, teinte(FOND)), (36, teinte(CLAIR))):  # Windows 11: the title bar goes on into the window
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(barre), attribut, ctypes.byref(v), 4)

        ecp_pc.dire, ecp_pc.jeu_ouvert, ecp_pc.regardee = self.entendre, lambda: self.joue, lambda: self.visible
        self.icone = pystray.Icon(NOM, Image.open(ICI / 'icone.ico'), NOM, pystray.Menu(
            pystray.MenuItem(lambda _: self.tr('Ouvrir'), lambda: self.file.put((self.ouvrir,)), default=True),
            pystray.MenuItem(lambda _: self.tr('Journal'), montrer_journal),
            pystray.MenuItem(lambda _: self.tr('Quitter'), lambda: self.file.put((self.quitter,)))))
        self.icone.run_detached()
        threading.Thread(target=self.ecouter, daemon=True).start()
        r.attributes('-alpha', 0)  # Windows shows a new window blank before its first picture
        self.ouvrir()
        self.tic()
        r.update()
        r.attributes('-alpha', 1)
        self.balayer(list(range(0, N + 1)) + list(range(N, -1, -1)))
        if suite:
            self.travailler('installer')
        if EXE:
            threading.Thread(target=self.chercher, daemon=True).start()
        self.boucle()

    # the language

    def tr(self, texte):
        return ANGLAIS.get(texte, texte) if self.langue == 'en' else texte

    def parler(self, langue):
        self.langue, self.depliee = langue, False
        ecp_pc.LANGUE = langue
        self.garder_langue()
        self.icone.update_menu()
        self.ecrire()

    def garder_langue(self):
        with contextlib.suppress(OSError):
            REGLAGE.parent.mkdir(parents=True, exist_ok=True)
            REGLAGE.write_text(self.langue, encoding='utf-8')

    def deplier(self, oui):
        if oui != self.depliee:
            self.depliee = oui
            self.tic()

    # the mouse and the keyboard

    def dessous(self):
        """The zone the mouse is on, the last drawn first; with the list open, there is only the list."""
        x, y = self.souris or (-1, -1)
        for nom, z in reversed(self.zones.items()):
            if z.boite[0] <= x <= z.boite[2] and z.boite[1] <= y <= z.boite[3]:
                return nom if not self.depliee or nom in (*LANGUES, 'langue') else None
        return None

    def viser(self, e=None):
        """What is under the mouse lights up; without an event, the window was just drawn again."""
        if e:
            self.souris = None if e.type == tk.EventType.Leave else (e.x / self.d.k, e.y / self.d.k)
        nom = self.dessous()
        if e and nom == self.survol:
            return
        for n, vif in ((self.survol, False), (nom, True)):
            z = self.zones.get(n)
            if z and z.item:
                self.c.itemconfig(z.item, image=self.photo(*(z.vif if vif else z.repos)))
        self.survol = nom
        self.c.config(cursor='hand2' if nom else '')
        if 'volume' in self.zones:
            self.peindre_volume()

    def appuyer(self, e):
        self.viser(e)
        self.appui, self.cadre = self.survol, None
        if self.appui == 'volume':
            self.regler(self.souris[0])
        elif not self.appui:
            self.deplier(False)

    def glisser(self, e):
        if self.appui == 'volume':
            self.regler(e.x / self.d.k)

    def lacher(self, e):
        self.viser(e)
        if self.appui and self.survol == self.appui:
            self.agir(self.appui)
        self.appui = None

    def agir(self, nom):
        z = self.zones.get(nom)
        if z and z.action:
            z.action()
            self.tic()

    def suivante(self, sens):
        noms = [n for n in self.zones if not self.depliee or n in (*LANGUES, 'langue')]
        if noms:
            self.cadre = noms[(noms.index(self.cadre) + sens) % len(noms) if self.cadre in noms else 0 if sens > 0 else -1]
            self.tic()
        return 'break'

    # what the PC part is asked, in the words of the car's screen

    def ordonner(self, ligne):
        ecp_pc.FENETRE.put(ligne)
        self.vif = time.monotonic() + 2

    def niveau(self):
        """The volume of what plays, from 0 to 100, the one just asked for first; None when it can't be reached."""
        v = (self.s.get('radio') or self.s).get('vol')
        return v if v is None or time.monotonic() > self.voulu[1] else self.voulu[0]

    def regler(self, x):
        self.demander(round(min(max((x - VOLUME[0]) / VOLUME[2], 0), 1) * 20) * 5)

    def pousser(self, pas):
        if self.cadre == 'volume' and self.niveau() is not None:
            self.demander(min(100, max(0, self.niveau() + pas)))

    def demander(self, v):
        if v != self.niveau():
            self.ordonner(f'{"radio" if self.s.get("radio") else "media"} vol={v}')
            self.voulu = v, time.monotonic() + 1.5
            self.peindre_volume()

    # the window's picture

    @staticmethod
    def logo(ident):
        """Where that station's logo is, '' while it is not there."""
        f = radio.Logos(inst.ECP / 'logos').chemin(ident)
        return str(f) if f.exists() else ''

    def photo(self, nom, *a):
        if (nom, *a) not in self.photos:
            self.photos[nom, *a] = ImageTk.PhotoImage(getattr(self.d, nom)(*a))
        return self.photos[nom, *a]

    def zone(self, nom, x, y, w, h, action, *dessin, rayon=14):
        """A place to click, w by h around its picture, which is another one under the mouse."""
        item = dessin and self.c.create_image(self.d.px(x + w / 2), self.d.px(y + h / 2), image=self.photo(*dessin), tags='vif')
        self.zones[nom] = Zone((x, y, x + w, y + h), action, item, dessin, (*dessin, True), rayon)

    def dire(self, x, y, texte, police, couleur=BLANC, ancre='w', **k):
        return self.c.create_text(self.d.px(x), self.d.px(y), text=texte, font=self.polices[police], fill=couleur, anchor=ancre, tags='vif', **k)

    def large(self, texte, police):
        return self.polices[police].measure(texte) / self.d.k

    def couper(self, texte, police, large, n=1):
        """texte on n lines at most, an ellipsis at the end of the last one if it doesn't fit."""
        lignes, reste = [], ' '.join(texte.split())
        while reste and len(lignes) < n:
            i = len(reste)
            while self.large(reste[:i], police) > large:
                i -= 1
            if i < len(reste) and len(lignes) == n - 1:
                while i and self.large(reste[:i].rstrip() + '…', police) > large:
                    i -= 1
                lignes.append(reste[:i].rstrip() + '…')
                break
            mot = reste.rfind(' ', 0, i + 1) if i < len(reste) else -1  # between two words, if there are two
            i = mot if mot > 0 else i
            lignes.append(reste[:i])
            reste = reste[i:].lstrip()
        return lignes

    def tic(self):
        """The window as things are now, drawn again only when something in it changed."""
        self.s = chanson(inst.ECP)
        if self.s.get('art') and self.s['art'] != self.photo_lue[0] and (photo := pochette(inst.ECP, self.s['art'])):
            self.photo_lue = self.s['art'], photo
        if self.page == 'reglages':
            try:
                self.style = 'b' if json.loads((inst.ECP / 'choix.json').read_text(encoding='utf-8')).get('style') == 'b' else 'a'
            except (OSError, ValueError, AttributeError):
                self.style = 'a'
        s, r = self.s, self.s.get('radio') or {}
        cle = (self.page, self.feuille, self.depliee, self.langue, self.titre, self.detail, self.couleur, self.temoin, self.action, self.retirable, bool(self.retrait),
               inst.ECP.is_dir(), self.cadre, self.style, self.volant, self.souci, self.photo_lue[0], self.niveau() is None, bool(s.get('dur')),
               *(s.get(x) for x in ('title', 'artist', 'art', 'playing', 'lecteur')),
               *(r.get(x) for x in ('id', 'title', 'playing', 'live', 'down')), r and self.logo(r['id']),
               sum(self.logo(i) != '' for i in radio.STATIONS) if self.page == 'radio' else 0)
        if cle != self.cle:
            self.cle = cle
            self.peindre()
        self.minuter()

    def peindre(self):
        absent = not inst.ECP.is_dir()  # no PC part then: nothing to play, no style to pick
        if absent and self.page == 'radio':
            self.page = 'musique'
        s, r, teinte = self.s, self.s.get('radio'), ''
        if r:
            logo, teinte = self.logo(r['id']), radio.STATIONS[r['id']][1]
            quoi, photo = (r['id'], logo), lambda: Image.open(logo).convert('RGB') if logo else self.d.enseigne(teinte)
        elif s.get('title'):
            quoi = s['art'] if s['art'] == self.photo_lue[0] else ''
            photo = lambda: self.photo_lue[1] if quoi else self.d.sans_pochette()
        else:
            quoi, photo = None, lambda: None
        rangs = []
        if self.page == 'reglages':
            rangs = [('Style', 126)] * (not absent) + [('Volant fluide à la manette', 80), ('Journal', 80)] + [('Retirer du jeu', 80)] * self.retirable
        elif self.page == 'astuces':
            for titre, texte in ASTUCES[self.langue]:
                lignes = self.couper(texte, 'petit', PAGE[2] - PAGE[0] - 52, 3)
                rangs.append(((titre, lignes), 54 + 20 * len(lignes)))
        decor = self.page, quoi, tuple(h for _, h in rangs)
        if decor != self.decor:
            fondu = self.decor and self.decor[0] == self.page and self.decor[1] != quoi
            self.decor = decor
            self.fondre(self.d.decor(photo(), self.page, decor[2], teinte), .35 if fondu else 0)
        self.c.delete('vif')
        self.zones = {}
        self.dock(absent)
        {'musique': self.page_musique, 'radio': self.page_radio, 'reglages': lambda: self.page_reglages(rangs),
         'astuces': lambda: self.page_astuces(rangs)}[self.page]()
        self.carte()
        if self.depliee:
            self.langues()
        z = self.zones.get(self.cadre)
        if z:
            x0, y0, x1, y1 = z.boite
            self.c.create_image(self.d.px((x0 + x1) / 2), self.d.px((y0 + y1) / 2), image=self.photo('anneau', x1 - x0, y1 - y0, z.rayon), tags='vif')
        self.viser()

    def dock(self, absent):
        self.heure = self.dire(56, 29, '', 'heure', ancre='center')
        for i, nom in enumerate(TUILES):
            eteint = absent and nom == 'radio'
            dessin = 'tuile', nom, nom == self.page, eteint
            if eteint:
                self.c.create_image(self.d.px(56), self.d.px(90 + 72 * i), image=self.photo(*dessin), tags='vif')
            else:
                self.zone(nom, 28, 62 + 72 * i, 56, 56, lambda nom=nom: setattr(self, 'page', nom), *dessin, rayon=16)
        ici = self.page == 'astuces'
        self.zone('astuces', 36, 441, 40, 40, lambda: setattr(self, 'page', 'astuces'), 'rond', 'info', 40, 28, BLANC, 1.0 if ici else .13, ENCRE if ici else BLANC, rayon=20)
        self.zone('langue', 24, 491, 64, 44, lambda: self.deplier(not self.depliee), 'choix', self.langue)

    def page_musique(self):
        s, r, x = self.s, self.s.get('radio'), POCHETTE[0] + POCHETTE[2] + 40
        self.temps, large = None, PAGE[2] - 30 - x
        if not r and not s.get('title'):
            self.c.create_image(self.d.px((PAGE[0] + PAGE[2]) / 2), self.d.px(174), image=self.photo('logo'), tags='vif')
            self.dire((PAGE[0] + PAGE[2]) / 2, 292, self.tr('Rien en lecture') if inst.ECP.is_dir() else NOM, 'titre 2', ancre='center')
            return
        if r:
            nom = radio.STATIONS[r['id']][0]
            source, titre = 'Radio', self.tr('Station injoignable') if r['down'] else r['title'] or nom
            artiste = nom if r['down'] or r['title'] else ''
            if not self.logo(r['id']):
                self.dire(POCHETTE[0] + POCHETTE[2] / 2, POCHETTE[1] + POCHETTE[2] / 2, nom, 'titre 2', ancre='center', width=self.d.px(250), justify='center')
        else:
            source, titre, artiste = s.get('lecteur') or '', s['title'], s['artist']
        police, haut = next(((p, h) for p, h in (('titre 1', 48), ('titre 2', 42)) if self.large(titre, p) <= large), ('titre 3', 34))
        lignes = self.couper(titre, police, large, 2)
        duree = not r and s.get('dur') or 0
        y = 216 - (28 + haut * len(lignes) + (32 if artiste else 0) + 59 + 84) / 2  # all of it, in the middle of the cover's height
        self.dire(x, y + 10, source, 'source', CLAIR)
        for i, ligne in enumerate(lignes):
            self.dire(x, y + 28 + haut * (i + .5), ligne, police)
        y += 28 + haut * len(lignes)
        if artiste:
            self.dire(x + 1, y + 18, self.couper(artiste, 'artiste', large)[0], 'artiste', CLAIR)
            y += 32
        if r:
            self.c.create_image(self.d.px(x), self.d.px(y + 24), anchor='nw', tags='vif',
                                image=self.photo('aplat', self.large(self.tr('EN DIRECT'), 'direct') + 24, 28, 9, '#e5372e' if r['live'] else '#5d6270'))
            self.dire(x + 12, y + 38, self.tr('EN DIRECT'), 'direct')
        elif duree:
            barre = self.c.create_image(self.d.px(x - 8), self.d.px(y + 29), anchor='w', tags='vif')
            self.temps = barre, self.dire(x, y + 50, '', 'temps', CLAIR), self.dire(x + large, y + 50, '', 'temps', CLAIR, 'e'), duree
        y, mot = y + 59 + 16 + 34, 'radio' if r else 'media'
        joue = r['playing'] if r else s['playing']
        self.zone('prev', x, y - 26, 52, 52, lambda: self.ordonner(mot + ' prev'), 'rond', 'prev', 52, 30, '', 1.0, BLANC, rayon=26)
        self.zone('lire', x + 66, y - 34, 68, 68, lambda: self.ordonner(mot + ' toggle'), 'rond', 'pause' if joue else 'lecture', 68, 32, BLANC, 1.0, '#14161d', rayon=34)
        self.zone('next', x + 148, y - 26, 52, 52, lambda: self.ordonner(mot + ' next'), 'rond', 'next', 52, 30, '', 1.0, BLANC, rayon=26)
        if self.niveau() is not None:
            self.c.create_image(self.d.px(VOLUME[0] - 22), self.d.px(y), image=self.photo('icone', 'son', 24), tags='vif')
            self.volume = self.c.create_image(self.d.px(VOLUME[0] - 8), self.d.px(y), anchor='w', tags='vif')
            self.zone('volume', VOLUME[0] - 8, y - 16, VOLUME[2] + 16, 32, None, rayon=10)

    def peindre_volume(self):
        v = self.niveau()
        if v is not None:
            self.c.itemconfig(self.volume, image=self.photo('barre', VOLUME[2], v / 100, 'volume' in (self.survol, self.appui)))

    def entete(self, titre):
        self.dire(PAGE[0] + 10, 27, self.tr(titre), 'page')

    def page_radio(self):
        r, stations = self.s.get('radio') or {}, list(radio.STATIONS.items())
        pages = -(-len(stations) // 12)
        self.entete('Radio')
        self.zone('avant', 795, 4, 44, 44, lambda: setattr(self, 'feuille', (self.feuille - 1) % pages), 'rond', 'gauche', 44, 20, '#ffffff', .15, '#ffffff', rayon=22)
        self.dire(867, 26, f'{self.feuille + 1} / {pages}', 'artiste', ancre='center')
        self.zone('apres', 896, 4, 44, 44, lambda: setattr(self, 'feuille', (self.feuille + 1) % pages), 'rond', 'droite', 44, 20, '#ffffff', .15, '#ffffff', rayon=22)
        for i, (ident, (nom, couleur, _)) in enumerate(stations[self.feuille * 12:self.feuille * 12 + 12]):
            x, y, la, logo = PAGE[0] + 211.5 * (i % 4), HAUT_PAGE + 122 * (i // 4), ident == r.get('id'), self.logo(ident)
            self.zone('station ' + ident, x, y, 199.5, 110, lambda ident=ident, la=la: self.ordonner('radio toggle' if la else 'radio ' + ident),
                      'station', couleur, la, logo, rayon=22)
            if not logo:
                self.dire(x + 45, y + 55, nom[0].upper(), 'lettre', ancre='center')
            mot = la and ('Injoignable' if r['down'] else 'En pause' if not r['playing'] else 'En direct' if r['live'] else 'Connexion')
            lignes = self.couper(nom, 'bouton', 101, 2)
            haut = y + 55 - 10 * (len(lignes) - 1) - (10 if mot else 0)
            for j, ligne in enumerate(lignes):
                self.dire(x + 88, haut + 20 * j, ligne, 'bouton', ENCRE if la else BLANC)
            if mot:
                self.dire(x + 88, haut + 20 * len(lignes), self.tr(mot), 'direct', DIRECT if mot == 'En direct' else '#4a4d57')

    def page_reglages(self, rangs):
        self.entete('Réglages')
        y, x1 = HAUT_PAGE, PAGE[2] - 26
        for nom, h in rangs:
            retrait, vitesses = nom == 'Retirer du jeu' and self.retrait, nom.startswith('Volant')
            self.dire(PAGE[0] + 26, y + h / 2 - 12 * vitesses, self.tr('Tout retirer du jeu ?' if retrait else nom), 'ligne')
            if nom == 'Style':
                for j, l in enumerate('ab'):
                    x = x1 - 318 + 166 * j
                    self.zone('style ' + l, x, y + h / 2 - 42, 152, 84, lambda l=l: self.ordonner('garde style ' + l), 'style', l, self.style == l, rayon=20)
                    self.dire(x + 132, y + h / 2, l.upper(), 'heure', ancre='center')
            elif vitesses:
                self.dire(PAGE[0] + 26, y + h / 2 + 13, self.tr(self.souci or '1 = le plus vif, 5 = le plus doux.'), 'petit', AMBRE if self.souci else CLAIR)
                x = x1 - 56 - 48 * len(volant.RESTES)
                for n in range(len(volant.RESTES) + 1):
                    w, ici = 40 if n else 56, n == self.volant
                    self.zone(f'volant {n}', x, y + h / 2 - 18, w, 36, lambda n=n: self.changer_volant(n), 'aplat', w, 36, 18, BLANC, 1.0 if ici else .13, 0.0, rayon=18)
                    self.dire(x + w / 2, y + h / 2, str(n) if n else self.tr('Non'), 'bouton', ENCRE if ici else BLANC, 'center')
                    x += w + 8
            else:
                mot = self.tr('Ouvrir' if nom == 'Journal' else 'Oui, tout retirer' if retrait else 'Désinstaller')
                w = round(self.large(mot, 'bouton')) + 48
                fond, encre = (('#ffffff', .17), BLANC) if nom == 'Journal' else (('#d9362c', 1.0), BLANC) if retrait else (('#ff453a', .24), '#ffb3ab')
                self.zone('journal' if nom == 'Journal' else 'retirer', x1 - w, y + h / 2 - 23, w, 46, montrer_journal if nom == 'Journal' else self.desinstaller,
                          'aplat', w, 46, 23, *fond, 0.0, rayon=23)
                self.dire(x1 - w / 2, y + h / 2, mot, 'bouton', encre, 'center')
            y += h

    def page_astuces(self, rangs):
        self.entete('Astuces')
        x, y = PAGE[0] + 26, HAUT_PAGE
        for (titre, lignes), h in rangs:
            self.dire(x, y + 28, titre, 'bouton')
            for i, ligne in enumerate(lignes):
                self.dire(x, y + 50 + 20 * i, ligne, 'petit', CLAIR)
            y += h

    def carte(self):
        """Where the app stands: a light for each of the game's pages it is on, and a button when there is something to do."""
        x0, x1, y = CARTE[0] + 24, CARTE[2] - 26, (CARTE[1] + CARTE[3]) / 2
        if self.action:
            mot = self.tr(self.action)
            w = round(self.large(mot, 'bouton')) + 52
            self.zone('action', x1 - w, y - 27, w, 54, self.installer, 'aplat', w, 54, 27, BLANC, 1.0, 0.0, rayon=27)
            self.dire(x1 - w / 2, y, mot, 'bouton', ENCRE, 'center')
            x1 -= w + 18
        titre, retrait = self.tr(self.titre), 17 if self.temoin else 0
        tient = x0 + max(self.large(titre, 'etat'), self.large(self.detail, 'petit') + retrait) + 18 < x1 - 369
        for i, v in enumerate(self.voyants):  # a long message takes their place
            self.c.coords(v, self.d.px(x1 - 363 + 17 * i), self.d.px(y))
            self.c.itemconfig(v, state='normal' if tient else 'hidden')
        deux = self.detail or self.occupe in ('installer', 'desinstaller')  # the cars' names are on their way
        self.dire(x0, y - 12 if deux else y, titre, 'etat')
        if self.temoin:
            self.c.create_image(self.d.px(x0 + 5), self.d.px(y + 18), image=self.photo('temoin'), tags='vif')
        self.id_detail = self.dire(x0 + retrait, y + 17, self.detail, 'petit', self.couleur, width=self.d.px(x1 - x0))

    def langues(self):
        y = 486 - 14 - 46 * len(LANGUES)
        self.c.create_image(self.d.px(24), self.d.px(y), image=self.photo('liste'), anchor='nw', tags='vif')
        for i, (l, nom) in enumerate(LANGUES.items()):
            self.zone(l, 31, y + 7 + 46 * i, 182, 46, lambda l=l: self.parler(l), 'ligne', l, l == self.langue)
            self.dire(83, y + 30 + 46 * i, nom, 'bouton')

    def minuter(self):
        """The clock, the song's time, the volume: what moves by itself."""
        def mettre(item, texte):
            if self.c.itemcget(item, 'text') != texte:
                self.c.itemconfig(item, text=texte)
        mettre(self.heure, time.strftime('%H:%M'))
        if 'volume' in self.zones:
            self.peindre_volume()
        if self.page == 'musique' and self.temps:
            barre, passe, reste, fin = self.temps
            pos = min(fin, self.s['pos'] + (time.time() - self.s['at'] / 1000 if self.s['playing'] else 0))
            mmss = lambda v: f'{int(v) // 60}:{int(v) % 60:02d}'
            mettre(passe, mmss(pos))
            mettre(reste, '-' + mmss(fin - pos))
            part = round(pos / fin * 442) / 442
            if part != self.part or not self.c.itemcget(barre, 'image'):
                self.part, self.jauge = part, ImageTk.PhotoImage(self.d.barre(442, part))
                self.c.itemconfig(barre, image=self.jauge)

    fondu = part = None

    def fondre(self, vers, duree):
        """The window's picture gives way to that one."""
        if self.fondu:
            self.root.after_cancel(self.fondu)
        de, t0 = self.image, time.monotonic()

        def pas():
            t = min(1, (time.monotonic() - t0) / duree) if duree else 1
            self.image = Image.blend(de, vers, t) if t < 1 else vers
            self.fond.paste(self.image)
            self.fondu = self.root.after(15, pas) if t < 1 else None
        pas()

    def allumer(self, n, force=1):
        for i, (item, v) in enumerate(zip(self.voyants, VOYANTS)):
            self.c.itemconfig(item, image=self.lampes[v, force if i < n else 0])

    def balayer(self, etapes, ms=16):
        """The lights run through etapes at full power, then rest on the number of screens hooked."""
        if etapes:
            self.allumer(etapes[0], 2)
            self.root.after(ms, self.balayer, etapes[1:], ms)
        elif self.occupe in (None, 'etat'):
            self.allumer(self.poses)

    # what other threads have to say goes through self.file: Tk belongs to this one

    def ecouter(self):
        """EVO-CarPlay.exe started again: this one comes to the front."""
        while ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(self.sonnette), -1) == 0:
            self.file.put((self.ouvrir,))

    dernier = ''

    def entendre(self, texte):
        """The PC part's messages; its log line only once when it repeats itself twenty times a second."""
        if texte != self.dernier:
            self.dernier = texte
            print(time.strftime('%H:%M:%S'), texte)

    def boucle(self):
        while not self.file.empty():
            f, *a = self.file.get()
            f(*a)
        if self.root.state() == 'normal':
            self.tic()
        self.veiller()
        self.root.after(30 if self.occupe else 50 if time.monotonic() < self.vif else 200, self.boucle)

    # the PC part

    def veiller(self):
        """Starts it as soon as the app's folder is there and no other one is at work in it."""
        if time.monotonic() > self.regard:
            jeu, self.regard = inst.crochet.game_running(), time.monotonic() + 2
            if jeu != self.joue:
                self.entendre(f'Jeu ouvert, {jeu}' if jeu else 'Jeu fermé')
                self.adouci = 0
            self.joue = jeu
            if jeu and self.volant and jeu != self.adouci:
                threading.Thread(target=self.adoucir, args=(jeu,), daemon=True).start()
        if self.occupe or self.pc and self.pc.is_alive() or time.monotonic() < self.apres:
            return
        self.apres = time.monotonic() + 2
        ailleurs = ecp_pc.en_marche(inst.ECP)
        if not ailleurs and inst.ECP.is_dir():
            self.apres += 8  # one that stops by itself is not started again at once
            self.arret = threading.Event()
            self.pc = threading.Thread(target=self.tourner, args=(self.arret,), daemon=True)
            self.pc.start()
        self.ailleurs = ailleurs
        self.ecrire()

    def tourner(self, arret):
        try:
            ecp_pc.tourner(inst.ECP, inst.ACE / 'Logs', arret)
        except Exception:
            traceback.print_exc()
        self.file.put((self.ecrire,))

    def arreter_pc(self):
        self.arret.set()
        if self.pc:
            self.pc.join(5)

    # the steering wheel the game draws

    def changer_volant(self, n):
        self.volant, self.souci = n, ''
        with contextlib.suppress(OSError):
            if n:
                VOLANT.parent.mkdir(parents=True, exist_ok=True)
                VOLANT.write_text(str(n), encoding='utf-8')
            else:
                VOLANT.unlink()
        if self.joue:
            threading.Thread(target=self.adoucir, args=(self.joue,), daemon=True).start()

    def adoucir(self, jeu):
        """In that game, as it is set now: one at a time, so the last one asked for is the one that stays."""
        with self.verrou:
            n, fait, souci = self.volant, True, ''
            try:
                volant.regler(jeu, volant.RESTES[n - 1] if n else None)
                mot = f'réglage {n}' if n else 'comme d’origine'
            except LookupError as e:
                souci, mot = 'Pas possible avec cette version du jeu.', e
            except OSError as e:  # one that has just started or closed, too: tried again in two seconds
                fait, souci, mot = False, 'Windows refuse l’accès au jeu.' if inst.crochet.game_running() == jeu else '', e
            self.adouci, self.souci = jeu if n and fait else 0, souci if n else ''
            self.entendre(f'Volant : {mot}')

    # new versions

    def chercher(self):
        """shortcut: looked for once, at the start; again now and then if apps left open for days miss new versions too long."""
        try:
            self.file.put((self.annoncer, maj.nouvelle(VERSION, EXE)))
        except (OSError, ValueError, LookupError) as e:  # no network, or a private repository
            print('Mise à jour :', e)

    def annoncer(self, nouvelle):
        self.nouvelle = nouvelle
        self.ecrire()

    def relancer(self):
        self.occupe, self.relance = None, True
        self.quitter()  # main() starts the new one

    # in and out of the game

    def installer(self):
        self.travailler('telecharger' if self.nouvelle else 'installer')

    def desinstaller(self):
        """Asked twice, a double click counting once: it also forgets where each car's screen is."""
        if not self.retrait:
            def oublier():
                self.retrait = None
                self.ecrire()
            self.retrait, self.demande = self.root.after(5000, oublier), time.monotonic()
            self.ecrire()
        elif time.monotonic() - self.demande > .6:
            self.root.after_cancel(self.retrait)
            self.retrait = None
            self.travailler('desinstaller')

    def travailler(self, quoi):
        """'installer', 'desinstaller', 'telecharger' the new version, or 'etat': only a look at where things stand."""
        if self.occupe:  # that look, half a second at most
            self.root.after(50, self.travailler, quoi)
            return
        self.occupe, self.erreur = quoi, ''
        self.ecrire()
        threading.Thread(target=self.travail, args=(quoi,), daemon=True).start()

    def travail(self, quoi):
        rates, erreur, posees, fichiers = [], '', [], ''
        try:
            jeu = inst.trouver_jeu()
            if quoi == 'telecharger':
                try:
                    maj.remplacer(EXE, self.nouvelle[1])
                except OSError as e:
                    print('Mise à jour :', e)
                    raise RuntimeError('Téléchargement impossible, réessaie plus tard.') from e
                self.file.put((self.relancer,))
                return
            if quoi != 'etat':
                if quoi == 'desinstaller':
                    self.arreter_pc()
                    if ecp_pc.en_marche(inst.ECP):
                        raise RuntimeError('Ferme d’abord la fenêtre EVO-CarPlay PC.')
                rates = getattr(inst, quoi)(jeu, lambda i, nom: self.file.put((self.avancer, quoi, i, nom)))
            if jeu:
                posees, fichiers = inst.etat(jeu)
        except Exception as e:
            traceback.print_exc()
            erreur = 'Ses fichiers sont inaccessibles : ferme le jeu, puis rouvre cette fenêtre.' if isinstance(e, OSError) else str(e)
        for nom, pourquoi in rates:
            print(f'{quoi}, {nom} : {pourquoi}')
        if rates:
            s = 's' * (len(rates) > 1)
            erreur = self.tr(f'{{}} écran{s} pas {"installé" if quoi == "installer" else "retiré"}{s} : {{}}').format(len(rates), self.tr(rates[0][1]))
        self.file.put((self.fini, quoi, jeu, len(posees), fichiers, erreur))

    def avancer(self, quoi, i, nom):
        self.c.itemconfig(self.id_detail, text=self.tr(nom))
        self.allumer(i + 1 if quoi == 'installer' else N - 1 - i, 2)

    def fini(self, quoi, jeu, poses, fichiers, erreur):
        self.occupe, self.jeu, self.erreur, self.apres = None, jeu, erreur, 0
        if jeu and fichiers:  # else the look at the game failed: what was known stays
            self.poses, self.fichiers = poses, fichiers
        bilan = f'Écrans posés : {self.poses} sur {N}, fichiers {self.fichiers or "?"}, {self.erreur or "rien à signaler"}'
        if bilan != self.bilan:
            self.bilan = bilan
            self.entendre(bilan)
        if quoi == 'installer':
            self.garder_langue()  # taking the app out had removed it
        self.volant = volant_garde()  # and this
        if quoi == 'installer' and self.poses == N:
            self.balayer([N, 0, N, 0, N, N, N], 90)
        else:
            self.balayer([])
        self.ecrire()

    # the window

    def ecrire(self):
        """Where the app stands, in two lines, and the button that goes with it."""
        n, detail, couleur, temoin, tr = self.poses, '', CLAIR, False, self.tr
        action, retirable = '', False
        if self.occupe and (self.occupe != 'etat' or not self.jeu):
            titre = {'etat': 'Recherche du jeu', 'installer': 'Installation', 'desinstaller': 'Désinstallation', 'telecharger': 'Téléchargement'}[self.occupe]
        elif not self.jeu:
            titre, detail = 'Jeu introuvable', 'Assetto Corsa EVO n’est pas dans tes jeux Steam.'
        elif not self.fichiers:
            titre = 'Jeu illisible'
        elif not n and self.fichiers == 'absents':
            titre, detail, action = 'Pas installé', tr('{} voitures').format(N - 1), 'Installer'
        elif n == N and self.fichiers == 'à jour' and not self.nouvelle:
            titre, retirable = 'Installé', True
            temoin = bool(self.pc and self.pc.is_alive())
            detail = f'{NOM} v{VERSION}' if temoin else 'EVO-CarPlay PC déjà ouvert dans une autre fenêtre' if self.ailleurs else 'EVO-CarPlay PC arrêté'
        else:
            titre, action, retirable = 'À mettre à jour', 'Mettre à jour', True
            detail = (tr('{} écrans à reposer' if N - n > 1 else '{} écran à reposer').format(N - n) if n < N
                      else tr('Version {} disponible').format(self.nouvelle[0]) if self.nouvelle else 'Nouvelle version prête')
        if self.erreur:
            detail, couleur, temoin = self.erreur, AMBRE, False
        self.titre, self.detail, self.couleur, self.temoin, self.action, self.retirable = titre, tr(detail), couleur, temoin, action, retirable
        self.tic()

    def ouvrir(self):
        if self.occupe is None:  # the game may have been updated since the last look
            self.travailler('etat')
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def fermer(self):
        """The window's cross: the PC part goes on behind its icon; with none at work, the app ends."""
        if not (self.pc and self.pc.is_alive()):
            return self.quitter()
        self.root.withdraw()
        if not self.prevenu:
            self.prevenu = True
            self.icone.notify(self.tr('EVO-CarPlay PC reste en marche ici.'), NOM)

    def quitter(self):
        if self.occupe:  # never in the middle of a page
            self.root.after(200, self.quitter)
            return
        self.root.withdraw()
        self.root.quit()  # main() ends the rest


def main():
    if sys.argv[1:2] == ['--radio']:  # started by the PC part, as the next one: a process with no window
        return radio.main()
    if sys.argv[1:2] == ['--son']:  # started by the PC part: the sound's own process, no window
        import habitacle
        try:
            return habitacle.main(Path(sys.argv[2]), *map(int, sys.argv[3:]))
        except Exception:  # else Windows shows a box over the game, and the log knows nothing of it
            traceback.print_exc(file=sys.stdout)
            sys.exit(1)
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    if EXE:
        suite = sys.argv[1:2] == ['--suite']  # started by the version it replaces: that one has to be gone first
        ancien = suite and k.OpenProcess(0x100000, False, int(sys.argv[2]))
        if ancien:
            k.WaitForSingleObject(ancien, 15000)
        for _ in range(20 if suite else 1):  # it is removed as soon as Windows lets it go
            with contextlib.suppress(OSError):
                EXE.with_suffix('.vieux').unlink(missing_ok=True)
                break
            time.sleep(.1)
    # one at a time per Saved Games\ACE: the second one wakes the first
    k.CreateEventW.restype = ctypes.c_void_p
    sonnette = k.CreateEventW(None, False, False, f'{NOM} {inst.ACE}'.replace('\\', '/'))
    if ctypes.get_last_error() == 183:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        k.SetEvent(ctypes.c_void_p(sonnette))
        return
    if sys.stdout is None:  # the exe has no console
        sys.stdout = sys.stderr = Journal()
    admin = ', en administrateur' if ctypes.windll.shell32.IsUserAnAdmin() else ''
    print(f'\n=== {NOM} {VERSION}, {time.strftime("%d/%m/%Y %H:%M:%S")}, Windows {platform.version()}{admin}')
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    f = Fenetre(sonnette, bool(EXE) and suite)
    f.root.mainloop()
    f.arreter_pc()
    f.icone.stop()
    if f.relance:  # the variable: the new exe unpacks itself, else it would use this one's files
        subprocess.Popen([EXE, '--suite', str(os.getpid())], env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})


if __name__ == '__main__':
    main()
