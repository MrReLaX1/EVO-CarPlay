"""The player's volume, for ecp_pc.py: Spotify's own slider, moved in its window through Windows' accessibility service (the
window may be minimized); for Apple Music its level in Windows' mixer.
To be imported in the thread that uses it and in no other: comtypes starts COM there, and in the player's thread that froze the
player's calls for good (3.0, 26/12: the same song shown for minutes, no order getting through)."""
import ctypes
import sys
from ctypes import POINTER, c_double, c_int, wintypes

sys.coinit_flags = 0  # read by comtypes: the kind of thread that accessibility service asks for
import psutil  # noqa: E402
from comtypes import COMMETHOD, GUID, HRESULT, CoCreateInstance, IUnknown  # noqa: E402
from comtypes.automation import VARIANT  # noqa: E402
from pycaw.pycaw import AudioUtilities  # noqa: E402

# the program each player's sound comes out of, in Windows' mixer
PROGRAMMES = {'Apple Music': ('amplibraryagent.exe', 'applemusic.exe')}
CURSEUR, TYPE, VALEUR = 50015, 30003, 10003  # a slider; the property that says so; the pattern that reads and moves it
DESCENDANTS = 4


# UI Automation, only what is used here: the methods have to stand at their place in each table, the others are holes
def trous(n, nom='trou'):
    return [COMMETHOD([], HRESULT, f'{nom}{i}') for i in range(n)]


def donne(type_, *entrees):
    return *((['in'], t, f'e{i}') for i, t in enumerate(entrees)), (['out', 'retval'], POINTER(type_), 'r')


class Condition(IUnknown):
    _iid_ = GUID('{352ffba8-0973-437c-a61f-f64cafd81df9}')
    _methods_ = []


class Element(IUnknown):
    _iid_ = GUID('{d22108aa-8ac5-49a5-837b-37bbb3d7591e}')


class Elements(IUnknown):
    _iid_ = GUID('{14314595-b4bc-4055-95f2-58f2e42c9855}')
    _methods_ = [COMMETHOD(['propget'], HRESULT, 'Length', *donne(c_int)), COMMETHOD([], HRESULT, 'GetElement', *donne(POINTER(Element), c_int))]


Element._methods_ = trous(3) + [COMMETHOD([], HRESULT, 'FindAll', *donne(POINTER(Elements), c_int, POINTER(Condition)))] + trous(9, 'autre') + [
    COMMETHOD([], HRESULT, 'GetCurrentPattern', *donne(POINTER(IUnknown), c_int))]


class Curseur(IUnknown):
    _iid_ = GUID('{59213f4f-7346-49e5-b120-80555987a148}')
    _methods_ = [COMMETHOD([], HRESULT, 'SetValue', (['in'], c_double, 'v')), COMMETHOD(['propget'], HRESULT, 'CurrentValue', *donne(c_double))] + trous(1) + [
        COMMETHOD(['propget'], HRESULT, 'CurrentMaximum', *donne(c_double)), COMMETHOD(['propget'], HRESULT, 'CurrentMinimum', *donne(c_double))]


class Automation(IUnknown):
    _iid_ = GUID('{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}')
    _methods_ = trous(3) + [COMMETHOD([], HRESULT, 'ElementFromHandle', *donne(POINTER(Element), wintypes.HWND))] + trous(16, 'autre') + [
        COMMETHOD([], HRESULT, 'CreatePropertyCondition', *donne(POINTER(Condition), c_int, VARIANT))]


def fenetres(programme):
    """That program's windows drawn by Chromium, as Spotify's is, hidden ones too."""
    u, trouvees = ctypes.WinDLL('user32'), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def voir(h, _):
        classe, pid = ctypes.create_unicode_buffer(64), wintypes.DWORD()
        if u.GetClassNameW(h, classe, 64) and classe.value.startswith('Chrome_WidgetWin'):
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            try:
                if psutil.Process(pid.value).name().lower() == programme:
                    trouvees.append(h)
            except psutil.Error:  # just closed, or not ours to look at
                pass
        return True

    u.EnumWindows(voir, 0)
    return trouvees


def curseur(programme='spotify.exe'):
    """Spotify's volume slider: the one that goes from 0 to 1 (its name depends on the language), or None."""
    a = CoCreateInstance(GUID('{ff48dba4-60ef-4201-aa87-54103eef594e}'), interface=Automation)
    c = a.CreatePropertyCondition(TYPE, VARIANT(CURSEUR))
    for h in fenetres(programme):
        trouves = a.ElementFromHandle(h).FindAll(DESCENDANTS, c)
        for i in range(trouves.Length):
            p = trouves.GetElement(i).GetCurrentPattern(VALEUR)
            r = p and p.QueryInterface(Curseur)
            if r and (r.CurrentMinimum, r.CurrentMaximum) == (0, 1):
                return r
    return None


def trouver(joueur):
    """(read, move) for that player's volume, from 0 to 1; None when it can't be reached for now."""
    if joueur == 'Spotify':
        r = curseur()
        return r and (lambda: r.CurrentValue, r.SetValue)
    v = [s.SimpleAudioVolume for s in AudioUtilities.GetAllSessions() if s.Process and s.Process.name().lower() in PROGRAMMES[joueur]]
    return v and (v[0].GetMasterVolume, lambda x: [k.SetMasterVolume(x, None) for k in v]) or None
