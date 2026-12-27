"""Runs the dungeon master with no window, and lets Start.bat and Stop.bat talk to it.

The running program holds one port on this computer. That stops a second copy, and
the same port answers "status" and "stop". Nothing else is ever looked for or stopped.
"""

import ctypes
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT = int(os.environ.get("PORTLAND_DM_PORT") or 47653)
HELLO = "portland-dm "  # so another program on the port is never mistaken for this one
SECONDS_TO_FINISH = 10


class AlreadyRunning(Exception):
    pass


class Lock:
    """Held by whichever copy is running, or by setup."""

    def __init__(self, port=PORT):
        self.socket = socket.socket()
        if os.name != "nt":  # Windows already lets a port be used again straight away
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.socket.bind(("127.0.0.1", port))
            self.socket.listen()
        except OSError:
            self.socket.close()
            raise AlreadyRunning from None
        self.stopping = threading.Event()
        self.status = "Starting."

    def answer(self, stopped=lambda: os._exit(0)):
        """Answer Start.bat and Stop.bat from now on.

        Asked to stop, the main loop gets a moment to finish. A scene being written can take
        minutes, so after that it just ends: the game is saved, and the round is still open.
        """
        def serve():
            while True:
                try:
                    caller, _ = self.socket.accept()
                except OSError:
                    return
                with caller:
                    try:
                        caller.settimeout(5)
                        asked = caller.recv(20)
                        caller.sendall((HELLO + self.status).encode("utf-8"))
                    except OSError:
                        continue
                if asked == b"stop":
                    self.stopping.set()
                    time.sleep(SECONDS_TO_FINISH)
                    stopped()
                    return

        threading.Thread(target=serve, daemon=True).start()

    def release(self):
        self.socket.close()


def ask(question, port=PORT):
    """The running copy's answer, or None if none is running."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=5) as running:
            running.sendall(question.encode("ascii"))
            heard = b""
            while True:
                part = running.recv(1000)
                if not part:
                    break
                heard += part
    except OSError:
        return None
    text = heard.decode("utf-8", errors="replace")
    return text[len(HELLO):] if text.startswith(HELLO) else None


def stop(port=PORT):
    """Stop the running copy, if there is one. Returns whether there was."""
    if ask("stop", port) is None:
        return False
    end = time.monotonic() + SECONDS_TO_FINISH + 5
    while time.monotonic() < end:
        time.sleep(0.2)
        try:
            Lock(port).release()
            return True
        except AlreadyRunning:
            pass
    return True


def python_without_a_window():
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet) if quiet.exists() else sys.executable


def launch(script):
    """Start the program on its own, so closing this window doesn't close it."""
    alone = (
        {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt" else {"start_new_session": True}
    )
    subprocess.Popen(
        [python_without_a_window(), str(script), "background"], cwd=Path(script).parent,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **alone)


def show_message(text):
    """A small Windows message, for when the program has to stop and has no window to say why."""
    if os.name == "nt":
        warning, in_front = 0x30, 0x10000 | 0x40000
        ctypes.windll.user32.MessageBoxW(None, text, "Portland Dungeon Master", warning | in_front)
