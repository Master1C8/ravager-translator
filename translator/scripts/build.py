"""Build local review archives from the pinned CoC2 source and game adapter."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import urllib.request
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "vendor/coc2"
BUILD = ROOT / ".build"
OUT = ROOT / "dist"
VERSION = (ROOT / "VERSION").read_text().strip()
NAME = "Ravager Translator"
REPOSITORY = "https://github.com/Master1C8/ravager-translator"
MAC_PYTHON_TAG = "20261215"
MAC_PYTHON = {
    "arm64": ("aarch64", "608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255"),
    "x86_64": ("x86_64", "c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995"),
}
PYTHON_ZIP = "python-3.11.9-embed-amd64.zip"
PYTHON_HASH = "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b"
CJK = {
    "zh": ("SimplifiedChinese", "sc", "2c76254f6fc379fddfce0a7e84fb5385bb135d3e399294f6eeb6680d0365b74b"),
    "zh-TW": ("TraditionalChinese", "tc", "dce08bd4fd91aa8aa76ed8fea4b694c2dfb8550f67871e326843212ddbeb88b4"),
    "ja": ("Japanese", "jp", "68a3fc98800b2a27b371f2fb79991daf3633bd89309d4ffaa6946fd587f375b5"),
    "ko": ("Korean", "kr", "6bcb2a0703aa137e874fc2dffa85f6c21ba9a67fa329e81b8c801663af7e992a"),
}


def package_fonts(destination):
    cache = BUILD / "noto-cjk"
    cache.mkdir(exist_ok=True)
    files = {locale: (face + ".otf",
                      "https://raw.githubusercontent.com/notofonts/noto-cjk/Sans2.004/"
                      f"Sans/OTF/{region}/NotoSansCJK{face}-Regular.otf", digest)
             for locale, (region, face, digest) in CJK.items()}
    for locale, family, digest in [
        ("th", "Thai", "5a1c559bb539583c8a1fd99d1c5b9491e5e14478c9cd2bd0970d5c3096cc9ef8"),
        ("hi", "Devanagari", "14ec4af41f27482216d1c2229f417ff9b1425e1babb014e57d1d40d03229853e"),
    ]:
        url = ("https://raw.githubusercontent.com/google/fonts/main/ofl/"
               f"notosans{family.lower()}/NotoSans{family}%5Bwdth,wght%5D.ttf")
        files[locale] = (family.lower() + ".ttf", url, digest)
    for locale, (name, url, digest) in files.items():
        path = cache / name
        if not path.exists():
            with urllib.request.urlopen(url, timeout=120) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unexpected download for {locale}")
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Invalid cached font for {locale}")
        shutil.copyfile(path, destination / f"vn_ravager_{locale}{path.suffix}")


def run(*args, cwd=ROOT):
    subprocess.run([str(arg) for arg in args], check=True, cwd=cwd)


def catalog():
    # Reuse CoC2's UI strings and language mapping without a JS engine on the player's machine.
    return json.loads(subprocess.check_output(["node", "-e", """
        const core = require("./translation-core.js");
        require("./interface-presets.js");
        const languages = require("./languages.json");
        const google = Object.fromEntries(languages.map(([code]) =>
            [code, core.providerLanguageCode("google", code)]));
        console.log(JSON.stringify({languages, google, labels: globalThis.VNRevivalInterfacePresets}));
    """], cwd=BASE))


def resources(destination: Path, platform):
    destination.mkdir(parents=True, exist_ok=True)
    from name_font import build_font
    build_font(destination / "vn_ravager_names.ttf")
    package_fonts(destination)
    shutil.copy2(ROOT / "vendor/noto/OFL.txt", destination)
    shutil.copytree(ROOT / "glossary", destination / "glossary")
    shutil.copy2(ROOT / "USER-GUIDE.html", destination)
    source = json.loads((destination / "glossary/source.json").read_text(encoding="utf-8"))
    layers = json.loads((destination / "glossary/translations.json").read_text(encoding="utf-8"))
    expected_ids = [entry["id"] for entry in source["entries"]]
    if (source["sourceLocale"] != "en" or len(expected_ids) != 146
            or set(layers) != {code for code, _, _ in catalog()["languages"] if code != "en"}
            or any(list(layer) != expected_ids for layer in layers.values())):
        raise ValueError("The bundled glossary does not match the approved locale catalog.")
    for name in ("panel", "button", "hover", "select", "input", "on", "off"):
        shutil.copy2(BUILD / f"vn_ravager_{name}.png", destination)
    for part in ("local_service.py", "openai-compatible.json", "LICENSE"):
        shutil.copy2(BASE / part, destination)
    for part in ("start.py", "service.py", "panel.py"):
        shutil.copy2(ROOT / "launcher" / part, destination)
    for part in ("live.py", "vnrevival_ravager_live.rpy"):
        shutil.copy2(ROOT / "engine" / part, destination)
    (destination / "controls.json").write_text(json.dumps(catalog(), ensure_ascii=False), encoding="utf-8")
    # Apply the game-specific agreement rules to the offline bundled prompt as well.
    sys.path[:0] = [str(ROOT / "launcher"), str(ROOT / "engine"), str(BASE)]
    from service import AGREEMENT
    bundled = destination / "openai-compatible.json"
    config = json.loads(bundled.read_text(encoding="utf-8"))
    config["defaultSystemPrompt"] += "\n" + AGREEMENT
    config["promptVersion"] += "-ravager1"
    bundled.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    run(sys.executable, ROOT / "scripts/check_discord.py", BASE / "panel-view.js",
        destination / "vnrevival_ravager_live.rpy", destination / "local_service.py",
        destination / "panel.py", destination / "controls.json")


def windows_icon(png: Path, stage: Path):
    image = stage / "icon256.png"
    run("sips", "-z", "256", "256", png, "--out", image)
    payload = image.read_bytes()
    icon = struct.pack("<HHHBBBBHHII", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(payload), 22)
    (stage / "app.ico").write_bytes(icon + payload)
    (stage / "app.rc").write_text('1 ICON "app.ico"\n', encoding="ascii")
    run("x86_64-w64-mingw32-windres", "app.rc", "-O", "coff", "-o", "app.o", cwd=stage)


def verified_input(filename, url, digest):
    path = BUILD / filename
    if not path.exists():
        temporary = path.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=120) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        with temporary.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected download checksum for {filename}")
        temporary.replace(path)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Unexpected cached checksum for {filename}")
    return path


def mac_runtime(destination):
    for arch, (target, digest) in MAC_PYTHON.items():
        name = f"cpython-3.12.16+{MAC_PYTHON_TAG}-{target}-apple-darwin-install_only_stripped.tar.gz"
        url = f"https://github.com/astral-sh/python-build-standalone/releases/download/{MAC_PYTHON_TAG}/{name}"
        archive = verified_input(name, url, digest)
        stage = destination / arch
        stage.mkdir(parents=True)
        with tarfile.open(archive, "r:gz") as package:
            package.extractall(stage, filter="data")
        runtime = stage / "python"
        # Keep the interpreter, standard library, native modules, and licenses.
        # Headers, man pages and bundled package installation tools are unused.
        for relative in ("include", "share", "lib/pkgconfig", "lib/python3.12/test",
                         "lib/python3.12/ensurepip", "lib/python3.12/idlelib",
                         "lib/python3.12/tkinter", "lib/python3.12/site-packages"):
            path = runtime / relative
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
        for path in sorted(runtime.rglob("__pycache__"), reverse=True):
            if path.is_dir():
                shutil.rmtree(path)
        if not (runtime / "bin/python3.12").is_file():
            raise ValueError(f"Missing bundled macOS runtime for {arch}")


def mac():
    stage = BUILD / "macOS"
    app = stage / (NAME + ".app")
    files = app / "Contents"
    (files / "MacOS").mkdir(parents=True)
    resources(files / "Resources", "macOS")
    mac_runtime(files / "Resources" / "python")
    shutil.copy2(ROOT / "launcher/macos.sh", files / "MacOS/launch")
    (files / "MacOS/launch").chmod(0o755)
    iconset = BUILD / "Ravager.iconset"
    iconset.mkdir(exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            suffix = "@2x" if scale == 2 else ""
            run("sips", "-z", size * scale, size * scale, BUILD / "icon.png", "--out",
                iconset / f"icon_{size}x{size}{suffix}.png")
    run("iconutil", "-c", "icns", iconset, "-o", files / "Resources/AppIcon.icns")
    (files / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleExecutable": "launch", "CFBundleIdentifier": "com.vnrevival.ravager.translator",
        "CFBundleDisplayName": NAME, "CFBundleName": NAME, "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION, "CFBundleIconFile": "AppIcon",
    }))
    run("codesign", "--force", "--deep", "--sign", "-", app)
    run("codesign", "--verify", "--deep", "--strict", app)
    shutil.copy2(ROOT / "USER-GUIDE.html", stage)
    return stage


def windows():
    stage = BUILD / "Windows"
    resources(stage / "resources", "Windows")
    archive = BUILD / PYTHON_ZIP
    if not archive.exists():
        temporary = archive.with_suffix(".part")
        with urllib.request.urlopen("https://www.python.org/ftp/python/3.11.9/" + PYTHON_ZIP, timeout=60) as response:
            temporary.write_bytes(response.read())
        temporary.replace(archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != PYTHON_HASH:
        raise ValueError("The Windows Python distribution checksum differs from the pinned official archive.")
    python = stage / "resources/python"
    with ZipFile(archive) as bundle:
        bundle.extractall(python)
    # Keep the embeddable Python isolated while allowing app modules beside it.
    config = python / "python311._pth"
    config.write_text(config.read_text().rstrip() + "\n..\n", encoding="ascii")
    work = BUILD / "windows-icon"
    work.mkdir(exist_ok=True)
    windows_icon(BUILD / "icon.png", work)
    run("x86_64-w64-mingw32-gcc", "-Os", "-s", "-Wall", "-Wextra", "-Werror", "-municode", "-mwindows",
        ROOT / "launcher/windows.c", work / "app.o", "-lshell32", "-o", stage / (NAME + ".exe"))
    shutil.copy2(ROOT / "USER-GUIDE.html", stage)
    return stage


def source_revision():
    checkout = ROOT.parent
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=checkout, text=True).strip()
    revision = git("rev-parse", "HEAD")
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError("Package from a clean canonical main checkout.")
    if git("remote", "get-url", "origin").removesuffix(".git") != REPOSITORY:
        raise ValueError("The Ravager source repository does not match this recipe.")
    remote = git("ls-remote", "origin", "refs/heads/main")
    if remote != f"{revision}\trefs/heads/main":
        raise ValueError("Push canonical main before packaging Ravager.")
    return revision


def write_archive(output, stage, platform, revision):
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(stage.rglob("*")):
            relative = path.relative_to(stage)
            if path.is_symlink():
                item = ZipInfo(relative.as_posix())
                item.create_system = 3
                item.external_attr = 0o120777 << 16
                archive.writestr(item, str(path.readlink()))
            elif path.is_file():
                archive.write(path, relative)
        archive.writestr("vnrevival-release.json", json.dumps({
            "schemaVersion": 1, "gameSlug": "ravager", "platform": platform,
            "version": VERSION, "repositoryUrl": REPOSITORY,
            "sourceCommit": revision, "sourceTreeClean": True,
        }, indent=2) + "\n")


def main():
    revision = source_revision()
    BUILD.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    run("swift", ROOT / "scripts/Icon.swift", BUILD / "icon.png", ROOT / "game.json")
    for platform, build in (("macOS", mac), ("Windows", windows)):
        stage = BUILD / platform
        if stage.exists():
            shutil.rmtree(stage)
        stage = build()
        filename = OUT / f"Ravager-Translator-{VERSION}-{platform}.zip"
        tmp = filename.with_suffix(".part")
        write_archive(tmp, stage, platform.lower(), revision)
        if tmp.stat().st_size > 100_000_000:
            raise ValueError(f"Oversized {platform} package")
        with ZipFile(tmp) as archive:
            if archive.testzip() is not None:
                raise ValueError(f"Invalid {platform} archive")
        tmp.replace(filename)
        print(f"{filename.name}  {filename.stat().st_size} bytes  {hashlib.sha256(filename.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
