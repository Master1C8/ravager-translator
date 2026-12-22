"""Native game selection and lifetime for the local translation companion."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import io
import os
import pickle
import re
import shutil
import sqlite3
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import threading
import zlib

from service import create_server

TITLE = "Ravager Translator"
RESOURCES = Path(__file__).resolve().parent
ADDON = "vnrevival_ravager_live.rpy"
GAME_VERSION = "7.0.0a"


def windows_file():
    class OpenFile(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("owner", wintypes.HWND), ("instance", wintypes.HINSTANCE),
            ("filter", wintypes.LPCWSTR), ("custom", wintypes.LPWSTR), ("custom_max", wintypes.DWORD),
            ("filter_index", wintypes.DWORD), ("file", wintypes.LPWSTR), ("file_max", wintypes.DWORD),
            ("file_title", wintypes.LPWSTR), ("file_title_max", wintypes.DWORD),
            ("initial_dir", wintypes.LPCWSTR), ("title", wintypes.LPCWSTR), ("flags", wintypes.DWORD),
            ("file_offset", wintypes.WORD), ("extension_offset", wintypes.WORD),
            ("extension", wintypes.LPCWSTR), ("custom_data", wintypes.LPARAM),
            ("hook", ctypes.c_void_p), ("template", wintypes.LPCWSTR), ("reserved", ctypes.c_void_p),
            ("reserved_size", wintypes.DWORD), ("flags_ex", wintypes.DWORD),
        ]

    buffer = ctypes.create_unicode_buffer(32768)
    info = OpenFile(
        size=ctypes.sizeof(OpenFile), file=ctypes.cast(buffer, wintypes.LPWSTR), file_max=len(buffer),
        filter="Ravager executable\0*.exe\0\0",
        title="Select Ravager.exe", flags=0x1000 | 0x0800 | 0x0008,
    )
    return Path(buffer.value) if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(info)) else None


def pick_game():
    if sys.platform == "win32":
        return windows_file()
    result = subprocess.run(
        ["/usr/bin/osascript", "-e",
         'POSIX path of (choose file of type {"com.apple.application-bundle"} '
         'with prompt "Select the original Ravager app")'],
        capture_output=True, text=True,
    )
    return Path(result.stdout.strip()) if result.returncode == 0 else None


def show_error(message):
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x10)
    else:
        subprocess.run(
            ["/usr/bin/osascript", "-e", "on run argv", "-e",
             'display alert "Ravager Translator" message (item 1 of argv) as critical',
             "-e", "end run", message], check=False
        )


def locate(selected: Path, platform: str):
    path = selected.expanduser().resolve()
    if platform == "darwin":
        try:
            with (path / "Contents/Info.plist").open("rb") as stream:
                metadata = plistlib.load(stream)
        except (OSError, ValueError, plistlib.InvalidFileException):
            raise ValueError("Select the original Ravager app.") from None
        if (metadata.get("CFBundleExecutable") != "Ravager"
                or metadata.get("CFBundleShortVersionString") != GAME_VERSION):
            raise ValueError(f"Select the original Ravager {GAME_VERSION} app.")
        executable = path / "Contents/MacOS/Ravager"
        game = path / "Contents/Resources/autorun/game"
    else:
        if path.name.casefold() not in {"ravager.exe"}:
            raise ValueError("Select Ravager.exe from the original extracted game.")
        executable = path
        game = path.parent / "game"
    version = game / "script_version.txt"
    archive = game / "Scripts.rpa"
    if (not executable.is_file() or not archive.is_file() or not version.is_file()
            or version.read_text(encoding="ascii").strip() != "(8, 5, 3)"):
        raise ValueError("The selected folder is missing original Ravager Ren'Py files.")
    if not matches_game_archive(archive):
        raise ValueError(f"Select the original Ravager {GAME_VERSION} game.")
    return executable, game


class RpaIndex(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError("Unexpected object in the game archive.")


def matches_game_archive(archive):
    # Verify the script version inside the RPA without executing an original script.
    # The same RPA layout has been inspected in the official macOS distribution.
    budget = 4 * 1024 * 1024
    try:
        with archive.open("rb") as stream:
            signature, offset_hex, key_hex = stream.readline(64).split()
            offset, key = int(offset_hex, 16), int(key_hex, 16)
            if signature != b"RPA-3.0" or not 34 <= offset < archive.stat().st_size <= offset + budget:
                return False
            stream.seek(offset)
            decoder = zlib.decompressobj()
            raw = decoder.decompress(stream.read(budget), budget)
            if not decoder.eof or decoder.unused_data:
                return False
            index = RpaIndex(io.BytesIO(raw), encoding="bytes").load()
            descriptors = index.get(b"options.rpy") or index.get("options.rpy")
            if not isinstance(descriptors, list) or len(descriptors) != 1:
                return False
            position, length, *prefix = descriptors[0]
            position, length = position ^ key, length ^ key
            header = prefix[0] if prefix else b""
            if not isinstance(header, bytes) or not 0 <= len(header) <= length <= 128_000:
                return False
            body_size = length - len(header)
            if not 34 <= position <= position + body_size <= offset:
                return False
            stream.seek(position)
            options = header + stream.read(body_size)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, EOFError,
            OverflowError, pickle.UnpicklingError, zlib.error):
        return False
    return (b"Ravager" in options
            and re.search(rb'^define config[.]version *= *"7[.]0[.]0a"\s*$', options, re.M) is not None)


def run():
    if sys.platform not in ("darwin", "win32"):
        raise ValueError("Use the macOS or Windows application.")
    data = (Path(os.environ["LOCALAPPDATA"]) if sys.platform == "win32"
            else Path.home() / "Library/Application Support") / "VN Revival" / "Ravager"
    # Isolated UI acceptance uses a separate profile, no external services and
    # an ephemeral loopback port so a player's running game is left untouched.
    offline = os.environ.get("VN_RAVAGER_OFFLINE_CHECK") == "1"
    if offline:
        data = data / "offline-check"
    data.mkdir(parents=True, exist_ok=True)
    remembered = data / "game-path.txt"
    selected = None
    if remembered.is_file() and len(sys.argv) == 1:
        try:
            selected = Path(remembered.read_text(encoding="utf-8"))
            executable, _ = locate(selected, sys.platform)
        except (ValueError, OSError):
            selected = None
    if selected is None:
        selected = pick_game()
        if selected is None:
            return
        executable, _ = locate(selected, sys.platform)
    server = create_server(RESOURCES, data, 0, offline=offline)
    with server, tempfile.TemporaryDirectory(prefix="renpy-addon-", dir=data) as temporary:
        session_dir = Path(temporary)
        addon_dir = session_dir / "game"
        addon_dir.mkdir()
        (addon_dir / ADDON).write_bytes((RESOURCES / ADDON).read_bytes())
        for face in RESOURCES.glob("vn_ravager_*.*tf"):
            shutil.copyfile(face, addon_dir / face.name)
        for asset in RESOURCES.glob("vn_ravager_*.png"):
            (addon_dir / asset.name).write_bytes(asset.read_bytes())
        temporary_path = remembered.with_suffix(".tmp")
        temporary_path.write_text(str(selected), encoding="utf-8")
        temporary_path.replace(remembered)
        earlier = os.environ.get("RENPY_SEARCHPATH")
        searchpath = str(addon_dir) + (("::" + earlier) if earlier else "")
        server.panel.cache_root = session_dir / "display-cache"
        env = dict(os.environ, RENPY_SEARCHPATH=searchpath, VN_RAVAGER_BRIDGE=server.origin + "/live/game",
                   VN_RAVAGER_TOKEN=server.auth_token, VN_RAVAGER_ENGINE=str(RESOURCES / "live.py"),
                   VN_RAVAGER_CACHE=str(server.panel.cache_root))
        if offline:
            # An acceptance launcher cannot write to the ordinary game save profile.
            env["RENPY_PATH_TO_SAVES"] = str(data / "saves")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # The game is the only UI. Providers are contacted on demand, never at launch.
            process = subprocess.Popen([str(executable)], cwd=executable.parent, env=env)
            process.wait()
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    try:
        run()
    except (ValueError, OSError, sqlite3.Error) as error:
        show_error(str(error))
