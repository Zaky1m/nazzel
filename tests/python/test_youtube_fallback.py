import json

import pytest

import engine

_FORMATS = [{"format_id": "18", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360, "filesize": 1000}]
_RELOAD = "ERROR: [youtube] abc: The page needs to be reloaded."


class _FakeYDL:
    """Refuses every YouTube client except `works`, and records which client each run asked for."""

    clients = []
    works = "android_vr"

    def __init__(self, opts):
        self.client = (opts.get("extractor_args") or {}).get("youtube", {}).get("player_client", [None])[0]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        _FakeYDL.clients.append(self.client)
        if self.client != _FakeYDL.works:
            raise Exception(_RELOAD)
        return {"id": "abc", "title": "t", "duration": 10, "formats": _FORMATS}


@pytest.fixture
def fake(monkeypatch, tmp_path):
    class Mod:
        YoutubeDL = _FakeYDL

    _FakeYDL.clients = []
    _FakeYDL.works = "android_vr"
    monkeypatch.setattr(engine, "_ytdlp", lambda: Mod)
    monkeypatch.setattr(engine, "_qjs_path", "/bin/qjs")
    monkeypatch.setattr(engine, "_data_dir", str(tmp_path))
    return _FakeYDL


def test_preview_moves_to_the_next_client_after_a_reload_error(fake):
    out = json.loads(engine.info("https://youtu.be/abc"))
    assert out["ok"] is True and fake.clients == [None, None, "android_vr"]


def test_preview_reports_the_first_error_when_every_client_fails(fake):
    fake.works = "nothing"
    out = json.loads(engine.info("https://youtu.be/abc"))
    assert out["ok"] is False and "reloaded" in out["message"]
    assert len(fake.clients) == 2 + len(engine._YT_CLIENTS)


def test_download_moves_to_the_next_client_after_a_reload_error(fake, monkeypatch):
    used = []
    monkeypatch.setattr(engine, "_download_info", lambda data, *a, **k: used.append(a[-2]) or {"ok": True})
    out = json.loads(engine.download("https://youtu.be/abc", "best", "/tmp", lambda p, s: False))
    assert out["ok"] is True and fake.clients == [None, None, "android_vr"]
    assert used[0]["extractor_args"]["youtube"]["player_client"] == ["android_vr"]


def test_other_sites_are_not_retried(fake):
    out = json.loads(engine.download("https://vimeo.com/1", "best", "/tmp", lambda p, s: False))
    assert out["ok"] is False and fake.clients == [None]
