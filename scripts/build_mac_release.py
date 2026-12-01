"""Package the physical game, Apple silicon Python and a complete offline wheelhouse."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from packaging.tags import compatible_tags, cpython_tags, mac_platforms
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
MAC = ROOT / "release/macos"
CACHE = ROOT / ".cache/mac-build/downloads"
OUTPUT = ROOT / "release/ASTROBOT-Mac.zip"
PYTHON_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/20260211/"
              "cpython-3.12.12%2B20260211-aarch64-apple-darwin-install_only_stripped.tar.gz")
PYTHON_SHA = "22625deaf5757e7c266cf1a096c9151a06b598b1e14632a2ec9993d58ec5fe84"
GAME_FILES = """
astrobot_play.py astrobot.py astro_cards.py background_music.py game.py planet_readings.py planets.py
reachy_output.py scoreboard.py sound_effects.py study.py voice_library.py kids.html player.html
orbital.css flight-kit.css flight-score.js interface-text.js projector-glass.js
""".split()


def sha(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def download(name, url, digest):
    dest = CACHE / name
    if dest.exists() and sha(dest) == digest:
        return dest
    with NamedTemporaryFile(dir=CACHE, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        with urlopen(url, timeout=120) as source, tmp.open("wb") as out:
            shutil.copyfileobj(source, out)
        if sha(tmp) != digest:
            raise ValueError(f"Checksum mismatch for {name}")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def wheel(requirement, rank):
    name, version = requirement.split("==")
    with urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as resp:
        files = json.load(resp)["urls"]
    candidates = []
    for f in files:
        if f["filename"].endswith(".whl"):
            tags = parse_wheel_filename(f["filename"])[3]
            matches = [rank[t] for t in tags if t in rank]
            if matches:
                candidates.append((min(matches), f["filename"], f))
    if not candidates:
        raise ValueError(f"No compatible Apple silicon wheel for {requirement}")
    _, filename, f = min(candidates)
    return download(filename, f["url"], f["digests"]["sha256"])


def game_files():
    assets = ROOT / "assets"
    yield from (ROOT / name for name in GAME_FILES)
    yield assets / "planets/catalog.sqlite3"
    for ext in ("glb", "webp"):
        yield from sorted((assets / "planets").glob(f"*.{ext}"))
    for folder in ("sfx", "music", "viewer"):
        yield from sorted(p for p in (assets / folder).iterdir() if p.is_file())
    manifest = assets / "voice/manifest.json"
    yield manifest
    clips = json.loads(manifest.read_text(encoding="utf-8"))["lines"]
    yield from (manifest.parent / name for name in sorted({clip["file"] for clip in clips}))


def add(archive, source, relative, executable=False):
    info = ZipInfo(f"ASTROBOT/{relative}")
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    info.compress_type = ZIP_STORED if source.suffix in {".whl", ".gz", ".ogg"} else ZIP_DEFLATED
    with source.open("rb") as src, archive.open(info, "w") as dst:
        shutil.copyfileobj(src, dst)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    platforms = list(mac_platforms((15, 0), "arm64"))
    tags = [*cpython_tags((3, 12), ["cp312"], platforms), *compatible_tags((3, 12), "cp312", platforms)]
    rank = {tag: i for i, tag in enumerate(dict.fromkeys(tags))}
    lock = MAC / "requirements-arm64.txt"
    with ThreadPoolExecutor(max_workers=8) as pool:
        wheels = list(pool.map(lambda req: wheel(req, rank), lock.read_text().splitlines()))
    python = download("python-arm64.tar.gz", PYTHON_URL, PYTHON_SHA)
    tmp = OUTPUT.with_suffix(".zip.tmp")
    try:
        with ZipFile(tmp, "w") as archive:
            add(archive, MAC / "Start ASTROBOT.command", "Start ASTROBOT.command", executable=True)
            add(archive, MAC / "Start Here.txt", "Start Here.txt")
            add(archive, ROOT / "card-jpegs/ASTROBOT Five Cards.pdf", "ASTROBOT Five Cards.pdf")
            add(archive, python, "runtime/" + python.name)
            add(archive, lock, "runtime/requirements.txt")
            for path in wheels:
                add(archive, path, "runtime/wheels/" + path.name)
            for path in game_files():
                add(archive, path, "game/" + path.relative_to(ROOT).as_posix())
        with ZipFile(tmp) as archive:
            if bad := archive.testzip():
                raise ValueError(f"Damaged archive entry: {bad}")
        tmp.replace(OUTPUT)
    finally:
        tmp.unlink(missing_ok=True)
    digest = sha(OUTPUT)
    OUTPUT.with_suffix(".zip.sha256").write_text(f"{digest}  {OUTPUT.name}\n", encoding="ascii")
    print(f"{OUTPUT} ({len(wheels)} native or compatible wheels, SHA-256 {digest})")


if __name__ == "__main__":
    main()
