"""The steering wheel on the driver's screen, for those who play with a gamepad. The game smooths the wheel it draws in every car but the
player's own, which shows the controls as they are: right with a real wheel, but a stick goes from stop to stop in 20 ms, and the drawn
wheel jumps with it. regler sends the player's car the smoothed way too, in the running game's memory. Only the drawing goes through there
(the wheel, the hands, the brake pedal as it comes back up): the driving reads its own values. The game's files are not touched, and it is
gone when the game closes."""
import ctypes
import functools
import mmap
import os
import re
import struct
from ctypes import wintypes

JEU = 'AssettoCorsaEVO.exe'
# the game's code that hands a car's wheel over to the drawing. The places in its structures (..) may move from one update to the next.
PASSAGE = re.compile(
    rb'\x80\xbe..\0\0\0'                      # is this the player's car?
    rb'\xc5\xfa\x10\x86..\0\0'                # the wheel's angle: its stop...
    rb'\xc5\xfa\x59\x9e..\0\0'                # ...times the steering
    rb'(?P<saut>[\x74\xeb])\x12'              # another car goes 18 bytes on (74: je). eb, jmp: they all do
    rb'\xc5\xfa\x11\x9f..\0\0'                # the player's: drawn as it is...
    rb'\xc5\xfa\x10\x96..\0\0\xeb\x75'        # ...the brake too, and done
    rb'\xc5\xfa\x10\x86..\0\0\xc5\xfa\x5c\xcb'  # the others': how far the last angle drawn is from this one...
    rb'\xc5\xf2\x59(?P<reste>\x96..\0\0|\x15....)'  # ...times what is left of it at each step: the car's own .95, or a constant's address
    rb'\xc5\xea\x58\xdb', re.S)               # ...is added back
RESTES = .93, .95, .97, .98, .99  # the settings: at 333 steps a second, 0.09, 0.13, 0.22, 0.33 and 0.66 s from 10 to 90 % of the way


class Module(ctypes.Structure):
    _fields_ = [('taille', wintypes.DWORD), ('id', wintypes.DWORD), ('pid', wintypes.DWORD), ('n', wintypes.DWORD), ('m', wintypes.DWORD),
                ('place', ctypes.c_void_p), ('long', wintypes.DWORD), ('h', wintypes.HMODULE), ('nom', wintypes.WCHAR * 256), ('chemin', wintypes.WCHAR * 260)]


def windows():
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    h, p, n = wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t
    k.CreateToolhelp32Snapshot.restype = k.OpenProcess.restype = h
    k.Module32FirstW.argtypes = k.Module32NextW.argtypes = h, ctypes.POINTER(Module)
    k.OpenProcess.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
    k.ReadProcessMemory.argtypes = k.WriteProcessMemory.argtypes = h, p, p, n, p
    k.VirtualProtectEx.argtypes = h, p, n, wintypes.DWORD, p
    k.FlushInstructionCache.argtypes = h, p, n
    k.CloseHandle.argtypes = h,
    return k


def module(k, pid):
    """(where the game's program is in its memory, its file)"""
    liste, m = k.CreateToolhelp32Snapshot(0x8, pid), Module(ctypes.sizeof(Module))  # 0x8: its modules
    try:
        ok = k.Module32FirstW(liste, m)
        while ok and m.nom.lower() != JEU.lower():
            ok = k.Module32NextW(liste, m)
    finally:
        k.CloseHandle(liste)
    if not ok:
        raise OSError('jeu inaccessible')  # closed, starting, or run by an administrator
    return m.place, m.chemin


@functools.lru_cache(1)
def passage(fichier, _):
    """In that program: (where the passage starts, its bytes, for each of RESTES the ones that smooth the player's car too). _: its date, for an update to be seen."""
    with open(fichier, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        pe, = struct.unpack_from('<I', m, 0x3c)
        n, options = struct.unpack_from('<H12xH', m, pe + 6)
        sections = {}
        for i in range(n):
            nom, _, place, long, debut = struct.unpack_from('<8s4I', m, pe + 24 + options + 40 * i)
            sections[nom.rstrip(b'\0')] = place, debut, debut + long
        place, debut, fin = sections[b'.text']
        trouves = list(PASSAGE.finditer(m, debut, fin))
        if len(trouves) != 1:
            raise LookupError('version du jeu inconnue')
        t = trouves[0]
        ici, avant, apres = t.start() - debut + place, t[0], {}
        saut, i = t.start('saut') - t.start(), t.start('reste') - t.start()
        place, debut, fin = sections[b'.rdata']
        for reste in RESTES:  # a number the program already holds
            p = m.find(struct.pack('<f', reste), debut, fin)
            while p >= 0 and p % 4:
                p = m.find(struct.pack('<f', reste), p + 1, fin)
            if p < 0:
                raise LookupError('version du jeu inconnue')
            octets = bytearray(avant)
            octets[saut] = 0xeb
            octets[i:i + 5] = b'\x15' + struct.pack('<i', p - debut + place - (ici + i + 5))
            apres[reste] = bytes(octets)
    return ici, avant, apres


def regler(pid, reste):
    """Smooths the player's drawn wheel in the running game, by one of RESTES, or puts the game's own way back (None). LookupError: a version of the game where that
    code is not to be found; OSError: a game that can't be reached. Nothing is written in either case."""
    k = windows()
    base, fichier = module(k, pid)
    ici, avant, apres = passage(fichier, os.stat(fichier).st_mtime_ns)
    ici, veut = base + ici, apres[reste] if reste else avant
    jeu = k.OpenProcess(0x838, False, pid)  # its memory to change (8), read (10) and write (20), and to hold it (800)
    if not jeu:
        raise OSError('jeu inaccessible')
    try:
        def lire():
            b = ctypes.create_string_buffer(len(avant))
            if not k.ReadProcessMemory(jeu, ici, b, len(b), None):
                raise OSError('mémoire du jeu illisible')
            return b.raw
        trouve = lire()
        if trouve == veut:
            return
        if not PASSAGE.fullmatch(trouve):
            raise LookupError('version du jeu inconnue')
        # held for the time of it, under a millisecond: no thread may run a line that is half written
        ntdll, droits = ctypes.windll.ntdll, wintypes.DWORD()
        ntdll.NtSuspendProcess.argtypes = ntdll.NtResumeProcess.argtypes = wintypes.HANDLE,
        ntdll.NtSuspendProcess(jeu)
        try:
            if k.VirtualProtectEx(jeu, ici, len(veut), 0x40, ctypes.byref(droits)):
                k.WriteProcessMemory(jeu, ici, veut, len(veut), None)
                k.FlushInstructionCache(jeu, ici, len(veut))
                k.VirtualProtectEx(jeu, ici, len(veut), droits, ctypes.byref(droits))
        finally:
            ntdll.NtResumeProcess(jeu)
        if lire() != veut:
            raise OSError('mémoire du jeu protégée')
    finally:
        k.CloseHandle(jeu)
