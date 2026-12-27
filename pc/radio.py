"""The radio of the car's screen: French stations, live. ecp_pc.py holds a Radio (what is picked, its volume, its title); the sound is played by
Windows' own MFPlay in a process of its own (main), there only while a station is on: habitacle.py can then take that sound, and it alone, through
the car. MFPlay turns its stream down, not the program in Windows' mixer: nothing stays low behind it.
Logos fetches the stations' logos from the stations themselves, on each PC: they are theirs, and none is kept in this project.

usage: radio.py   on its standard input, a line of JSON each time something changes: {"url": the stream or null, "volume": 0 to 1}; on its
standard output, a word: charge, joue, panne. Its input closed, it ends."""
import base64
import contextlib
import ctypes
import hashlib
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from ctypes import HRESULT, POINTER, byref, c_float, c_int, wintypes
from pathlib import Path

# id: (name, its logo's colour, stream). Checked on 27/12/2026; one that no longer answers is looked for in the public directory radio-browser.info
STATIONS = {
    'nrj': ('NRJ', '#e10a16', 'https://streaming.nrjaudio.fm/oumvmk8fnozc'),
    'skyrock': ('Skyrock', '#e20130', 'https://icecast.skyrock.net/s/natio_mp3_128k'),
    'fun': ('Fun Radio', '#0055fe', 'https://icecast.funradio.fr/fun-1-44-128'),
    'rtl': ('RTL', '#e3001b', 'http://icecast.rtl.fr/rtl-1-44-128'),
    'rtl2': ('RTL2', '#e30814', 'http://icecast.rtl2.fr/rtl2-1-44-128'),
    'rmc': ('RMC', '#da0034', 'https://audio.bfmtv.com/rmcradio_128.mp3'),
    'inter': ('France Inter', '#e10135', 'https://icecast.radiofrance.fr/franceinter-midfi.mp3'),
    'info': ('franceinfo', '#d99000', 'https://icecast.radiofrance.fr/franceinfo-midfi.mp3'),
    'europe1': ('Europe 1', '#185da8', 'https://europe1.lmn.fm/europe1.mp3'),
    'europe2': ('Europe 2', '#e6007e', 'https://europe2.lmn.fm/europe2.mp3'),
    'nostalgie': ('Nostalgie', '#244093', 'https://streaming.nrjaudio.fm/oug7girb92oc'),
    'cherie': ('Chérie FM', '#e50023', 'https://streaming.nrjaudio.fm/ouuku85n3nje'),
    'nova': ('Nova', '#3f3f46', 'https://novazz.ice.infomaniak.ch/novazz-128.mp3'),
    'fg': ('Radio FG', '#d4202c', 'https://radiofg.impek.com/fg'),
    'oui': ('OÜI FM', '#e63640', 'https://ouifm.ice.infomaniak.ch/ouifm-high.mp3'),
    'generations': ('Générations', '#3f3f46', 'http://generationfm.ice.infomaniak.ch/generationfm-high.mp3'),
    'mouv': ('Mouv’', '#17a35e', 'https://icecast.radiofrance.fr/mouv-midfi.mp3'),
    'swigg': ('Swigg', '#2272fe', 'https://start-adofm.ice.infomaniak.ch/start-adofm-high.mp3'),
    'fip': ('FIP', '#e1017a', 'https://icecast.radiofrance.fr/fip-midfi.mp3'),
    'm': ('M Radio', '#c32d32', 'https://mfm.ice.infomaniak.ch/mfm-128.mp3'),
    'rire': ('Rire & Chansons', '#e0a000', 'https://streaming.nrjaudio.fm/ou8o8xgk7oiu'),
    'jazz': ('Jazz Radio', '#3f3f46', 'https://jazzradio.ice.infomaniak.ch/jazzradio-high.mp3'),
    'classique': ('Radio Classique', '#c7191a', 'https://radioclassique.ice.infomaniak.ch/radioclassique-high.mp3'),
    'sud': ('Sud Radio', '#e41815', 'https://ice.creacast.com/sudradio'),
    'culture': ('France Culture', '#762c85', 'https://icecast.radiofrance.fr/franceculture-midfi.mp3'),
    'musique': ('France Musique', '#a90041', 'https://icecast.radiofrance.fr/francemusique-midfi.mp3'),
    'latina': ('Latina', '#e0a000', 'https://start-latina.ice.infomaniak.ch/start-latina-high.mp3'),
    'tropiques': ('Tropiques FM', '#e1753d', 'https://listen.radioking.com/radio/8916/stream/19088'),
    'bfm': ('BFM Business', '#1414a0', 'https://audio.bfmtv.com/bfmbusiness_128.mp3'),
}
# id: (where its logo is, the margin to leave around it, below 0 to cut some off, what to lay it on: white if not said). Looked at one by one on 27/12/2026
APPLIS = 'https://is1-ssl.mzstatic.com/image/thumb/'  # the icons of their own iPhone apps
LOGOS = {
    'nrj': ('https://www.nrj.fr/uploads/assets/nrj/icons/android-icon-192x192.png', .08),
    'skyrock': ('https://skyrock.fm/images/icon-512x512.png',),
    'fun': ('https://www.funradio.fr/android-icon-192x192.png',),
    'rtl': ('https://www.rtl.fr/android-icon-192x192.png',),
    'rtl2': ('https://www.rtl2.fr/android-icon-192x192.png',),
    'rmc': ('https://rmc.bfmtv.com/apple-icon-228x228.png',),
    'inter': ('https://commons.wikimedia.org/wiki/Special:FilePath/France_Inter_logo_2021.svg?width=512',),
    'info': ('https://www.franceinfo.fr/assets/common/images/pwa/android/android-launchericon-512-512-19c57f40.png', 0, '#414141'),
    'europe1': (APPLIS + 'Purple221/v4/31/b3/7a/31b37a87-5726-e280-d62c-0f5a5830728c/AppIcon-0-0-1x_U007emarketing-0-8-0-85-220.png/512x512bb.jpg',),
    'europe2': (APPLIS + 'Purple221/v4/f0/5d/11/f05d11d1-df17-9cf7-1f5a-847be15f57e1/AppIcon-0-0-1x_U007emarketing-0-8-0-85-220.png/512x512bb.jpg',),
    'nostalgie': ('https://www.nostalgie.fr/uploads/assets/nostalgie/icons/android-icon-192x192.png',),
    'cherie': (APPLIS + 'Purple211/v4/4c/d4/ae/4cd4ae07-6dd6-ab59-defd-d0f8087b6717/AppIcon-0-0-1x_U007epad-0-1-0-sRGB-85-220.png/512x512bb.jpg', -.05),
    'nova': (APPLIS + 'Purple221/v4/b0/b5/4e/b0b54ea1-03fd-3088-a271-b139af72924e/AppIcon-0-0-1x_U007emarketing-0-8-0-85-220.png/512x512bb.jpg',),
    'fg': (APPLIS + 'Purple211/v4/b1/b1/84/b1b1842e-a4a5-c608-2234-86de99c7501e/AppIcon-0-0-1x_U007epad-0-1-85-220.png/512x512bb.jpg',),
    'oui': (APPLIS + 'Purple221/v4/9c/f9/c6/9cf9c64e-e470-2987-c82f-1fd554ebc135/AppIcon-0-0-1x_U007epad-0-1-85-220.png/512x512bb.jpg',),
    'generations': (APPLIS + 'Purple211/v4/c4/62/81/c46281d8-2571-a8e1-0f40-4856c0161207/AppIcon-generations-0-0-1x_U007emarketing-0-11-0-85-220.png/512x512bb.jpg', .05, '#000000'),
    'mouv': ('https://charte.radiofrance.fr/images/mouv/mouv-avatar.png',),
    'swigg': ('https://www.swigg.fr/wp-content/uploads/2024/12/cropped-Swigg-1-1-192x192.png', -.12),
    'fip': ('https://commons.wikimedia.org/wiki/Special:FilePath/FIP_logo_2021.svg?width=512',),
    'm': (APPLIS + 'Purple221/v4/0e/c2/c4/0ec2c408-54a8-2f17-7a0c-7bf42d980ade/AppIcon-mradio-0-0-1x_U007emarketing-0-11-0-85-220.png/512x512bb.jpg',),
    'rire': ('https://www.rireetchansons.fr/uploads/assets/rire/icons/android-icon-192x192-20240319.png',),
    'jazz': ('https://www.jazzradio.fr/favicon-196.png', .06, '#000000'),
    'classique': (APPLIS + 'Purple211/v4/74/14/69/741469ad-c7f9-2dc1-e456-2de6d900f3ee/AppIcon-0-0-1x_U007emarketing-0-8-0-85-220.png/512x512bb.jpg',),
    'sud': (APPLIS + 'Purple221/v4/c6/d4/b0/c6d4b0c3-18e8-f285-deb5-7fad9ba11850/AppIcon-0-0-1x_U007epad-0-1-85-220.png/512x512bb.jpg',),
    'culture': ('https://commons.wikimedia.org/wiki/Special:FilePath/France_Culture_logo_2021.svg?width=512',),
    'musique': ('https://commons.wikimedia.org/wiki/Special:FilePath/France_Musique_logo_2021.svg?width=512',),
    'latina': (APPLIS + 'Purple211/v4/55/ac/e9/55ace975-6d77-5160-bc2d-5fea20f9a78e/AppIcon-0-0-1x_U007epad-0-1-85-220.png/512x512bb.jpg',),
    'tropiques': (APPLIS + 'Purple211/v4/64/7e/28/647e2812-3f89-4a0e-1c67-b6e53ea621cf/AppIcon-0-0-1x_U007epad-0-1-85-220.png/512x512bb.jpg',),
    'bfm': (APPLIS + 'Purple211/v4/8e/dc/8e/8edc8edc-7b85-f4de-f06a-b56a6a0b3982/LauncherIcon-0-0-1x_U007epad-0-1-0-sRGB-85-220.png/512x512bb.jpg', -.05),
}
ANNUAIRE = 'https://de1.api.radio-browser.info/json/stations/search?countrycode=FR&nameExact=true&hidebroken=true&codec=MP3&order=clickcount&reverse=true&limit=1'
CURL = Path(os.environ['SystemRoot'], 'System32', 'curl.exe')  # as maj.py: the exe has no ssl of its own


# ---------------------------------------------------------------- the process that plays

def main():
    sys.coinit_flags = 0  # COM without a window
    from comtypes import COMMETHOD, GUID, COMError, IUnknown

    class Place(ctypes.Structure):  # a PROPVARIANT holding a time
        _fields_ = [('genre', wintypes.WORD), ('reste', wintypes.WORD * 3), ('valeur', ctypes.c_longlong), ('fin', ctypes.c_void_p)]

    def trous(n, nom):  # methods not used here, that hold their place in the table
        return [COMMETHOD([], HRESULT, f'{nom}{i}') for i in range(n)]

    class Lecteur(IUnknown):  # IMFPMediaPlayer
        _iid_ = GUID('{A714590A-58AF-430A-85BF-44F5EC838D85}')
        _methods_ = trous(5, 'a') + [COMMETHOD([], HRESULT, 'GetPosition', (['in'], POINTER(GUID)), (['in'], POINTER(Place)))] + trous(11, 'b') + [
            COMMETHOD([], HRESULT, 'SetVolume', (['in'], c_float))] + trous(17, 'c') + [COMMETHOD([], HRESULT, 'Shutdown')]

    ouvrir = ctypes.WinDLL('mfplay').MFPCreateMediaPlayer
    ouvrir.restype = HRESULT
    ouvrir.argtypes = wintypes.LPCWSTR, wintypes.BOOL, c_int, ctypes.c_void_p, wintypes.HWND, POINTER(POINTER(Lecteur))
    ordres, lu = queue.SimpleQueue(), Place()

    def entendre():
        with contextlib.suppress(OSError, ValueError, TypeError):
            for ligne in sys.stdin:
                ordres.put(json.loads(ligne))
        ordres.put(None)

    def dire(mot):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            print(mot, flush=True)
    threading.Thread(target=entendre, daemon=True).start()
    p, voulu, url, volume, ou, bouge, rates = None, {'url': None, 'volume': 0.0}, None, None, 0, 0.0, 0
    while True:
        with contextlib.suppress(queue.Empty):
            o = ordres.get(timeout=0.1)
            while True:  # only the last one counts: one goes through the stations faster than they open
                if o is None:
                    if p:
                        p.Shutdown()
                    return
                voulu.update(o)
                o = ordres.get_nowait()
        try:
            if voulu['url'] != url:
                if p:
                    p.Shutdown()
                p, url, volume, rates = None, voulu['url'], None, 0
            if url and not p and rates < 3:
                dire('charge')
                p = POINTER(Lecteur)()
                ouvrir(url, False, 1, None, None, byref(p))  # MFP_OPTION_FREE_THREADED_CALLBACK
                p.SetVolume(voulu['volume'])
                p.a0()  # Play
                volume, ou, bouge = voulu['volume'], 0, time.monotonic()
            if not p:
                continue
            if voulu['volume'] != volume:
                volume = voulu['volume']
                p.SetVolume(volume)
            with contextlib.suppress(COMError):  # nothing yet
                p.GetPosition(byref(GUID()), byref(lu))
                if lu.valeur != ou:
                    if not ou or rates:
                        dire('joue')
                    ou, bouge, rates = lu.valeur, time.monotonic(), 0
            if time.monotonic() - bouge > 8:  # the network gave up, or the station did
                raise OSError('plus de son')
        except (OSError, COMError):
            with contextlib.suppress(COMError, ValueError):
                p.Shutdown()
            p, rates = None, rates + 1
            if rates == 3:
                dire('panne')


# ---------------------------------------------------------------- what the screen sees

def curl(*options, delai=8):
    return subprocess.Popen([CURL, '-sL', '-m', str(delai), '-A', 'radio/1.0', *options], stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)


def titre(url):
    """What the station says it plays (the StreamTitle in the stream itself): read from its first few seconds."""
    p, lu = curl('-H', 'Icy-MetaData: 1', url), b''
    try:
        while len(lu) < 100_000 and (bout := p.stdout.read(2048)):
            lu += bout
            m = re.search(rb"StreamTitle='(.*?)';", lu, re.S)
            if m:
                try:
                    return m[1].decode('utf-8')
                except UnicodeDecodeError:
                    return m[1].decode('cp1252', 'replace')
        return ''
    finally:
        p.kill()
        p.stdout.close()
        p.wait()


def propre(texte, nom):
    """That title without the station's own name in front; nothing when it says nothing: numbers, a placeholder."""
    texte = re.sub(rf'^{re.escape(nom)} *[-:|] *', '', ' '.join(texte.split()), flags=re.I)
    return texte if re.search(r'[^\W\d_]{2}', texte) and not re.search(r'now playing|unknown|no name', texte, re.I) else ''


class Radio:
    """The station picked on the screen. commande: what starts main() in a process; fichier: the last station and the volume; dire: the log."""

    def __init__(self, commande, fichier, dire):
        self.commande, self.fichier, self.dire = commande, fichier, dire
        self.id, self.joue, self.mot, self.titre, self.bas, self.p, self.url, self.verrou = None, False, '', '', False, None, None, threading.RLock()
        self.vol, self.derniere = 60, next(iter(STATIONS))
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            garde = json.loads(fichier.read_text(encoding='utf-8'))
            self.vol, self.derniere = min(100, max(0, int(garde['vol']))), garde['id'] if garde['id'] in STATIONS else self.derniere

    @staticmethod
    def liste(petits):
        """For the screen: each station's id, name, colour, and small logo if it is there."""
        return json.dumps([[i, nom, couleur, petits.get(i, '')] for i, (nom, couleur, _) in STATIONS.items()], ensure_ascii=False)

    def ordre(self, o):
        """One from the screen or the window: a station's id, toggle, next, prev, vol+, vol- or vol=60. True when a station starts."""
        with self.verrou:
            if o in ('vol+', 'vol-') or o.startswith('vol=') and o[4:].isdecimal():
                self.vol = min(100, max(0, int(o[4:]) if o[3] == '=' else self.vol + (10 if o == 'vol+' else -10)))
                self.garder()
                self.envoyer()
                return False
            if o == 'toggle' and self.joue:
                self.joue, self.mot, self.titre = False, '', ''
                self.envoyer()
                return False
            tous = list(STATIONS)
            if o in ('next', 'prev'):
                o = tous[(tous.index(self.id or self.derniere) + (1 if o == 'next' else -1)) % len(tous)]
            elif o == 'toggle':
                o = self.id or self.derniere
            if o not in STATIONS:
                return False
            self.id = self.derniere = o
            self.joue, self.mot, self.titre, self.url = True, 'charge', '', STATIONS[o][2]
            self.garder()
            self.dire(f'Radio : {STATIONS[o][0]}')
            self.envoyer()
            return True

    def garder(self):
        with contextlib.suppress(OSError):
            self.fichier.write_text(json.dumps({'id': self.derniere, 'vol': self.vol}), encoding='utf-8')

    def envoyer(self):
        """To the process, started if need be: the stream, and how loud. bas: the car plays it instead, a hundredfold (habitacle.BAS)."""
        if self.joue and (not self.p or self.p.poll() is not None):
            self.p = subprocess.Popen(self.commande, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8',
                                      creationflags=subprocess.CREATE_NO_WINDOW)
            threading.Thread(target=self.suivre, args=(self.p,), daemon=True).start()
        if self.p:
            with contextlib.suppress(OSError, ValueError):
                self.p.stdin.write(json.dumps({'url': self.url if self.joue else None, 'volume': (self.vol / 100) ** 2 * (0.01 if self.bas else 1)}) + '\n')
                self.p.stdin.flush()

    def baisser(self, bas):
        with self.verrou:
            if bas != self.bas:
                self.bas = bas
                self.envoyer()

    def suivre(self, p):
        """What the process says; and while it plays, the title every 15 s."""
        def titres():
            url = None
            while p.poll() is None:
                if self.mot == 'joue' and self.p is p:
                    url, nom = self.url, STATIONS[self.id][0]
                    with contextlib.suppress(OSError):
                        t = propre(titre(url), nom)
                        if self.url == url and self.joue:
                            self.titre = t
                fin = time.monotonic() + 15
                while time.monotonic() < fin and p.poll() is None and (self.url == url or self.mot != 'joue'):
                    time.sleep(0.3)
        threading.Thread(target=titres, daemon=True).start()
        for ligne in p.stdout:
            with self.verrou:
                if self.p is not p or not self.joue:
                    continue
                self.mot = ligne.strip()
                if self.mot != 'charge':
                    self.dire(f'Radio : {STATIONS[self.id][0]}, {self.mot}')
                if self.mot == 'panne' and self.url == STATIONS[self.id][2]:
                    threading.Thread(target=self.chercher, args=(self.id,), daemon=True).start()

    def chercher(self, i):
        """That station moved: the directory's address for it, once."""
        with contextlib.suppress(OSError, ValueError, LookupError):
            c = curl('-G', '--data-urlencode', f'name={STATIONS[i][0]}', ANNUAIRE)
            url = json.loads(c.communicate()[0])[0]['url_resolved']
            with self.verrou:
                if self.id == i and self.joue and self.mot == 'panne' and url != self.url:
                    self.dire(f'Radio : {STATIONS[i][0]}, autre adresse')
                    self.url, self.mot = url, 'charge'
                    self.envoyer()

    def pid(self):
        """The process whose sound it is, from one station to the next; None when none is on."""
        return self.p.pid if self.joue and self.p and self.p.poll() is None else None

    def etat(self):
        """For m-<n>.json; None when no station is on."""
        if not self.id:
            return None
        return {'id': self.id, 'title': self.titre, 'playing': self.joue and self.mot != 'panne', 'live': self.mot == 'joue', 'down': self.mot == 'panne', 'vol': self.vol}

    def arreter(self):
        """Something else plays, or the game is closed: no station is on any more."""
        with self.verrou:
            p, self.p, self.id, self.joue, self.mot, self.titre = self.p, None, None, False, '', ''
        if p:
            with contextlib.suppress(OSError):
                p.stdin.close()
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:  # it runs on this program's files: never after it
                p.kill()


# ---------------------------------------------------------------- the logos

def carre(octets, marge=0, fond='#ffffff', n=384):
    """That picture as a full square of n pixels, its own empty edges left out."""
    from PIL import Image  # here: the process that plays has no use for it
    im = Image.open(io.BytesIO(octets)).convert('RGBA')
    im = im.crop(im.getchannel('A').getbbox())
    k = n * (1 - 2 * marge) / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    toile = Image.new('RGB', (n, n), fond)
    toile.paste(im, ((n - im.width) // 2, (n - im.height) // 2), im)
    return toile


class Logos:
    """The stations' logos, as square pictures in that folder: each is fetched once, and again if its line in LOGOS changes."""

    def __init__(self, dossier, dire=print):
        self.dossier, self.dire = dossier, dire
        self.petits = {}  # id: its logo, small, as a data: URL; a new dict each time some have come

    def chemin(self, i):
        return self.dossier / f'{i}-{hashlib.sha1(repr(LOGOS.get(i)).encode()).hexdigest()[:8]}.jpg'

    def url(self, i, cote):
        """It as a data: URL of that size, '' while it is not there."""
        from PIL import Image
        try:
            with Image.open(self.chemin(i)) as im:
                tampon = io.BytesIO()
                im.resize((cote, cote), Image.LANCZOS).save(tampon, 'JPEG', quality=90, subsampling=0)
        except OSError:
            return ''
        return 'data:image/jpeg;base64,' + base64.b64encode(tampon.getvalue()).decode('ascii')

    def prendre(self, i):
        lieu, *reste = LOGOS[i]
        try:
            octets = curl('--max-filesize', '3000000', '--', lieu, delai=12).communicate()[0]
            tampon, sien = self.dossier / f'{i}.tmp', self.chemin(i)
            carre(octets, *reste).save(tampon, 'JPEG', quality=92, subsampling=0)
            os.replace(tampon, sien)
        except Exception as e:  # whatever that address sends: its letter stays, and it is tried again at the next start
            self.dire(f'Logo de {STATIONS[i][0]} : {type(e).__name__}')

    def chercher(self, arret):
        """Shows those that are there, then fetches the others, four at a time."""
        def tour():
            self.petits = {i: u for i in LOGOS if (u := self.url(i, 96))}
        tour()
        manquent = [i for i in LOGOS if i not in self.petits]
        if not manquent:
            return
        n = len(manquent)

        def travailler():
            with contextlib.suppress(IndexError):  # none left
                while not arret.is_set():
                    self.prendre(manquent.pop(0))
        with contextlib.suppress(OSError):
            self.dossier.mkdir(exist_ok=True)
            fils = [threading.Thread(target=travailler, daemon=True) for _ in range(4)]
            for f in fils:
                f.start()
            for f in fils:
                f.join()
            siens = {self.chemin(i) for i in LOGOS}
            for f in self.dossier.iterdir():  # those of an older list
                if f not in siens:
                    f.unlink()
            tour()
            self.dire(f'Logos des radios : {len(self.petits)} sur {len(LOGOS)}, {n} à prendre')


if __name__ == '__main__':
    main()
