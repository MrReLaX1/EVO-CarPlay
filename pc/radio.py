"""The radio of the car's screen: French stations, live. ecp_pc.py holds a Radio (what is picked, its volume, its title); the sound is played by
Windows' own MFPlay in a process of its own (main), there only while a station is on: habitacle.py can then take that sound, and it alone, through
the car. MFPlay turns its stream down, not the program in Windows' mixer: nothing stays low behind it.

usage: radio.py   on its standard input, a line of JSON each time something changes: {"url": the stream or null, "volume": 0 to 1}; on its
standard output, a word: charge, joue, panne. Its input closed, it ends."""
import contextlib
import ctypes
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

# id: (name, colour, stream). Checked on 27/12/2026; one that no longer answers is looked for in the public directory radio-browser.info
STATIONS = {
    'nrj': ('NRJ', '#e4002b', 'https://streaming.nrjaudio.fm/oumvmk8fnozc'),
    'skyrock': ('Skyrock', '#475569', 'https://icecast.skyrock.net/s/natio_mp3_128k'),
    'fun': ('Fun Radio', '#7b2ff7', 'https://icecast.funradio.fr/fun-1-44-128'),
    'rtl': ('RTL', '#d90429', 'http://icecast.rtl.fr/rtl-1-44-128'),
    'rtl2': ('RTL2', '#0077b6', 'http://icecast.rtl2.fr/rtl2-1-44-128'),
    'rmc': ('RMC', '#1d4ed8', 'https://audio.bfmtv.com/rmcradio_128.mp3'),
    'inter': ('France Inter', '#c1121f', 'https://icecast.radiofrance.fr/franceinter-midfi.mp3'),
    'info': ('franceinfo', '#d99000', 'https://icecast.radiofrance.fr/franceinfo-midfi.mp3'),
    'europe1': ('Europe 1', '#2563eb', 'https://europe1.lmn.fm/europe1.mp3'),
    'europe2': ('Europe 2', '#db2777', 'https://europe2.lmn.fm/europe2.mp3'),
    'nostalgie': ('Nostalgie', '#b45309', 'https://streaming.nrjaudio.fm/oug7girb92oc'),
    'cherie': ('Chérie FM', '#ec4899', 'https://streaming.nrjaudio.fm/ouuku85n3nje'),
    'nova': ('Nova', '#0f766e', 'https://novazz.ice.infomaniak.ch/novazz-128.mp3'),
    'fg': ('Radio FG', '#be185d', 'https://radiofg.impek.com/fg'),
    'oui': ('OÜI FM', '#b91c1c', 'https://ouifm.ice.infomaniak.ch/ouifm-high.mp3'),
    'generations': ('Générations', '#a16207', 'http://generationfm.ice.infomaniak.ch/generationfm-high.mp3'),
    'mouv': ('Mouv’', '#4d7c0f', 'https://icecast.radiofrance.fr/mouv-midfi.mp3'),
    'swigg': ('Swigg', '#6d28d9', 'https://start-adofm.ice.infomaniak.ch/start-adofm-high.mp3'),
    'fip': ('FIP', '#c026d3', 'https://icecast.radiofrance.fr/fip-midfi.mp3'),
    'm': ('M Radio', '#0369a1', 'https://mfm.ice.infomaniak.ch/mfm-128.mp3'),
    'rire': ('Rire & Chansons', '#ea580c', 'https://streaming.nrjaudio.fm/ou8o8xgk7oiu'),
    'jazz': ('Jazz Radio', '#7c2d12', 'https://jazzradio.ice.infomaniak.ch/jazzradio-high.mp3'),
    'classique': ('Radio Classique', '#4b5563', 'https://radioclassique.ice.infomaniak.ch/radioclassique-high.mp3'),
    'sud': ('Sud Radio', '#b45309', 'https://ice.creacast.com/sudradio'),
    'culture': ('France Culture', '#6b21a8', 'https://icecast.radiofrance.fr/franceculture-midfi.mp3'),
    'musique': ('France Musique', '#9d174d', 'https://icecast.radiofrance.fr/francemusique-midfi.mp3'),
    'latina': ('Latina', '#dc2626', 'https://start-latina.ice.infomaniak.ch/start-latina-high.mp3'),
    'tropiques': ('Tropiques FM', '#15803d', 'https://listen.radioking.com/radio/8916/stream/19088'),
    'bfm': ('BFM Business', '#1e40af', 'https://audio.bfmtv.com/bfmbusiness_128.mp3'),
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
        self.liste = json.dumps([[i, nom, couleur] for i, (nom, couleur, _) in STATIONS.items()], ensure_ascii=False)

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


if __name__ == '__main__':
    main()
