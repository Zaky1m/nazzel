"""yt-dlp wrapper used by the Android app through Chaquopy.

Every public function returns a JSON string and never raises, so the Kotlin side only has
to parse one shape: {"ok": true, ...} or {"ok": false, "code": ..., "message": ...}.
"""
import hashlib
import importlib
import json
import os
import re
import sys
import tempfile
import time
import traceback
import urllib.request

# Bumped whenever engine.py changes; signed engine updates only apply when newer than this.
ENGINE_VERSION = "1.3.4"

_RELEASES = "https://github.com/yt-dlp/yt-dlp/releases"
_API_LATEST = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
_TIMEOUT = 25
_CACHE_DAYS = 14
_data_dir = None
_qjs_path = None
_store = False
# Never offered: Spotify audio is protected, and yt-dlp search pseudo-links are not something a person pastes.
_BLOCKED = ("spotify.com", "spotify.link", "ytsearch")
# The Google Play build also refuses YouTube.
_STORE_BLOCKED = ("youtube.com", "youtu.be", "youtube-nocookie.com")


class _Cancelled(Exception):
    pass


class EngineError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def configure(data_dir, qjs_path=None, store=False):
    """Puts a previously downloaded yt-dlp in front of the bundled one and records the QuickJS binary.

    The store build never loads downloaded code and refuses the sites in _STORE_BLOCKED.
    """
    global _data_dir, _qjs_path, _store
    _data_dir = data_dir
    _store = bool(store)
    _qjs_path = qjs_path if qjs_path and os.access(qjs_path, os.X_OK) else None
    _prune_cache()
    path = _updated_path()
    if not _store and path and os.path.isfile(path) and path not in sys.path:
        sys.path.insert(0, path)
    return json.dumps({"ok": True, "version": _version()})


def _cache_dir():
    return os.path.join(_data_dir, "ytcache") if _data_dir else None


def _prune_cache():
    # yt-dlp keeps every YouTube player it has parsed; a new one ships most weeks.
    root = _cache_dir()
    if not root or not os.path.isdir(root):
        return
    limit = time.time() - _CACHE_DAYS * 86400
    for d, _, files in os.walk(root):
        for f in files:
            fp = os.path.join(d, f)
            try:
                if os.path.getmtime(fp) < limit:
                    os.remove(fp)
            except OSError:
                pass


def _updated_path():
    return os.path.join(_data_dir, "ytdlp", "yt-dlp") if _data_dir else None


def _check_allowed(url):
    low = url.lower()
    if any(h in low for h in _BLOCKED) or (_store and any(h in low for h in _STORE_BLOCKED)):
        raise EngineError("unsupported", "site not available in this build")


def _ytdlp():
    import yt_dlp
    return yt_dlp


def _version():
    return _ytdlp().version.__version__


def _classify(message):
    low = message.lower()
    if "unsupported url" in low or "no suitable extractor" in low:
        return "unsupported"
    if any(k in low for k in ("registered users", "log in", "login", "sign in", "private", "not available", "isn't available", "unavailable", "removed", "age-restricted", "confirm your age",
                            "can't be seen", "certain audiences", "available to everyone", "restricted")):
        return "private"
    if any(k in low for k in ("not found", "http error 404", "does not exist", "deleted", "no longer available")):
        return "missing"
    if any(k in low for k in ("urlopen", "timed out", "temporary failure", "connection", "network", "name resolution")):
        return "network"
    if any(k in low for k in ("cannot parse", "unable to extract", "unable to download webpage", "no video formats")):
        return "extractor"
    return "unknown"


def _safe(fn):
    def wrapper(*args, **kwargs):
        try:
            return json.dumps(fn(*args, **kwargs), ensure_ascii=False)
        except _Cancelled:
            return json.dumps({"ok": False, "code": "canceled", "message": "canceled"})
        except EngineError as e:
            return json.dumps({"ok": False, "code": e.code, "message": e.message})
        except Exception as e:  # noqa: BLE001 - last resort so Kotlin always gets JSON
            msg = str(e)
            return json.dumps({"ok": False, "code": _classify(msg), "message": msg[:300]})
    return wrapper


class _Collect:
    """yt-dlp logger that keeps its output so the app can show it when something fails on a real phone."""
    MAX_LINES = 500
    MAX_LINE = 400

    def __init__(self):
        self.lines = []
        self._t0 = time.time()
        self.check = None

    def add(self, level, msg):
        # yt-dlp logs at every network step, so this is where a cancel gets noticed before any byte is downloaded.
        if self.check and self.check():
            raise _Cancelled()
        if len(self.lines) >= self.MAX_LINES:
            if len(self.lines) == self.MAX_LINES:
                self.lines.append("... output truncated")
            return
        for part in str(msg).splitlines() or [""]:
            self.lines.append(f"+{time.time() - self._t0:6.1f}s {level}: {part[:self.MAX_LINE]}")

    def debug(self, msg):
        self.add("debug", msg)

    def info(self, msg):
        self.add("info", msg)

    def warning(self, msg):
        self.add("warn", msg)

    def error(self, msg):
        self.add("error", msg)


def _logged(always):
    """Like _safe, but hands the function a collector; its output is only used to notice a cancel and never leaves the process."""
    def deco(fn):
        def wrapper(*args):
            lg = _Collect()
            try:
                return json.dumps(fn(*args, lg=lg), ensure_ascii=False)
            except _Cancelled:
                out = {"ok": False, "code": "canceled", "message": "canceled"}
            except EngineError as e:
                out = {"ok": False, "code": e.code, "message": e.message}
            except Exception as e:  # noqa: BLE001 - last resort so Kotlin always gets JSON
                lg.add("traceback", traceback.format_exc())
                out = {"ok": False, "code": _classify(str(e)), "message": f"{type(e).__name__}: {str(e)[:300]}"}
            return json.dumps(out, ensure_ascii=False)
        return wrapper
    return deco


def _single(info):
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise EngineError("unsupported", "empty playlist")
        return entries[0]
    return info


_MUX_EXT = ("mp4", "m4v", "mov")
_AUDIO_EXT = ("m4a", "mp3", "aac", "opus", "ogg", "oga", "flac", "wav", "weba")
# Order of preference for "audio only": formats phones play everywhere first.
_AUDIO_PREF = {"m4a": 3, "mp3": 2, "aac": 2}


def _is_audio(f):
    return f.get("vcodec") == "none" or (f.get("vcodec") is None and f.get("ext") in _AUDIO_EXT)


def _quality(f):
    # Vertical videos report the long side as height, so the short side is what viewers call "720p".
    h, w = f.get("height"), f.get("width")
    if not h:
        # Some sites only describe the size in text: "1280x720", "720p", or a format id such as "hls-720p".
        text = " ".join(str(f.get(k) or "") for k in ("resolution", "format_note", "format_id"))
        m = re.search(r"(\d{3,4})x(\d{3,4})", text)
        if m:
            h, w = int(m.group(2)), int(m.group(1))
        else:
            m = re.search(r"(?<!\d)(\d{3,4})p(?!\w)", text)
            h = int(m.group(1)) if m else 0
    return min(h, w) if h and w else (h or 0)


def _size(*fmts, duration=None):
    total = sum((f.get("filesize") or f.get("filesize_approx") or 0) for f in fmts if f)
    if not total and duration:
        # Many sites report no byte count, but the bitrate and the length give a close estimate.
        total = int(sum((f.get("tbr") or f.get("abr") or 0) for f in fmts if f) * 125 * duration)
    return total or None


def _muxable(f):
    # MediaMuxer can put H.264/HEVC in an MP4, but not AV1 or VP9.
    codec = str(f.get("vcodec") or "")
    return f.get("ext") in _MUX_EXT and not codec.startswith(("av01", "vp9", "vp09"))


def _abr(f):
    return f.get("abr") or f.get("tbr") or 0


def _audio_levels(audios, best):
    """The best audio plus up to two clearly smaller ones, so a low-storage phone can pick a lighter file."""
    buckets = {}
    for f in audios:
        if _abr(f) and _abr(f) < _abr(best) * 0.85:
            key = int(_abr(f) // 32)
            if key not in buckets or (_AUDIO_PREF.get(f.get("ext"), 1), _abr(f)) > (
                    _AUDIO_PREF.get(buckets[key].get("ext"), 1), _abr(buckets[key])):
                buckets[key] = f
    return [best] + sorted(buckets.values(), key=_abr, reverse=True)[:2]


def _choices(formats):
    """Quality options the phone can finish: single files, or mp4 video + m4a audio it can remux."""
    formats = [f for f in formats if f.get("format_id") and f.get("ext") != "mhtml"]
    audios = [f for f in formats if _is_audio(f) and f.get("acodec") != "none"]
    videos = [f for f in formats if not _is_audio(f)]
    mux_audio = max((f for f in audios if f.get("ext") == "m4a"), key=_abr, default=None)
    best_audio = max(audios, key=lambda f: (_AUDIO_PREF.get(f.get("ext"), 1), _abr(f)), default=None)
    usable = [f for f in videos if _muxable(f) and (f.get("acodec") != "none" or mux_audio)]
    pool = usable or [f for f in videos if f.get("acodec") != "none"]
    choices = []
    by_quality = {}
    for f in pool:
        q = _quality(f)
        if q and (q not in by_quality or (f.get("tbr") or 0) > (by_quality[q].get("tbr") or 0)):
            by_quality[q] = f
    for q in sorted(by_quality, reverse=True)[:5]:
        v = by_quality[q]
        a = mux_audio if v.get("acodec") == "none" else None
        choices.append({"id": f"q{q}", "kind": "video", "quality": q, "label": f"{q}p", "video": v, "audio": a})
    if not choices:
        # Some sites (Instagram) give no picture size, and their format ids are meaningless numbers, so the
        # options are named by rank instead: tier1 is the best of them.
        ranked = sorted(pool, key=lambda f: f.get("tbr") or f.get("quality") or 0, reverse=True)[:3]
        for rank, f in enumerate(ranked, 1):
            choices.append({"id": f"f{f['format_id']}", "kind": "video", "quality": 0,
                            "label": f"tier{rank}", "video": f, "audio": None})
    if best_audio:
        for i, f in enumerate(_audio_levels(audios, best_audio)):
            choices.append({"id": "audio" if i == 0 else f"a{f['format_id']}", "kind": "audio", "quality": 0,
                            "label": "audio", "video": None, "audio": f})
    return choices


def _options(formats, duration=None):
    return [{"id": c["id"], "kind": c["kind"], "quality": c["quality"], "label": c["label"],
             "size": _size(c["video"], c["audio"], duration=duration),
             "bitrate": round(_abr(c["audio"])) if c["kind"] == "audio" and c["audio"] and _abr(c["audio"]) else None}
            for c in _choices(formats)]


def _pick(option_id, choices):
    """Exact option, or for playlists (where options are generic) the closest one not above the request."""
    videos = [c for c in choices if c["kind"] == "video"]
    if option_id.startswith("a"):
        exact = next((c for c in choices if c["id"] == option_id), None)
        return exact or next((c for c in choices if c["kind"] == "audio"), videos[-1] if videos else None)
    exact = next((c for c in choices if c["id"] == option_id), None)
    if exact or not videos:
        return exact
    if option_id.startswith("q") and option_id[1:].isdigit():
        limit = int(option_id[1:])
        return next((c for c in videos if c["quality"] and c["quality"] <= limit), videos[-1])
    return videos[0]


def _selector(option_id, formats):
    choice = _pick(option_id, _choices(formats))
    if not choice:
        return "ba/b" if option_id.startswith("a") else "b"
    ids = [f["format_id"] for f in (choice["video"], choice["audio"]) if f]
    return "+".join(ids) + "/b"


def _opts(extra=None, lg=None, js=True):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": _TIMEOUT,
        "retries": 3,
        "restrictfilenames": True,
        "nopart": False,
        "noprogress": True,
    }
    if _cache_dir():
        # Parsing YouTube's player is the slow part on a phone; the cache lets it happen once per player.
        opts["cachedir"] = _cache_dir()
    if _qjs_path and js:
        # YouTube's signature and n-parameter challenges are solved by yt-dlp-ejs running inside QuickJS.
        opts["js_runtimes"] = {"quickjs": {"path": _qjs_path}}
    if lg is not None:
        opts.update({"logger": lg, "verbose": True})
    opts.update(extra or {})
    return opts


_MAX_ITEMS = 200
# Generic options for a whole playlist; each item later resolves to its nearest real format.
_PLAYLIST_OPTIONS = [
    {"id": "best", "kind": "video", "quality": 0, "label": "best", "size": None},
    {"id": "q1080", "kind": "video", "quality": 1080, "label": "1080p", "size": None},
    {"id": "q720", "kind": "video", "quality": 720, "label": "720p", "size": None},
    {"id": "q480", "kind": "video", "quality": 480, "label": "480p", "size": None},
    {"id": "audio", "kind": "audio", "quality": 0, "label": "audio", "size": None},
]
_ITEM_MARK = "#nazzel-item="
_AUDIO_SITES = ("soundcloud", "bandcamp", "mixcloud", "audiomack")


def _split_item(url):
    """Items of multi-video posts have no URL of their own, so they travel as post URL + index."""
    if _ITEM_MARK in url:
        base, idx = url.split(_ITEM_MARK, 1)
        return base, idx
    return url, None


def _thumb(entry):
    if entry.get("thumbnail"):
        return entry["thumbnail"]
    thumbs = entry.get("thumbnails") or []
    return thumbs[-1].get("url") if thumbs else None


def _playlist_payload(url, data, lg):
    entries = [e for e in (data.get("entries") or []) if e][:_MAX_ITEMS]
    items = []
    for i, e in enumerate(entries, 1):
        item_url = e.get("webpage_url") or (e.get("url") if str(e.get("url", "")).startswith("http") else None)
        if not item_url or e.get("formats"):
            item_url = f"{url}{_ITEM_MARK}{i}"
        items.append({"url": item_url, "title": e.get("title") or f"{i}", "duration": e.get("duration"),
                      "thumbnail": _thumb(e)})
    lg.add("playlist", f"{len(items)} items")
    return {
        "ok": True, "type": "playlist", "title": data.get("title") or data.get("id") or "",
        "site": data.get("extractor_key"), "thumbnail": _thumb(data) or (items[0]["thumbnail"] if items else None),
        "items": items,
        "options": [o for o in _PLAYLIST_OPTIONS if o["kind"] == "audio"]
        if str(data.get("extractor_key", "")).lower().startswith(_AUDIO_SITES) else _PLAYLIST_OPTIONS,
    }


@_logged(always=False)
def info(url, lg):
    _check_allowed(url)
    base, item = _split_item(url)
    yt_dlp = _ytdlp()
    extra = {"skip_download": True, "extract_flat": "in_playlist"}
    if item:
        extra.update({"noplaylist": False, "playlist_items": item})
    attempts = _attempts(base)
    first = None
    data, options = None, []
    for n, (client, js) in enumerate(attempts, 1):
        last = n == len(attempts)
        opts = {**extra, **_client_args(client)}
        try:
            with yt_dlp.YoutubeDL(_opts(opts, lg, js=js)) as ydl:
                data = ydl.extract_info(base, download=False)
            if data.get("_type") == "playlist" and not item:
                entries = [e for e in (data.get("entries") or []) if e]
                if len(entries) > 1:
                    return _playlist_payload(base, data, lg)
            data = _single(data)
            options = _options(data.get("formats") or [], data.get("duration"))
        except EngineError:
            raise
        except Exception as e:  # noqa: BLE001 - YouTube refuses some clients; the next one may work
            if _classify(str(e)) == "missing":
                raise
            lg.add("attempt", f"client={client or 'default'} js={js} failed: {str(e)[:250]}")
            first = first or e
            if last:
                raise first
            continue
        if options or last:
            break
        lg.add("attempt", f"client={client or 'default'} js={js} gave no options")
    lg.add("options", json.dumps([(o["id"], o["label"], o["size"]) for o in options]))
    if not options:
        if first:
            raise first
        raise EngineError("extractor", "no downloadable formats")
    return {
        "ok": True,
        "type": "single",
        "title": data.get("title") or data.get("id") or "",
        "thumbnail": _thumb(data),
        "duration": data.get("duration"),
        "uploader": data.get("uploader") or data.get("extractor_key"),
        "site": data.get("extractor_key"),
        "options": options,
    }


# YouTube refuses some clients outright ("The page needs to be reloaded", UNPLAYABLE) and serves others
# URLs that answer 403 without a proof-of-origin token, so on any failure the next client is tried.
# Clients that need no player script come first because QuickJS is slow on a phone.
_YT_CLIENTS = ("android_vr", "ios", "android", "web_safari", "web_embedded", "mweb", "tv_simply", "tv")


def _is_youtube(url):
    return any(h in url for h in ("youtube.com", "youtu.be"))


def _js_modes(url):
    """QuickJS has no JIT, so solving YouTube's player script can take minutes on a slow phone.

    yt-dlp has a YouTube client that needs no script; it goes first and the script stays as the fallback.
    """
    return (False, True) if _qjs_path and _is_youtube(url) else (True,)


def _attempts(url):
    return [(None, js) for js in _js_modes(url)] + [(c, True) for c in (_YT_CLIENTS if _is_youtube(url) else ())]


def _client_args(client):
    return {"extractor_args": {"youtube": {"player_client": [client]}}} if client else {}


@_logged(always=True)
def download(url, option_id, out_dir, progress_cb, lg):
    """progress_cb(percent: float, speed: float|None) -> bool. Returning True cancels."""
    yt_dlp = _ytdlp()
    _check_allowed(url)
    report = getattr(progress_cb, "onProgress", progress_cb)
    lg.check = lambda: report(-1.0, 0.0)
    base, item = _split_item(url)
    first = None
    for client, js in _attempts(base):
        extra = _client_args(client)
        if item:
            extra.update({"noplaylist": False, "playlist_items": item})
        lg.add("phase", f"extract {base} item={item} option={option_id} client={client or 'default'} js={js}")
        try:
            with yt_dlp.YoutubeDL(_opts({"skip_download": True, **extra}, lg, js=js)) as probe:
                data = _single(probe.extract_info(base, download=False))
            return _download_info(data, option_id, out_dir, progress_cb, lg, extra, js)
        except (_Cancelled, EngineError):
            raise
        except Exception as e:  # noqa: BLE001 - YouTube refuses some clients; the next one may work
            lg.add("attempt", f"client={client or 'default'} js={js} failed: {str(e)[:250]}")
            if _classify(str(e)) == "missing" or not _is_youtube(base):
                raise
            first = first or e
    raise first


def _download_info(data, option_id, out_dir, progress_cb, lg, extra=None, js=True):
    yt_dlp = _ytdlp()
    os.makedirs(out_dir, exist_ok=True)
    state = {}
    expected = [0]
    # Chaquopy hands over a Kotlin object exposing onProgress; the probe script passes a plain function.
    report = getattr(progress_cb, "onProgress", progress_cb)

    def hook(d):
        if d.get("status") not in ("downloading", "finished"):
            return
        key = d.get("filename") or d.get("tmpfilename") or ""
        state[key] = (d.get("downloaded_bytes") or 0,
                      d.get("total_bytes") or d.get("total_bytes_estimate") or 0)
        grand = max(sum(v[1] for v in state.values()), expected[0])
        percent = min(99.0, 100.0 * sum(v[0] for v in state.values()) / grand) if grand else 0.0
        if report(float(percent), float(d.get("speed") or 0.0)):
            raise _Cancelled()

    selector = _selector(option_id, data.get("formats") or [])
    lg.add("phase", f"selector={selector}")
    extra = {k: v for k, v in (extra or {}).items() if k not in ("playlist_items", "noplaylist")}
    with yt_dlp.YoutubeDL(_opts({"format": selector, "skip_download": True, **extra}, lg, js=js)) as ydl:
        picks = ydl.process_ie_result(dict(data), download=False).get("requested_formats") or [None]
    expected[0] = sum((f.get("filesize") or f.get("filesize_approx") or 0) for f in picks if f)
    lg.add("phase", f"streams={[(f or {}).get('format_id') for f in picks]} expected_bytes={expected[0]}")

    # yt-dlp refuses to merge without ffmpeg, so each stream is fetched on its own and Kotlin
    # muxes video + audio with MediaMuxer. The video stream always comes first.
    files = []
    for pick in picks:
        fmt = pick["format_id"] if pick else selector
        suffix = f".f{pick['format_id']}" if pick and len(picks) > 1 else ""
        lg.add("phase", f"download stream {fmt}")
        opts = _opts({
            "format": fmt,
            "outtmpl": os.path.join(out_dir, "%(extractor)s_%(id).60B" + suffix + ".%(ext)s"),
            "progress_hooks": [hook],
            "overwrites": True,
            # HLS and DASH streams arrive as many small pieces; fetching several at once is what fills a fast line.
            "concurrent_fragment_downloads": 4,
            **extra,
        }, lg, js=js)
        with yt_dlp.YoutubeDL(opts) as ydl:
            result = ydl.process_ie_result(dict(data), download=True)
        got = [d["filepath"] for d in (result.get("requested_downloads") or [])
               if d.get("filepath") and os.path.isfile(d["filepath"])]
        lg.add("phase", f"stream {fmt} files={[(os.path.basename(f), os.path.getsize(f)) for f in got]}")
        files += got
    if not files:
        raise EngineError("unknown", "no output file")
    return {
        "ok": True,
        "files": files,
        "title": data.get("title") or "",
        "audio_only": option_id.startswith("a") or not any(f.get("vcodec") not in (None, "none") for f in picks if f)
        and all(_is_audio(f) for f in picks if f) and any(picks),
    }


def _fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "nazzel"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
        return r.read()


@_safe
def update():
    """Downloads the latest yt-dlp zipapp, verifies its SHA-256, and activates it."""
    if not _data_dir or _store:
        raise EngineError("unknown", "engine updates are disabled")
    current = _version()
    latest = json.loads(_fetch(_API_LATEST))["tag_name"]
    if latest == current:
        return {"ok": True, "version": current, "updated": False}
    blob = _fetch(f"{_RELEASES}/download/{latest}/yt-dlp")
    sums = _fetch(f"{_RELEASES}/download/{latest}/SHA2-256SUMS").decode()
    expected = next((l.split()[0] for l in sums.splitlines() if l.strip().endswith(" yt-dlp") or l.strip().endswith("*yt-dlp")), None)
    if not expected or hashlib.sha256(blob).hexdigest() != expected:
        raise EngineError("network", "checksum mismatch")
    target = _updated_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target))
    with os.fdopen(fd, "wb") as f:
        f.write(blob)
    os.replace(tmp, target)
    if target in sys.path:
        sys.path.remove(target)
    sys.path.insert(0, target)
    for name in [m for m in sys.modules if m.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    return {"ok": True, "version": _version(), "updated": True}


@_safe
def version():
    return {"ok": True, "version": _version(), "engine": ENGINE_VERSION}
