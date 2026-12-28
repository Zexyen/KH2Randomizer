import hashlib
import subprocess
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from Class.exceptions import GeneratorException
from Class.openkhmod import ModAsset
from Module import appconfig, keyhole

MODEL = "obj/A.mdlx"
TEXTURE = "remastered/obj/A.mdlx/-0.dds"


@pytest.fixture
def game(monkeypatch, tmp_path):
    """A game folder whose KH2 archives have one model, and a stand-in for the keyhole command."""
    archives = tmp_path / "game" / "Image" / "dt"
    archives.mkdir(parents=True)
    (archives / "kh2_first.hed").write_bytes(hashlib.md5(MODEL.encode()).digest() + bytes(16))

    def fake_run(command, **_):
        _, _, _, _, out, file = command
        for name in (file, f"remastered/{file}/-0.dds"):
            path = Path(out, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(keyhole, "tool", lambda: "keyhole")
    monkeypatch.setattr(subprocess, "run", fake_run)
    appconfig.write_game_folder(str(tmp_path / "game"))
    return tmp_path / "game"


def _set_up_keyhole(game: Path) -> Path:
    (game / "dinput8.dll").write_bytes(b"MZ keyhole.log")
    (game / "mods").mkdir()
    return game / "mods"


def _zip(text: str) -> BytesIO:
    data = BytesIO()
    with ZipFile(data, "w") as opened_zip:
        opened_zip.writestr("mod.yml", text)
    return data


def test_reads_files_out_of_the_archives(game):
    files = keyhole.GameFiles("kh2")

    assert files.available()
    assert not files.locate(TEXTURE).exists()
    assert files.get(TEXTURE).read_text() == TEXTURE
    assert files.get(MODEL) == files.root() / MODEL
    assert files.get("obj/B.mdlx") is None
    assert files.get("remastered/obj/A.mdlx/-1.dds") is None
    assert not keyhole.GameFiles("kh1").available()


def test_fetch_copies_a_located_file(game):
    path = keyhole.GameFiles("kh2").locate(MODEL)

    assert keyhole.fetch(path)
    assert path.read_text() == MODEL


def test_prefers_extracted_files(game, monkeypatch, tmp_path):
    extracted = tmp_path / "data" / "kh2"
    (extracted / "obj").mkdir(parents=True)
    (extracted / MODEL).write_text("extracted")
    monkeypatch.setattr(appconfig, "extracted_game_path", lambda _: extracted)

    assert keyhole.GameFiles("kh2").get(MODEL).read_text() == "extracted"


def test_reports_what_keyhole_says(game, monkeypatch):
    failed = subprocess.CompletedProcess([], 1, stdout="", stderr="disk full")
    monkeypatch.setattr(subprocess, "run", lambda *_, **__: failed)

    with pytest.raises(GeneratorException, match="disk full"):
        keyhole.GameFiles("kh2").get(MODEL)


def test_internal_hd_sources_become_files(game):
    asset = ModAsset.make_copy_asset(["remastered/obj/B.mdlx/-0.dds"], TEXTURE, internal=True)

    keyhole.with_local_hd_sources([asset])

    source, = asset.sources()
    assert "type" not in source
    assert Path(source["name"]).read_text() == TEXTURE


def test_install_adds_a_mod(game):
    mods = _set_up_keyhole(game)

    assert keyhole.install(_zip("new"), "randoseed") == mods / "randoseed"
    assert [path.name for path in mods.iterdir()] == ["randoseed"]


def test_install_replaces_the_previous_one_in_place(game):
    mods = _set_up_keyhole(game)
    for name in ("18-randoseed", "_randoseed", "other-randoseed"):
        (mods / name).mkdir()
        (mods / name / "old.txt").write_text("old")

    installed = keyhole.install(_zip("new"), "randoseed")

    assert installed == mods / "18-randoseed"
    assert [path.name for path in installed.iterdir()] == ["mod.yml"]
    assert sorted(path.name for path in mods.iterdir()) == ["18-randoseed", "other-randoseed"]


def test_mods_folder_needs_keyholes_own_dll(game):
    (game / "dinput8.dll").write_bytes(b"MZ something else")

    assert keyhole.mods_folder() is None
