"""EVO-CarPlay.exe: puts the app on the game's car screens or takes it out (outils\\installation.py), and runs the PC part
(pc\\ecp_pc.py) from the moment it opens; closing the window leaves it at work behind an icon by the clock. When GitHub has
a newer version (outils\\maj.py), its main button gets that one first, which then starts by itself and goes on.
The window is a dash: one shift light per game page the app is hooked to, over a screen that shows the song and, in its
corner, the language: the window's and the car's screens' (ANGLAIS, ecp_pc.LANGUE). « Journal », under it, shows the log to send when
something does not work.
fabriquer.py builds the exe. ECP_JEU and ECP_ACE stand in for the game's package and Saved Games\\ACE (tests)."""
import base64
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
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageTk  # noqa: E402

import ecp_pc  # noqa: E402
import installation as inst  # noqa: E402
import maj  # noqa: E402
import radio  # noqa: E402

NOM = 'EVO-CarPlay'
VERSION = '4.2'  # its tag on GitHub: only a higher one is offered
EXE = Path(sys.executable) if getattr(sys, 'frozen', False) else None
N = len(inst.PAGES)
# the dash, in units of 1/96 inch
LARGEUR, HAUTEUR = 760, 446
BOITIER = (24, 8, 736, 324)  # the black unit holding the lights and the screen
ECRAN = (38, 54, 722, 310)
PLAT = 334  # under it the dash is one flat colour: the buttons are real widgets
HAUT, BAS = '#30333a', '#1d1f23'
IVOIRE, GRIS, DISCRET, ENCRE, AMBRE = '#f2efe8', '#a3a7af', '#7d828c', '#17181c', '#ffb340'
VOYANTS = ['#2fe36c'] * 8 + ['#ff3b30'] * 7 + ['#4a83ff'] * 7
VERT = VOYANTS[0]
LANGUES = {'fr': 'Français', 'en': 'English'}
REGLAGE = inst.SAUVEGARDE.parent / 'langue.txt'  # the one chosen; it goes with the rest when the app is taken out of the game
CHOIX = (ECRAN[2] - 12, ECRAN[1] + 12, 56, 28)  # the flag and its arrow: right, top, width, height
LISTE = (CHOIX[1] + CHOIX[3] + 6, 160, 34, 6)  # under them, when open: top, width, height of a line, margin
ANGLAIS = {
    'Recherche du jeu': 'Looking for the game', 'Installation': 'Installing', 'Désinstallation': 'Uninstalling', 'Téléchargement': 'Downloading',
    'Jeu introuvable': 'Game not found', 'Assetto Corsa EVO n’est pas dans tes jeux Steam.': 'Assetto Corsa EVO is not among your Steam games.',
    'Jeu illisible': 'Can’t read the game', 'Pas installé': 'Not installed', '{} voitures': '{} cars', 'Installé': 'Installed',
    'EVO-CarPlay PC en marche': 'EVO-CarPlay PC is running', 'EVO-CarPlay PC arrêté': 'EVO-CarPlay PC has stopped',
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
    'absente du jeu': 'not in the game', 'HUD du jeu': 'Game HUD', 'Journal': 'Log'}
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


def degrade(w, h, haut, bas):
    return Image.composite(Image.new('RGB', (w, h), bas), Image.new('RGB', (w, h), haut), Image.linear_gradient('L').resize((w, h)))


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
    """Everything drawn: the dash with its screen, the lights, the buttons. k = pixels per unit."""

    def __init__(self, k):
        self.k, p = k, self.px
        self.marque = Image.open(ICI / 'marque.png').convert('RGBA')
        w, h, plat = p(LARGEUR), p(HAUTEUR), p(PLAT)
        self.planche = Image.new('RGB', (w, h), BAS)
        self.planche.paste(degrade(w, plat, HAUT, BAS))
        grain = Image.effect_noise((w, plat), 3).convert('RGB')  # soft-touch plastic; also hides the gradient's bands
        self.planche.paste(ImageChops.add(self.planche.crop((0, 0, w, plat)), grain, 1, -128))
        x0, y0, x1, y1 = map(p, BOITIER)
        bw, bh = x1 - x0, y1 - y0
        corps = degrade(bw, bh, '#777d89', '#24262b')  # its edge catches the light from above
        e = max(1, p(1.4))
        corps.paste(degrade(bw - 2 * e, bh - 2 * e, '#17181c', '#0a0b0d'), (e, e), arrondi(bw - 2 * e, bh - 2 * e, p(20) - e))
        self.boitier = corps, arrondi(bw, bh, p(20)), (x0, y0)
        tour = Image.new('L', (w, h))
        tour.paste(self.boitier[1], (x0, y0))
        self.ombre = ImageChops.offset(tour, 0, p(9)).filter(ImageFilter.GaussianBlur(p(12))).point(lambda v: v * 6 // 10)
        self.lueur = tour.filter(ImageFilter.GaussianBlur(p(26))).point(lambda v: v * 8 // 10)
        # both die out before the flat part, and the glow before the title bar
        rampe = Image.new('L', (w, h))
        rampe.paste(255, (0, 0, w, plat))
        rampe.paste(ImageChops.invert(Image.linear_gradient('L').resize((w, p(18)))), (0, plat - p(18)))
        self.ombre = ImageChops.multiply(self.ombre, rampe)
        rampe.paste(Image.linear_gradient('L').resize((w, p(60))))
        self.lueur = ImageChops.multiply(self.lueur, rampe)

    def px(self, v):
        return round(v * self.k)

    def tableau(self, ecran, teinte=None):
        """The whole window's picture with that on its screen; teinte: a picture whose colours light the dash around."""
        im = self.planche.copy()
        if teinte:
            t = ImageEnhance.Color(teinte.resize((8, 5), Image.BOX).resize(im.size, Image.BICUBIC)).enhance(1.5)
            im = Image.composite(ImageChops.screen(im, ImageEnhance.Brightness(t).enhance(.7)), im, self.lueur)
        im.paste('#000000', mask=self.ombre)
        corps, masque, coin = self.boitier
        im.paste(corps, coin, masque)
        x0, y0, x1, y1 = map(self.px, ECRAN)
        im.paste(ecran, (x0, y0), arrondi(x1 - x0, y1 - y0, self.px(9)))
        return im

    def nuit(self):
        """The car screen's own background (style A)."""
        w, h = self.px(ECRAN[2] - ECRAN[0]), self.px(ECRAN[3] - ECRAN[1])
        im = Image.new('RGB', (w, h), '#07080c')
        r = Image.radial_gradient('L').resize((w * 2, h * 3), Image.BICUBIC).point(lambda v: max(0, 255 - v * 14 // 10))
        im.paste('#22335a', (round(w * .8) - w, round(h * .1) - h * 3 // 2), r)
        return im

    def accueil(self):
        im = self.nuit()
        c = self.px(118)
        m = self.marque.resize((c, c), Image.LANCZOS)
        im.paste(m, ((im.width - c) // 2, (im.height - c) // 2), m)
        return im

    def sans_pochette(self):
        """The note on its gradient, as the car's screen shows it."""
        im = Image.composite(Image.new('RGB', (512, 512), '#5b3cc4'), Image.new('RGB', (512, 512), '#ff9a68'),
                             Image.linear_gradient('L').rotate(45, Image.BICUBIC, True).crop((91, 91, 271, 271)).resize((512, 512)))
        d, e = ImageDraw.Draw(im), 512 / 48 * .5
        q = lambda *v: [c * e + 128 for c in v]
        d.line(q(19, 35, 19, 12, 38, 8, 38, 31), fill='white', width=20, joint='curve')
        for x, y in ((14, 35), (33, 31)):
            d.ellipse(q(x - 6, y - 6, x + 6, y + 6), fill='white')
        return im

    def musique(self, photo):
        """The song page, its texts and progress left out: those are the window's."""
        im = self.nuit()
        flou = photo.resize((im.width, im.width)).crop((0, (im.width - im.height) // 2, im.width, (im.width + im.height) // 2))
        flou = ImageEnhance.Brightness(flou.filter(ImageFilter.GaussianBlur(self.px(40)))).enhance(.36)
        im = Image.blend(im, flou, .8)
        c, m = self.px(192), self.px(32)
        ombre = Image.new('L', im.size)
        ombre.paste(arrondi(c, c, self.px(10)), (m, m + self.px(6)))
        im.paste('#000000', mask=ombre.filter(ImageFilter.GaussianBlur(self.px(12))).point(lambda v: v // 2))
        im.paste(photo.resize((c, c), Image.LANCZOS), (m, m), arrondi(c, c, self.px(10)))
        return im

    def voyant(self, couleur, force, large=20, rayon=2.5):
        """A light: 0 off, 1 lit at rest, 2 full."""
        w, h, m, r = self.px(large), self.px(8), self.px(14), self.px(rayon)
        im = Image.new('RGBA', (w + 2 * m, h + 2 * m))
        verre = Image.new('L', im.size)
        verre.paste(arrondi(w, h, r), (m, m))
        if not force:
            im.paste('#24272d', mask=verre)
            return im
        im.paste(couleur, (0, 0, *im.size))
        halo = (.35, 1.1)[force - 1]
        im.putalpha(verre.filter(ImageFilter.GaussianBlur(self.px(5))).point(lambda v: min(255, int(v * halo))))
        coeur = degrade(w, h, melange(couleur, '#ffffff', (.0, .55)[force - 1]), couleur)
        if force == 1:
            coeur = ImageEnhance.Brightness(coeur).enhance(.72)
        im.paste(coeur.convert('RGBA'), (m, m), arrondi(w, h, r))
        return im

    def bouton(self, fond, arete, w=184, h=50, cadre=False):
        """Drawn on the flat part of the dash, with room for the keyboard focus ring."""
        p, m = self.px, self.px(5)
        w, h = p(w), p(h)
        im = Image.new('RGB', (w + 2 * m, h + 2 * m), BAS)
        if cadre:
            im.paste(IVOIRE, mask=arrondi(*im.size, p(15)))
            e = p(2)
            im.paste(BAS, (e, e), arrondi(im.width - 2 * e, im.height - 2 * e, p(13)))
        im.paste(degrade(w, h, arete, fond), (m, m), arrondi(w, h, p(11)))
        im.paste(fond, (m + 1, m + 1), arrondi(w - 2, h - 2, p(11) - 1))
        return im

    def drapeau(self, langue):
        w, h = 480, 320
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
        w, h = self.px(24), self.px(16)
        im = im.resize((w, h), Image.LANCZOS).convert('RGBA')
        im.putalpha(arrondi(w, h, self.px(3)))
        return im

    def trait(self, im, points, epais=1.8):
        """A line through points, drawn four times as large."""
        m = Image.new('L', (im.width * 4, im.height * 4))
        d, k = ImageDraw.Draw(m), self.k * 4
        points = [(x * k, y * k) for x, y in points]
        d.line(points, fill=255, width=round(epais * k), joint='curve')
        for x, y in points:
            r = epais * k / 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        im.paste(IVOIRE, mask=m.resize(im.size, Image.LANCZOS))

    def choix(self, langue, dessus, cadre):
        """The flag and its arrow, on the window's screen; cadre: the keyboard is on them."""
        p, (_, _, w, h) = self.px, CHOIX
        im = Image.new('RGBA', (p(w), p(h)), IVOIRE)
        im.putalpha(arrondi(*im.size, p(9)).point(lambda v: v * (255 if cadre else 60 if dessus else 32) // 255))
        if cadre:
            e = p(2)
            im.paste('#24272d', (e, e), arrondi(im.width - 2 * e, im.height - 2 * e, p(9) - e))
        im.alpha_composite(self.drapeau(langue), (p(9), p(6)))
        self.trait(im, [(39.5, 12), (43.5, 16), (47.5, 12)])
        return im

    def liste(self, langue, vise):
        """The open list: a flag per line, a tick on the language in use, vise lit; the names are the window's."""
        p, (_, w, ligne, m) = self.px, LISTE
        im = Image.new('RGBA', (p(w), p(2 * m + ligne * len(LANGUES))), '#454a55')
        im.putalpha(arrondi(*im.size, p(11)))
        im.paste('#1b1d23', (1, 1), arrondi(im.width - 2, im.height - 2, p(11) - 1))
        for i, l in enumerate(LANGUES):
            y = m + ligne * i
            if l == vise:
                im.paste('#343841', (p(m), p(y)), arrondi(p(w - 2 * m), p(ligne), p(7)))
            im.alpha_composite(self.drapeau(l), (p(m + 9), p(y + 9)))
            if l == langue:
                self.trait(im, [(w - 28, y + 17), (w - 24.5, y + 20.5), (w - 17, y + 13)])
        return im


class Bouton(tk.Label):
    """A drawn button, for the mouse and the keyboard (Tab, Space, Enter); teinte: 'clair', 'sombre' or 'rouge'. Not a
    tk.Button: Windows draws a dotted frame over that one's focus ring."""
    FACES = {'clair': ('#f2efe8', '#ffffff', ENCRE), 'sombre': ('#33363d', '#50545e', IVOIRE), 'rouge': ('#d9362c', '#ff7a70', '#ffffff')}
    images = {}

    def __init__(self, fenetre, dessins, police, action):
        super().__init__(fenetre, compound='center', bd=0, highlightthickness=0, padx=0, pady=0, bg=BAS, cursor='hand2', font=police, takefocus=1)
        self.dessins, self.teinte, self.dessus, self.cadre = dessins, 'clair', False, False
        for ev, a, v in (('<Enter>', 'dessus', True), ('<Leave>', 'dessus', False), ('<FocusIn>', 'cadre', True), ('<FocusOut>', 'cadre', False)):
            self.bind(ev, lambda e, a=a, v=v: (setattr(self, a, v), self.peindre()))
        self.bind('<ButtonRelease-1>', lambda e: self.dessus and action())
        for ev in ('<space>', '<Return>'):
            self.bind(ev, lambda e: action())

    def peindre(self):
        cle = self.teinte, self.dessus, self.cadre
        fond, arete, encre = self.FACES[self.teinte]
        if cle not in self.images:
            f = melange(fond, '#ffffff', .1 if self.teinte != 'clair' else 1) if self.dessus else fond
            self.images[cle] = ImageTk.PhotoImage(self.dessins.bouton(f, arete, cadre=self.cadre))
        self.config(image=self.images[cle], fg=encre)

    def montrer(self, texte, teinte):
        self.teinte = teinte
        self.config(text=texte)
        self.peindre()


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
        self.d = d = Dessins(r.winfo_fpixels('1i') / 96)
        p = d.px
        r.geometry(f'{p(LARGEUR)}x{p(HAUTEUR)}+{(r.winfo_screenwidth() - p(LARGEUR)) // 2}+{(r.winfo_screenheight() - p(HAUTEUR)) // 3}')
        self.file, self.sonnette = queue.Queue(), sonnette
        self.jeu, self.occupe, self.erreur, self.poses, self.fichiers = None, None, '', 0, ''
        self.pc, self.arret, self.apres, self.ailleurs, self.prevenu = None, threading.Event(), 0, False, False
        self.cle, self.retrait, self.demande, self.joue, self.regard = None, None, 0, False, 0
        self.nouvelle, self.relance, self.bilan = None, False, ''

        police = lambda nom, taille: tkinter.font.Font(family=nom, size=-p(taille))
        self.polices = {'titre': police('Segoe UI Semibold', 29), 'artiste': police('Segoe UI', 19)}
        self.c = c = tk.Canvas(r, width=p(LARGEUR), height=p(HAUTEUR), highlightthickness=0, bd=0, bg=BAS)
        c.pack()
        self.image = d.tableau(Image.new('RGB', (p(ECRAN[2] - ECRAN[0]), p(ECRAN[3] - ECRAN[1])), '#000000'))
        self.fond = ImageTk.PhotoImage(self.image)
        c.create_image(0, 0, image=self.fond, anchor='nw')
        self.lampes = {(v, f): ImageTk.PhotoImage(d.voyant(v, f)) for v in set(VOYANTS) for f in (0, 1, 2)}
        x, y = (BOITIER[0] + BOITIER[2] - 21 * 28 - 2 * 14) / 2, (BOITIER[1] + ECRAN[1]) / 2 + 1
        self.voyants = [c.create_image(p(x + 28 * i + 14 * ((i > 7) + (i > 14))), p(y), image=self.lampes[v, 0]) for i, v in enumerate(VOYANTS)]
        x, y = ECRAN[0] + 254, ECRAN[1]
        t = lambda dx, dy, anchor, font: c.create_text(p(x + dx), p(y + dy), anchor=anchor, font=font, fill='#0b0d14')
        temps = police('Segoe UI', 14)
        self.textes = {'titre': (t(0, 62, 'nw', self.polices['titre']), '#ffffff'), 'artiste': (t(1, 104, 'nw', self.polices['artiste']), '#c6cad2'),
                       'passe': (t(1, 176, 'nw', temps), '#c6cad2'), 'reste': (t(398, 176, 'ne', temps), '#c6cad2')}
        self.barre = arrondi(p(398), p(5), p(2.5))
        self.jauge = c.create_image(p(x), p(y + 162), anchor='nw')
        self.titre = c.create_text(p(28), p(352), anchor='nw', font=police('Bahnschrift SemiBold', 27), fill=IVOIRE)
        self.lien = c.create_text(p(28), p(417), anchor='nw', font=police('Bahnschrift', 13), fill=DISCRET)
        self.detail = c.create_text(p(28), p(389), anchor='nw', font=police('Bahnschrift', 16), fill=GRIS)
        self.vert = ImageTk.PhotoImage(d.voyant(VERT, 2, 8, 4))
        self.temoin = c.create_image(p(33), p(400), state='hidden', image=self.vert)
        gros = police('Bahnschrift SemiBold', 17)
        self.boutons = [Bouton(r, d, gros, a) for a in (self.installer, self.desinstaller)]
        self.places = [c.create_window(p(741 - 196 * i), p(347), anchor='ne', window=b, state='hidden') for i, b in enumerate(self.boutons)]

        self.langue = ecp_pc.LANGUE = langue_gardee()
        self.vise, self.depliee, self.cadre, self.photos = None, False, False, {}
        (droite, haut), (y, large, ligne, m) = CHOIX[:2], LISTE
        self.choix = c.create_image(p(droite), p(haut), anchor='ne')
        self.liste = [c.create_image(p(droite), p(y), anchor='ne')] + [
            c.create_text(p(droite - large + m + 43), p(y + m + ligne * (i + .5) - 1), anchor='w', text=nom, font=police('Bahnschrift', 16), fill=IVOIRE)
            for i, nom in enumerate(LANGUES.values())]
        c.bind('<Motion>', lambda e: self.viser(self.dessous(e)))
        c.bind('<Leave>', lambda e: self.deplier(False))
        c.bind('<ButtonRelease-1>', lambda e: self.choisir(self.dessous(e)))
        touches = tk.Frame(r, width=1, height=1, bg=HAUT, takefocus=1)  # what is drawn can't have the keyboard: this can, after the buttons
        touches.place(x=0, y=0)
        for ev in ('<space>', '<Return>', '<Up>', '<Down>', '<Escape>'):
            touches.bind(ev, self.clavier)
        for ev, v in (('<FocusIn>', True), ('<FocusOut>', False)):
            touches.bind(ev, lambda e, v=v: (setattr(self, 'cadre', v), self.deplier(False)))
        r.bind('<FocusOut>', lambda e: self.deplier(False))
        self.deplier(False)

        r.update_idletasks()
        barre = int(r.wm_frame(), 16)
        teinte = lambda s: ctypes.c_int(int(s[5:7] + s[3:5] + s[1:3], 16))
        for attribut, v in ((20, ctypes.c_int(1)), (35, teinte(HAUT)), (36, teinte(IVOIRE))):  # Windows 11: the title bar is part of the dash
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(barre), attribut, ctypes.byref(v), 4)

        ecp_pc.dire, ecp_pc.jeu_ouvert = self.entendre, lambda: self.joue
        self.icone = pystray.Icon(NOM, Image.open(ICI / 'icone.ico'), NOM, pystray.Menu(
            pystray.MenuItem(lambda _: self.tr('Ouvrir'), lambda: self.file.put((self.ouvrir,)), default=True),
            pystray.MenuItem(lambda _: self.tr('Journal'), montrer_journal),
            pystray.MenuItem(lambda _: self.tr('Quitter'), lambda: self.file.put((self.quitter,)))))
        self.icone.run_detached()
        threading.Thread(target=self.ecouter, daemon=True).start()
        r.attributes('-alpha', 0)  # Windows shows a new window blank before its first picture
        self.ouvrir()
        r.update()
        r.attributes('-alpha', 1)
        self.fondre(d.tableau(d.accueil()), .6)
        self.balayer(list(range(0, N + 1)) + list(range(N, -1, -1)))
        if suite:
            self.travailler('installer')
        if EXE:
            threading.Thread(target=self.chercher, daemon=True).start()
        self.boucle()

    # the language

    def tr(self, texte):
        return ANGLAIS.get(texte, texte) if self.langue == 'en' else texte

    def dessous(self, e):
        """What is at that point: 'choix' (the flag and its arrow), a language of the open list, 'journal' (its link) or None."""
        x0, y0, x1, y1 = self.c.bbox(self.lien)
        if x0 - 6 <= e.x <= x1 + 6 and y0 - 4 <= e.y <= y1 + 6:
            return 'journal'
        x, y = CHOIX[0] - e.x / self.d.k, e.y / self.d.k
        if 0 <= x <= CHOIX[2] and 0 <= y - CHOIX[1] <= CHOIX[3]:
            return 'choix'
        n = (y - LISTE[0] - LISTE[3]) // LISTE[2]
        return list(LANGUES)[int(n)] if self.depliee and 0 <= x <= LISTE[1] and 0 <= n < len(LANGUES) else None

    def viser(self, quoi):
        def photo(nom, *a):
            if (nom, *a) not in self.photos:
                self.photos[nom, *a] = ImageTk.PhotoImage(getattr(self.d, nom)(*a))
            return self.photos[nom, *a]
        self.vise = quoi
        self.c.itemconfig(self.choix, image=photo('choix', self.langue, self.depliee or quoi == 'choix', self.cadre))
        self.c.itemconfig(self.liste[0], image=photo('liste', self.langue, quoi if quoi in LANGUES else None))
        self.c.itemconfig(self.lien, fill=IVOIRE if quoi == 'journal' else DISCRET)
        self.c.config(cursor='hand2' if quoi else '')

    def deplier(self, oui):
        self.depliee = oui
        for item in self.liste:
            self.c.itemconfig(item, state='normal' if oui else 'hidden')
        self.viser(self.vise if oui else None)

    def choisir(self, quoi):
        """A click: the flag opens the list or closes it, a language is taken, anything else closes."""
        if quoi in LANGUES:
            self.langue = ecp_pc.LANGUE = quoi
            self.garder_langue()
            self.icone.update_menu()
            self.ecrire()
        elif quoi == 'journal':
            montrer_journal()
        self.deplier(quoi == 'choix' and not self.depliee)

    def garder_langue(self):
        with contextlib.suppress(OSError):
            REGLAGE.parent.mkdir(parents=True, exist_ok=True)
            REGLAGE.write_text(self.langue, encoding='utf-8')

    def clavier(self, e):
        noms = list(LANGUES)
        if e.keysym == 'Escape':
            self.deplier(False)
        elif not self.depliee:
            self.deplier(True)
            self.viser(self.langue)
        elif e.keysym in ('Up', 'Down'):
            self.viser(noms[(noms.index(self.vise) + (1 if e.keysym == 'Down' else -1)) % len(noms)] if self.vise in noms else self.langue)
        else:
            self.choisir(self.vise)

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
            self.musique()
        self.veiller()
        self.root.after(200 if not self.occupe else 30, self.boucle)

    # the PC part

    def veiller(self):
        """Starts it as soon as the app's folder is there and no other one is at work in it."""
        if time.monotonic() > self.regard:
            jeu, self.regard = inst.crochet.game_running(), time.monotonic() + 2
            if jeu != self.joue:
                self.entendre(f'Jeu ouvert, {jeu}' if jeu else 'Jeu fermé')
            self.joue = jeu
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
        self.c.itemconfig(self.detail, text=self.tr(nom))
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
        if quoi == 'installer' and self.poses == N:
            self.balayer([N, 0, N, 0, N, N, N], 90)
        else:
            self.balayer([])
        self.ecrire()

    # the window

    def ecrire(self):
        """The two lines of text and the buttons, from what is known."""
        n, detail, couleur, temoin, tr = self.poses, '', GRIS, False, self.tr
        if self.occupe and (self.occupe != 'etat' or not self.jeu):
            titre = {'etat': 'Recherche du jeu', 'installer': 'Installation', 'desinstaller': 'Désinstallation', 'telecharger': 'Téléchargement'}[self.occupe]
            boutons = []
        elif not self.jeu:
            titre, detail, boutons = 'Jeu introuvable', 'Assetto Corsa EVO n’est pas dans tes jeux Steam.', []
        elif not self.fichiers:
            titre, boutons = 'Jeu illisible', []
        elif not n and self.fichiers == 'absents':
            titre, detail, boutons = 'Pas installé', tr('{} voitures').format(N - 1), [('Installer', 'clair')]
        elif n == N and self.fichiers == 'à jour' and not self.nouvelle:
            titre, boutons = 'Installé', [None, ('Désinstaller', 'sombre')]
            vivant = self.pc and self.pc.is_alive()
            detail = 'EVO-CarPlay PC en marche' if vivant else 'EVO-CarPlay PC déjà ouvert dans une autre fenêtre' if self.ailleurs else 'EVO-CarPlay PC arrêté'
            temoin = vivant
        else:
            titre, boutons = 'À mettre à jour', [('Mettre à jour', 'clair'), ('Désinstaller', 'sombre')]
            detail = (tr('{} écrans à reposer' if N - n > 1 else '{} écran à reposer').format(N - n) if n < N
                      else tr('Version {} disponible').format(self.nouvelle[0]) if self.nouvelle else 'Nouvelle version prête')
        if self.erreur:
            detail, couleur, temoin = self.erreur, AMBRE, False
        if self.retrait:
            detail, couleur, temoin = 'Tout retirer du jeu ?', IVOIRE, False
            boutons = [None, ('Oui, tout retirer', 'rouge')]
        p, place = self.d.px, 0
        for b, item, dit in zip(self.boutons, self.places, boutons + [None] * 2):
            if dit:
                b.montrer(tr(dit[0]), dit[1])
                self.c.coords(item, p(741 - 196 * place), p(347))
                place += 1
            self.c.itemconfig(item, state='normal' if dit else 'hidden')
        self.c.itemconfig(self.titre, text=tr(titre))
        self.c.itemconfig(self.lien, text=tr('Journal'))
        self.c.itemconfig(self.detail, text=tr(detail), fill=couleur, width=p(LARGEUR - 48 - 196 * place - 16))
        self.c.coords(self.detail, p(48 if temoin else 28), p(389))
        self.c.itemconfig(self.temoin, state='normal' if temoin else 'hidden')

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

    def musique(self):
        """The song on the window's screen, as on the car's."""
        s = chanson(inst.ECP)
        if s.get('radio'):  # a station: no cover, no end
            nom, texte = radio.STATIONS[s['radio']['id']][0], s['radio']['title']
            s = {'title': texte or nom, 'artist': nom if texte else 'Radio', 'art': '', 'playing': s['radio']['playing']}
        cle = s.get('title') and (s['title'], s['artist'], s['art'])
        c, d, p = self.c, self.d, self.d.px
        if cle != self.cle:
            self.cle = cle
            for nom in ('titre', 'artiste'):
                c.itemconfig(self.textes[nom][0], text=self.couper(s[{'titre': 'title', 'artiste': 'artist'}[nom]], self.polices[nom]) if cle else '')
            photo = cle and (pochette(inst.ECP, s['art']) or d.sans_pochette())
            self.fondre(d.tableau(d.musique(photo), photo) if cle else d.tableau(d.accueil()), .35)
        fin = s.get('dur') or 0
        pos = min(fin, s['pos'] + (time.time() - s['at'] / 1000 if s['playing'] else 0)) if fin else 0
        mmss = lambda v: f'{int(v) // 60}:{int(v) % 60:02d}'
        c.itemconfig(self.textes['passe'][0], text=mmss(pos) if fin else '')
        c.itemconfig(self.textes['reste'][0], text='-' + mmss(fin - pos) if fin else '')
        if fin:
            w, h = self.barre.size
            im = Image.new('RGBA', (w, h), '#ffffff')
            im.putalpha(ImageChops.multiply(self.barre, Image.new('L', (w, h), 60)))
            im.paste('#ffffff', (0, 0, round(w * pos / fin), h), self.barre.crop((0, 0, round(w * pos / fin), h)))
            self.photo_jauge = ImageTk.PhotoImage(im)
        c.itemconfig(self.jauge, image=self.photo_jauge if fin else '')

    def couper(self, texte, police):
        large = self.d.px(398)
        if police.measure(texte) <= large:
            return texte
        while police.measure(texte + '…') > large:
            texte = texte[:-1]
        return texte.rstrip() + '…'

    fondu = None

    def fondre(self, vers, duree):
        """Fades the window's picture to that one, the screen's texts with it."""
        if self.fondu:
            self.root.after_cancel(self.fondu)
        de, t0 = self.image, time.monotonic()

        def pas():
            t = min(1, (time.monotonic() - t0) / duree)
            self.image = Image.blend(de, vers, t)
            self.fond.paste(self.image)
            for item, couleur in self.textes.values():
                self.c.itemconfig(item, fill=melange('#0b0d14', couleur, t))
            self.fondu = self.root.after(15, pas) if t < 1 else None
        pas()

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
