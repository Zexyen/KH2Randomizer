"""Reads original game files and installs mods with Keyhole, so the game doesn't have to be extracted."""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from io import BytesIO
from pathlib import Path, PurePath
from typing import Optional, Union
from zipfile import ZipFile

from Class.exceptions import GeneratorException
from Class.openkhmod import ModAsset
from Module import appconfig, platformutils
from Module.resources import resource_path


def tool() -> Optional[str]:
    """Path of the keyhole command: the one next to the generator, or else an installed one."""
    bundled = resource_path("keyhole.exe" if platformutils.is_windows() else "keyhole")
    return bundled if os.path.isfile(bundled) else shutil.which("keyhole")


@lru_cache
def _archive_index(archives: Path, game: str) -> frozenset[bytes]:
    """The files in a game's archives. A .hed file has a 32-byte entry for each, starting with the MD5 of its path."""
    hashes = set()
    for hed in archives.glob("*.hed"):
        if hed.stem.split("_")[0].lower() == game:
            data = hed.read_bytes()
            hashes.update(data[i:i + 16] for i in range(0, len(data), 32))
    return frozenset(hashes)


def _owner(file: PurePath) -> PurePath:
    """HD assets are stored with the file they belong to: remastered/obj/A.mdlx/-0.dds comes with obj/A.mdlx."""
    if file.parts[0] != "remastered":
        return file
    parts = file.parts[1:]
    end = next((index for index, part in enumerate(parts) if "." in part), len(parts))
    return PurePath(*parts[:end + 1])


def _cache_folder() -> Path:
    return Path("cache/originals").absolute()


class GameFiles:
    """
    A game's original files, laid out like an OpenKH extraction. Uses that extraction if there is one, and otherwise
    has Keyhole copy single files out of the game's archives as they are needed.
    """

    def __init__(self, game: str):
        super().__init__()
        self.game = game
        self.extracted = appconfig.extracted_game_path(game)
        self.game_folder = appconfig.game_folder()
        self.archived: frozenset[bytes] = frozenset()
        if self.game_folder is not None and tool() is not None:
            self.archived = _archive_index(self.game_folder / "Image" / "dt", game)

    def available(self) -> bool:
        return self.extracted is not None or len(self.archived) > 0

    def root(self) -> Path:
        """The folder that files returned by get() are in."""
        return self.extracted if self.extracted is not None else _cache_folder() / self.game

    def locate(self, file: Union[str, PurePath]) -> Optional[Path]:
        """Where a file is, or where get() is going to put it. None if the game doesn't have it."""
        if self.extracted is not None and (self.extracted / file).is_file():
            return self.extracted / file
        if hashlib.md5(_owner(PurePath(file)).as_posix().encode()).digest() in self.archived:
            return _cache_folder() / self.game / file
        return None

    def get(self, file: Union[str, PurePath]) -> Optional[Path]:
        """Returns the path of a file, copying it out of the archives if needed. None if the game doesn't have it."""
        path = self.locate(file)
        if path is None or path.is_file():
            return path
        self._copy_from_archives(_owner(PurePath(file)))
        return path if path.is_file() else None

    def _copy_from_archives(self, file: PurePath):
        cache = _cache_folder()
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            result = subprocess.run(
                [tool(), "get", str(self.game_folder), self.game, temp, file.as_posix()],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                creationflags=platformutils.no_window_flags(),
            )
            if result.returncode != 0:
                raise GeneratorException(f"Keyhole could not read {file} from the game: {result.stderr.strip()}")

            # Generation can be cancelled at any point, so only complete files are moved into the cache, and the file
            # itself goes last: if it is there, so are its HD assets.
            copied = [path for path in Path(temp).rglob("*") if path.is_file()]
            for path in sorted(copied, key=lambda p: p == Path(temp) / file):
                target = cache / self.game / path.relative_to(temp)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(path, target)


def fetch(path: Path) -> bool:
    """Makes sure that a path from GameFiles.locate() exists. Returns False if the game doesn't have it after all."""
    if path.is_file():
        return True
    game, *file = path.relative_to(_cache_folder()).parts
    return GameFiles(game).get(PurePath(*file)) is not None


def mods_folder() -> Optional[Path]:
    """The folder Keyhole loads mods from, or None if Keyhole isn't set up in the game folder."""
    game_folder = appconfig.game_folder()
    if game_folder is None:
        return None
    dll = game_folder / "dinput8.dll"
    # Other mods use this DLL name too
    if dll.is_file() and b"keyhole.log" in dll.read_bytes():
        return game_folder / "mods"
    return None


def with_local_hd_sources(assets: list[ModAsset]) -> list[ModAsset]:
    """
    Keyhole skips assets that use one of the game's own HD images as their source, so point those at a copy instead.
    Mods that OpenKH is going to build are left alone, since they'd stop working on other computers.
    """
    game_files = GameFiles("kh2")
    if game_files.extracted is not None and mods_folder() is None:
        return assets
    for asset in assets:
        for source in asset.sources():
            if source.get("type") == "internal":
                local_file = game_files.get(source["name"])
                if local_file is not None:
                    source["name"] = str(local_file)
                    del source["type"]
    return assets


def install(mod_zip: BytesIO, name: str) -> Path:
    """Installs a generated mod for Keyhole, replacing the previous one with the same name. Returns its folder."""
    mods = mods_folder()
    if mods is None:
        raise GeneratorException("Keyhole is not set up in the game folder.")
    mods.mkdir(exist_ok=True)

    # Keyhole ignores names starting with a dot, so it never sees half a mod
    new = mods / f".{name}"
    if new.exists():
        shutil.rmtree(new)
    with ZipFile(mod_zip) as opened_zip:
        opened_zip.extractall(new)

    # The name can have a number in front to order it, and an underscore if it's turned off
    previous = sorted(path for path in mods.iterdir() if re.fullmatch(rf"_*(\d+\W+)?{re.escape(name)}", path.name))
    # Keeping the name keeps its place in the mod order
    target = mods / (previous[0].name.lstrip("_") if previous else name)
    for path in previous:
        if path.is_symlink():
            path.unlink()
        else:
            shutil.rmtree(path)
    return new.rename(target)
