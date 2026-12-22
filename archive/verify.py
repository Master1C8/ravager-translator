"""Verify the exact archives retained for Ravager project recovery."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile


def sha256(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(folder):
    source = Path(__file__).resolve().parent
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    frames = json.loads((source / "screenshot-index.json").read_text(encoding="utf-8"))["images"]
    for asset in manifest["assets"]:
        path = folder / asset["name"]
        with path.open("rb") as stream:
            if path.stat().st_size != asset["bytes"] or sha256(stream) != asset["sha256"]:
                raise ValueError(f"Wrong size or SHA-256 for {path.name}")
        with ZipFile(path) as archive:
            if asset["role"] == "final-gallery-originals":
                expected = {frame["path"]: frame["sha256"] for frame in frames}
                files = [item.filename for item in archive.infolist() if not item.is_dir()]
                if len(files) != len(expected) or set(files) != set(expected):
                    raise ValueError("The screenshot archive differs from the capture index")
                for name, digest in expected.items():
                    with archive.open(name) as stream:
                        if sha256(stream) != digest:
                            raise ValueError(f"Wrong screenshot bytes for {name}")
            else:
                platform = asset["role"].removeprefix("published-")
                provenance = json.loads(archive.read("vnrevival-release.json"))
                expected = {
                    "schemaVersion": 1,
                    "gameSlug": "ravager",
                    "platform": platform,
                    "version": manifest["artifactVersion"],
                    "repositoryUrl": "https://github.com/" + manifest["repository"],
                    "sourceCommit": manifest["buildSourceCommit"],
                    "sourceTreeClean": True,
                }
                if provenance != expected or archive.testzip() is not None:
                    raise ValueError(f"Invalid platform archive or provenance for {path.name}")
        print(f"{path.name} verified ({asset['bytes']:,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    verify(parser.parse_args().folder)
