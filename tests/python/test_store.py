import json

import pytest

import engine


@pytest.fixture
def store_mode(monkeypatch):
    monkeypatch.setattr(engine, "_store", True)


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abc",
    "https://youtu.be/abc",
])
def test_store_build_refuses_blocked_sites(store_mode, url):
    out = json.loads(engine.info(url))
    assert out["ok"] is False and out["code"] == "unsupported"


def test_other_sites_pass_the_store_check(store_mode):
    engine._check_allowed("https://vimeo.com/1")


def test_store_build_does_not_update_the_downloader(store_mode):
    out = json.loads(engine.update())
    assert out["ok"] is False


def test_unsupported_url_message_wins_over_unavailable_wording():
    assert engine._classify("ERROR: Unsupported URL: https://example.com/this-video-is-not-available") == "unsupported"


def test_share_links_keep_the_generic_extractor_that_follows_their_redirect():
    # facebook.com/share/v/... and fb.watch/... have no extractor of their own; only a redirect leads to one
    assert "allowed_extractors" not in engine._opts()


@pytest.mark.parametrize("message", [
    "ERROR: [Instagram] DeoFWsgytsW: This content isn't available to everyone: It can't be seen by certain audiences.",
    "ERROR: [Instagram] X: Restricted Video: You must be 18 years old",
])
def test_restricted_instagram_posts_are_reported_as_private(message):
    assert engine._classify(message) == "private"


def test_link_without_an_extractor_is_unsupported():
    assert engine._classify("DownloadError: ERROR: No suitable extractor found for URL https://example.com/page") == "unsupported"


@pytest.mark.parametrize("url", ["https://open.spotify.com/track/1", "https://spotify.link/x", "ytsearch1:anything"])
def test_spotify_and_search_links_are_refused_in_every_build(url):
    out = json.loads(engine.info(url))
    assert out["ok"] is False and out["code"] == "unsupported"
