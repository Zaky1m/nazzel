# Decisions

Short records of choices that are not obvious from the code.

## Download on the phone, not on a server

**Context.** Platforms block data-centre addresses far more than home and
mobile connections; YouTube and TikTok refused the build server outright.
**Decision.** yt-dlp runs inside the app. **Why.** Each phone has its own
address, so no cookies are needed for public posts, a block affects one person
only, and there is no server bandwidth to pay for.

## Chaquopy and Python 3.13 instead of youtubedl-android

**Context.** youtubedl-android bundles Python 3.8, while current yt-dlp needs
3.10 or later. **Decision.** Chaquopy with Python 3.13. **Why.** yt-dlp can
update itself without breaking, and 3.13 is the first version with Android
wheels of curl_cffi.

## curl_cffi 0.16.4b1 with cffi 1.17.1

**Context.** yt-dlp accepts curl_cffi below 0.17, and 0.16.4b1 is the only
such version with an Android wheel. It declares `cffi>=2.0`, but only 1.17.1
has an Android build. **Decision.** Install both pinned, without dependency
resolution. **Why.** An impersonated request works with this pair; revisit
when yt-dlp accepts 0.17 or cffi 2 ships for Android.

## No ffmpeg

**Decision.** Download separate streams and combine them with `MediaMuxer`.
**Why.** ffmpeg adds tens of megabytes. The cost is that AV1 and VP9 streams
are not offered and audio is saved as M4A, not MP3.

## QuickJS-NG for YouTube

**Context.** YouTube's player challenges need a JavaScript runtime.
**Decision.** Ship the official static `qjs` build for aarch64 as
`libqjs.so`, fetched by `tools/fetch-qjs.sh` and checked against its SHA-256.
**Why.** It runs on Android as is, is about 2 MB, and yt-dlp supports it.
Android only allows executing files from the app's native library folder, so
native libraries are extracted at install time.

## YouTube without the player script first

**Context.** A tester's phone needed over two minutes for every YouTube link,
while TikTok on the same phone was instant. The step only YouTube has is
parsing its 3 MB player script in QuickJS, which has no JIT.
**Decision.** Try yt-dlp's script-free YouTube client first and fall back to
the QuickJS path when it fails or offers nothing. yt-dlp's cache lives in the
app folder so a parsed player is reused, and files older than 14 days go.
**Why.** Most videos need no script at all. The fallback keeps the videos
that do working, only slower.

## Any YouTube refusal moves to the next client

**Context.** In December 2026 YouTube started answering some of yt-dlp's
default clients with "The page needs to be reloaded". The app only switched
clients after an HTTP 403, so the download stopped while other clients still
worked.
**Decision.** Every error except a missing video moves on to the next client.
Clients that need no player script go first, and if all of them fail the
error shown is the one from the first attempt.
**Why.** YouTube changes which client it refuses, and how, every few weeks. A
list of known error texts would always be one change behind.

## SQLite in the native layer

**Decision.** Kotlin owns the download database; Flutter only reads it.
**Why.** The download service keeps running with the interface closed, so it
must be the single writer.

## Minimum Android 9

**Decision.** API 28. **Why.** Many budget phones still run Android 9.
From Android 10 saving goes through MediaStore with no permission; on
Android 9 the app asks for storage access (limited to API 28 in the manifest)
and writes the file into `Download/Nazzel` itself, then adds it to MediaStore
so viewers and the share sheet get a normal address. The app is arm64 only,
so a phone running a 32-bit Android still cannot install it.

## R8 disabled

**Context.** Shrinking renamed the progress callback that Python calls by
name, and every download failed. **Decision.** No minification. **Why.** The
saving is small next to the Python runtime, and reflection from Python makes
keep rules easy to get wrong.

## Signed engine updates and GitHub releases

**Decision.** Releases on this repository carry the APK, `update.json`,
`engine.py`, `engine.json` and its Ed25519 signature. **Why.** Most fixes
are in the download logic and take kilobytes instead of a full APK. Signing
means a compromised download path cannot run code in the app.

## No Spotify

**Decision.** Spotify links are refused. **Why.** Spotify audio is protected, the
only route was to find the same song on YouTube, and Google Play does not allow
YouTube downloads. 1.1 and 1.2 had it; 1.3 removed it.

## No song recognition

Recognition needs a fingerprint database of millions of songs, which only
online services have. A local-only feature is not possible, so it was left out.

## No logs, no in-app installs

Context: version 1.1 kept the output of the last 100 downloads and let the user
save or share it, and 1.2 briefly installed updates itself.

Decision: remove both. The app writes no logs, stores no engine output, and
never installs an APK. Failures show a short note with links removed.

Why: a log file in `Download/Nazzel` can be read by other apps and contains
links the user opened, and installing updates needs the permission Play treats
as risky. Neither is worth it for an app that handles private browsing habits.

## A separate store build

Context: Google Play forbids fetching executable code from outside Play, and
rejects downloaders of YouTube.

Decision: `NAZZEL_STORE=1` builds a bundle that loads no downloaded code, makes
no update checks and refuses YouTube links. The GitHub build is
unchanged.

Why: one code base, two policies, and the switch is a build flag that cannot be
flipped by the user.
