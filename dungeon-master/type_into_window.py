"""For the tests: types into another program's Windows console.

    python type_into_window.py <process id> <text>
"""

import ctypes
import sys
import time
from ctypes import wintypes


class Key(ctypes.Structure):
    _fields_ = [("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("virtual_key", wintypes.WORD),
                ("scan_code", wintypes.WORD), ("character", wintypes.WCHAR), ("state", wintypes.DWORD)]


class Record(ctypes.Structure):
    _fields_ = [("type", wintypes.WORD), ("key", Key)]


kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.restype = wintypes.HANDLE
kernel.WriteConsoleInputW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(Record), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]

time.sleep(2)  # lets the program start and ask its question
if not kernel.AttachConsole(int(sys.argv[1])):
    raise ctypes.WinError(ctypes.get_last_error())
READ_WRITE, SHARE, OPEN_EXISTING = 0xC0000000, 3, 3
console = kernel.CreateFileW("CONIN$", READ_WRITE, SHARE, None, OPEN_EXISTING, 0, None)
records = (Record * len(sys.argv[2]))(*(Record(1, Key(True, 1, 0, 0, letter, 0)) for letter in sys.argv[2]))
if not kernel.WriteConsoleInputW(console, records, len(records), ctypes.byref(wintypes.DWORD())):
    raise ctypes.WinError(ctypes.get_last_error())
