"""EVO-CarPlay, in or out of the game: what EVO-CarPlay.exe's buttons do (the game closed).
installer: the app's files (app\\ecp) go into Saved Games\\ACE\\mods\\uiresources\\ecp, then each page of PAGES gets its
hook line inside the game's content.kspkg (crochet.py), its original saved first in Saved Games\\ACE\\EVO-CarPlay.
desinstaller: each page written back as it was, then both folders removed (the touch set-up, calibrage.json, too)."""
import os
import re
import shutil
import sys
import winreg
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import crochet  # noqa: E402
from kspkg import load, read  # noqa: E402

# the tests' fake game and folders go through these two variables
ACE = Path(os.environ.get('ECP_ACE') or Path.home() / 'Saved Games' / 'ACE')
JEU = os.environ.get('ECP_JEU')
ECP = ACE / 'mods' / 'uiresources' / 'ecp'
SAUVEGARDE = ACE / 'EVO-CarPlay' / 'sauvegarde'
APP = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent)) / 'app' / 'ecp'

# the cars of ecp.js's RECTS; their centre screen's page is display_3 on the Mercedes (display_2 = the wheel's dials there)
VOITURES = {
    'ks_alfa_romeo_giulia_gtam': 'Alfa Romeo Giulia GTAm', 'ks_alfa_romeo_junior': 'Alfa Romeo Junior',
    'ks_alpine_a110_s': 'Alpine A110 S', 'ks_audi_rs_3_sportback': 'Audi RS 3', 'ks_audi_rs_6_avant': 'Audi RS 6 Avant',
    'ks_bmw_m2_coupe': 'BMW M2', 'ks_bmw_m4_csl': 'BMW M4 CSL', 'ks_bmw_m8_competition': 'BMW M8',
    'ks_chevrolet_camaro_zl1': 'Chevrolet Camaro ZL1', 'ks_hyundai_i30_n_hb': 'Hyundai i30 N',
    'ks_lamborghini_huracan_sto': 'Lamborghini Huracán STO', 'ks_lamborghini_temerario': 'Lamborghini Temerario',
    'ks_lotus_emira': 'Lotus Emira', 'ks_mercedes_amg_a45_s': 'Mercedes-AMG A 45 S', 'ks_mercedes_amg_g_63': 'Mercedes-AMG G 63',
    'ks_mercedes_amg_gt_63': 'Mercedes-AMG GT 63', 'ks_porsche_718_cayman_gt4_rs': 'Porsche 718 Cayman GT4 RS',
    'ks_porsche_992_gt3_rs': 'Porsche 911 GT3 RS', 'ks_toyota_gr86': 'Toyota GR86',
    'ks_volkswagen_golf_gti_mk8': 'Volkswagen Golf GTI', 'ks_volkswagen_golf_r_mk8': 'Volkswagen Golf R'}
PAGES = {f'content\\cars\\{c}\\displays\\display_{3 if "mercedes" in c else 2}.html': nom for c, nom in VOITURES.items()}
PAGES['uiresources\\hud.html'] = 'HUD du jeu'  # it hands the clicks and the other cars over


def trouver_jeu():
    """The game's content.kspkg in one of Steam's libraries, or None."""
    if JEU is not None:
        return Path(JEU) if Path(JEU).is_file() else None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k:
            steam = winreg.QueryValueEx(k, 'SteamPath')[0]
        vdf = (Path(steam) / 'steamapps' / 'libraryfolders.vdf').read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None
    for lib in [steam] + [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]:
        p = Path(lib) / 'steamapps' / 'common' / 'Assetto Corsa EVO' / 'content.kspkg'
        if p.is_file():
            return p
    return None


def etat(pkg):
    """(the pages hooked, the app's files: 'à jour' | 'anciens' | 'absents')."""
    f, key, table = load(str(pkg))
    try:
        posees = [p for p in PAGES if p in table and crochet.hook_for(p) in read(f, key, table[p])]
    finally:
        f.close()
    paires = [(a, ECP / a.name) for a in APP.iterdir()]
    if not any(b.exists() for a, b in paires):
        return posees, 'absents'
    return posees, 'à jour' if all(b.exists() and b.read_bytes() == a.read_bytes() for a, b in paires) else 'anciens'


def chaque(pkg, cmd, dire):
    """crochet.py on every page, dire(n, name) before each; gives back [(name, why)] for those it could not do."""
    rates, paquet = [], load(str(pkg))
    try:
        for i, (p, nom) in enumerate(PAGES.items()):
            dire(i, nom)
            try:
                crochet.run(str(pkg), p, cmd, str(SAUVEGARDE), False, paquet)
            except KeyError:  # a car the game no longer has
                if cmd == 'poser':
                    rates.append((nom, 'absente du jeu'))
            except (AssertionError, OSError, ValueError) as e:
                rates.append((nom, getattr(e, 'strerror', None) or str(e) or type(e).__name__))
    finally:
        paquet[0].close()
    return rates


def pret(check_game):
    """Once, before the first file is touched: the whole job takes under a second."""
    if check_game and crochet.game_running():
        raise RuntimeError('Ferme le jeu d’abord.')


def installer(pkg, dire, check_game=True):
    pret(check_game)
    ECP.mkdir(parents=True, exist_ok=True)
    for a in APP.iterdir():
        shutil.copyfile(a, ECP / a.name)
    return chaque(pkg, 'poser', dire)


def desinstaller(pkg, dire, check_game=True):
    pret(check_game)
    rates = chaque(pkg, 'retirer', dire)
    if not rates:  # a page not given back still needs its saved original
        shutil.rmtree(SAUVEGARDE.parent, ignore_errors=True)
    if ECP.exists():
        shutil.rmtree(ECP)
    return rates
