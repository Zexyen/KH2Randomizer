from pathlib import Path
from types import SimpleNamespace

from UI.GithubInfo import releaseInfo


def _release(assets):
    return {
        "body": "notes",
        "prerelease": False,
        "draft": False,
        "tag_name": "v9.0.0",
        "assets": assets,
    }


def _asset(name, url="https://example.invalid/download"):
    return {"name": name, "browser_download_url": url, "updated_at": "now"}


def test_linux_release_selects_only_exact_appimage(monkeypatch):
    monkeypatch.setattr(releaseInfo.platformutils, "is_windows", lambda: False)
    info = releaseInfo.GithubReleaseInfo(_release([
        _asset("other.AppImage", "wrong"),
        _asset(releaseInfo.LINUX_ASSET_NAME, "correct"),
    ]))

    assert info.download_link == "correct"


def test_duplicate_platform_assets_are_rejected(monkeypatch):
    monkeypatch.setattr(releaseInfo.platformutils, "is_windows", lambda: False)
    info = releaseInfo.GithubReleaseInfo(_release([
        _asset(releaseInfo.LINUX_ASSET_NAME, "first"),
        _asset(releaseInfo.LINUX_ASSET_NAME, "second"),
    ]))

    assert info.download_link is None


class _Progress:
    def __init__(self, *args, **kwargs):
        self.closed = False

    def start(self):
        pass

    def set_progress(self, value):
        pass

    def close(self):
        self.closed = True


class _Response:
    headers = {"Content-Length": "10"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield b"short"


def test_truncated_download_does_not_replace_target(monkeypatch, tmp_path):
    target = tmp_path / releaseInfo.LINUX_ASSET_NAME
    target.write_bytes(b"original")
    monkeypatch.setattr(releaseInfo, "update_install_target", lambda: target)
    monkeypatch.setattr(releaseInfo, "ProgressPanel", _Progress)
    monkeypatch.setattr(releaseInfo, "show_alert", lambda message: None)
    monkeypatch.setattr(releaseInfo.requests, "get", lambda *args, **kwargs: _Response())
    monkeypatch.setattr(releaseInfo.platformutils, "is_windows", lambda: False)
    info = releaseInfo.GithubReleaseInfo(_release([_asset(releaseInfo.LINUX_ASSET_NAME)]))

    assert info.download_release() is False
    assert target.read_bytes() == b"original"
    assert not Path(str(target) + ".tmp").exists()


def test_updates_come_from_the_fork_and_skip_invalid_tags(monkeypatch):
    urls = []
    asset = _asset(releaseInfo.LINUX_ASSET_NAME)
    releases = [{**_release([asset]), "tag_name": tag} for tag in ("3.3.1-QT_Fix", "9.0.0", "1.0.0")]

    def get(url, **kwargs):
        urls.append(url)
        return SimpleNamespace(ok=True, json=lambda: releases)

    monkeypatch.setattr(releaseInfo.requests, "get", get)
    monkeypatch.setattr(releaseInfo.platformutils, "is_windows", lambda: False)

    updates = releaseInfo.KH2RandomizerGithubReleases().get_update_infos()

    assert [str(update.version) for update in updates] == ["9.0.0"]
    assert urls == ["https://api.github.com/repos/Zexyen/KH2Randomizer/releases"]
