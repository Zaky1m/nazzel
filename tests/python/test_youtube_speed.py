import json
import os
import time

import pytest

import engine

_FORMATS = [{"format_id": "18", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360, "filesize": 1000}]


class _FakeYDL:
    """Stands in for yt_dlp.YoutubeDL and records whether each run had a JS runtime."""

    runs = []
    fail_without_js = None

    def __init__(self, opts):
        self.js = "js_runtimes" in opts
        _FakeYDL.runs.append(self.js)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        if not self.js and _FakeYDL.fail_without_js:
            raise Exception(_FakeYDL.fail_without_js)
        return {"id": "x", "title": "t", "formats": _FORMATS}


@pytest.fixture
def fake(monkeypatch, tmp_path):
    class Mod:
        YoutubeDL = _FakeYDL

    _FakeYDL.runs = []
    _FakeYDL.fail_without_js = None
    monkeypatch.setattr(engine, "_ytdlp", lambda: Mod)
    monkeypatch.setattr(engine, "_qjs_path", "/bin/qjs")
    monkeypatch.setattr(engine, "_data_dir", str(tmp_path))
    return _FakeYDL


def test_youtube_preview_skips_the_slow_script_when_the_fast_client_works(fake):
    out = json.loads(engine.info("https://youtu.be/abc"))
    assert out["ok"] is True and fake.runs == [False]


def test_youtube_preview_falls_back_to_the_script_when_the_fast_client_fails(fake):
    fake.fail_without_js = "ERROR: [youtube] abc: Sign in to confirm you're not a bot"
    out = json.loads(engine.info("https://youtu.be/abc"))
    assert out["ok"] is True and fake.runs == [False, True]


def test_a_deleted_youtube_video_is_not_tried_twice(fake):
    fake.fail_without_js = "ERROR: [youtube] abc: HTTP Error 404: Not Found"
    out = json.loads(engine.info("https://youtu.be/abc"))
    assert out["code"] == "missing" and fake.runs == [False]


def test_other_sites_keep_one_attempt_with_the_runtime(fake):
    json.loads(engine.info("https://vimeo.com/1"))
    assert fake.runs == [True]


def test_parsed_players_are_cached_in_the_app_folder(fake, tmp_path):
    assert engine._opts()["cachedir"] == os.path.join(str(tmp_path), "ytcache")


def test_old_cached_players_are_pruned(fake, tmp_path):
    root = tmp_path / "ytcache" / "youtube-jsc"
    root.mkdir(parents=True)
    old, new = root / "old.json", root / "new.json"
    old.write_text("{}")
    new.write_text("{}")
    past = time.time() - (engine._CACHE_DAYS + 1) * 86400
    os.utime(old, (past, past))
    engine._prune_cache()
    assert not old.exists() and new.exists()
