"""A program of ours started as a child of the game: who captures the game's sound (Discord's screen share, OBS) gets its children's with it,
the direct ones only. Windows lets one name another parent for the program it starts; nothing is written in the game. The two talk through
pipes, as with subprocess, but such a child is handed nothing: it comes and takes its ends itself (rejoindre)."""
import _winapi
import ctypes
import msvcrt
import os
import struct
import subprocess
import sys
from ctypes import byref, wintypes


class Enfant:
    """What ecp_pc uses of subprocess.Popen, which can't do this: stdin, stdout, poll and wait. commande gets three more arguments, for
    rejoindre. OSError when that parent won't have it."""

    def __init__(self, commande, parent):
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.UpdateProcThreadAttribute.argtypes = (ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t,
                                                ctypes.c_void_p, ctypes.c_void_p)
        parent = subprocess.Handle(_winapi.OpenProcess(0x80, False, parent))  # PROCESS_CREATE_PROCESS and nothing more
        taille = ctypes.c_size_t()
        k.InitializeProcThreadAttributeList(None, 1, 0, byref(taille))
        liste, nom = ctypes.create_string_buffer(taille.value), wintypes.HANDLE(parent)
        if not (k.InitializeProcThreadAttributeList(liste, 1, 0, byref(taille)) and
                k.UpdateProcThreadAttribute(liste, 0, 0x20000, byref(nom), 8, None, None)):  # PROC_THREAD_ATTRIBUTE_PARENT_PROCESS
            raise ctypes.WinError(ctypes.get_last_error())
        (lit, ordres), (voix, dit) = os.pipe(), os.pipe()
        self.siens = [lit, dit]  # its ends, open here until it is over: it takes a copy when it is up
        self.stdin, self.stdout = open(ordres, 'w', encoding='utf-8'), open(voix, encoding='utf-8')
        ligne = subprocess.list2cmdline([*commande, str(os.getpid()), *(str(msvcrt.get_osfhandle(f)) for f in self.siens)])
        depart = struct.pack('<I100xQ', 112, ctypes.addressof(liste))  # STARTUPINFOEXW: its size, and that list
        fiche = ctypes.create_string_buffer(24)  # PROCESS_INFORMATION
        if not k.CreateProcessW(None, ctypes.create_unicode_buffer(ligne), None, None, False, 0x80000 | subprocess.CREATE_NO_WINDOW,
                                None, None, depart, fiche):
            erreur = ctypes.WinError(ctypes.get_last_error())
            self.lacher()
            raise erreur
        processus, fil, self.pid, _ = struct.unpack('<QQII', fiche)
        _winapi.CloseHandle(fil)
        self.processus = subprocess.Handle(processus)

    def lacher(self):
        while self.siens:
            os.close(self.siens.pop())

    def poll(self):
        code = _winapi.GetExitCodeProcess(self.processus)
        if code == _winapi.STILL_ACTIVE:
            return None
        self.lacher()  # who listens to it reads the end
        return code

    def wait(self, s):
        """It runs on this program's own files (EVO-CarPlay.exe unpacks itself once for both), so it must not outlive it: past s seconds it
        is cut short."""
        if _winapi.WaitForSingleObject(self.processus, int(s * 1000)):
            _winapi.TerminateProcess(self.processus, 1)
            _winapi.WaitForSingleObject(self.processus, 1000)
        return self.poll()


def rejoindre(app, *poignees):
    """In that child: takes its standard input and output from the program that started it. Its parent, the game: a handle to wait on."""
    app, moi = _winapi.OpenProcess(_winapi.PROCESS_DUP_HANDLE, False, app), _winapi.GetCurrentProcess()
    lit, dit = (msvcrt.open_osfhandle(_winapi.DuplicateHandle(app, p, moi, 0, False, _winapi.DUPLICATE_SAME_ACCESS), 0) for p in poignees)
    sys.stdin, sys.stdout = open(lit, encoding='utf-8'), open(dit, 'w', encoding='utf-8')
    return _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, os.getppid())
