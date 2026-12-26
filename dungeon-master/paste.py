"""Asks for a pasted key without showing it.

Python's own getpass shows nothing at all, takes Ctrl+V in some Windows windows as a
character instead of a paste, and leaves any extra lines behind to answer the next question.
"""

import getpass
import os
import subprocess
import time

try:
    import msvcrt
except ImportError:  # not Windows
    msvcrt = None

CTRL_C, CTRL_V, BACKSPACE = "\x03", "\x16", "\b"
SPECIAL_KEYS = ("\x00", "\xe0")  # arrows and the like, which come as two characters
MORE_SECONDS = 0.3  # a paste's lines arrive together, and a person's keys don't


def ask(question):
    """Everything pasted before Enter, plus any further lines that came with it."""
    if not msvcrt:
        return getpass.getpass(question).strip()
    print(question, end="", flush=True)
    text = ""
    while True:
        key = msvcrt.getwch()
        if key in SPECIAL_KEYS:
            msvcrt.getwch()
        elif key == CTRL_C:
            raise KeyboardInterrupt
        elif key == BACKSPACE:
            if text:
                text = text[:-1]
                print("\b \b", end="", flush=True)
        elif key in "\r\n":
            text += "\n"
            if not more_is_coming():
                print()
                return text.strip()
        else:
            added = clipboard() if key == CTRL_V else key
            text += added
            print("*" * len(added), end="", flush=True)


def more_is_coming():
    end = time.monotonic() + MORE_SECONDS
    while time.monotonic() < end:
        if msvcrt.kbhit():
            return True
        time.sleep(0.01)
    return False


def clipboard():
    # Without a setting that a newer PowerShell can leave behind and that breaks this one.
    environment = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    done = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                          capture_output=True, text=True, errors="replace", env=environment)
    return done.stdout.strip()
