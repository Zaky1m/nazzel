# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [1.3.4] - 2026-12-07

### Fixed

- YouTube downloads failed with "The page needs to be reloaded". The app only moved to another YouTube client after an HTTP 403, so any other refusal ended the download. It now tries the next client after any error except a missing video, in the quality list too
- After yt-dlp updated itself in a running app, the old copy of its YouTube solver stayed loaded until the app was restarted

### Changed

- yt-dlp 2026.12.06 and yt-dlp-ejs 0.9.0 are bundled

## [1.3.3] - 2026-11-01

### Added

- Every quality button now shows its own file size under its name (1080p, 720p and so on). When a site gives no byte count the size is estimated from the bitrate and the length
- Audio now offers up to three levels with their bitrate and size, so a smaller file can be chosen when storage is short
- Android 9 phones can install the app. Files are written straight into `Download/Nazzel` after the phone asks for storage access; Android 10 and later are unchanged

### Changed

- Streams that arrive as many small pieces (HLS and DASH) are fetched four pieces at a time, which fills a fast connection better

## [1.3.2] - 2026-10-28

### Fixed

- YouTube links took over two minutes to show their qualities on slower phones. YouTube is now read first in the way that needs no player script, which is the slow step on a phone, and the old way stays as the fallback

## [1.3.1] - 2026-10-28

### Added

- A "Report a problem" button under a failed preview and on failed downloads. It shows the exact text first (site name, error kind, app, engine and Android versions; never the link) and sends it only through the share sheet when you agree

### Removed

- The "About" card in Settings (privacy and rights note). The privacy policy stays in `docs/PRIVACY.md`

### Fixed

- Facebook and Instagram share links (`/share/v/`, `/share/r/`, `fb.watch`) were refused as unsupported, because 1.3.0 switched off the part of the engine that follows their redirect
- Instagram posts that only some audiences can see are reported as private instead of a general error

## [1.3.0] - 2026-10-28

### Added

- A build for Google Play (`NAZZEL_STORE=1`) that loads no downloaded code, never checks for updates and refuses YouTube links
- Privacy policy and a Play publishing guide
- A note in Settings about privacy and download rights
- A Telegram channel button at the bottom right of Home and Downloads. It opens into a short invitation for five seconds when the app starts, then stays as an icon
- A refresh icon beside the version number in Settings that only reports whether a newer version exists

### Changed

- Downloads are saved to `Download/Nazzel` by default, video and audio alike
- Links from unsupported sites fail at once with a clear message instead of a general error
- A failed preview shows a short note from the engine under the message
- App data is excluded from cloud backup and device transfer

### Removed

- Spotify links. The app no longer looks songs up on YouTube
- The diagnostics log and its save, share and clear buttons. The first start deletes the log files older versions wrote to `Download/Nazzel`

### Fixed

- A link that was just downloaded is no longer filled in again from the clipboard

## [1.2.2] - 2026-10-27

### Changed

- The download button of a playlist stays pinned at the bottom of the screen
- The update check button is gone; the version number sits at the end of Settings
- One delete-all button instead of one per playlist

## [1.2.1] - 2026-10-27

### Changed

- The app no longer installs updates itself. Settings only reports when a newer version exists, and the install permission is gone

## [1.2.0] - 2026-10-27

### Added

- Choose the folder where downloads are saved
- Delete all finished, failed or canceled downloads at once, and per playlist
- Update check button in the Settings footer, replacing the updates card

### Changed

- Settings are grouped into sections, and the version number sits at the bottom

### Fixed

- Canceling a download that had not reported progress yet did nothing until it started

## [1.1.0] - 2026-10-26

### Added

- Quality sheet over the sharing app, and a quick mode that downloads the best quality directly
- Playlists, albums and multi-video posts with item selection and grouped progress
- Spotify tracks, albums and playlists, downloaded as audio through YouTube search
- Audio-only sites such as SoundCloud, and HLS downloads remuxed into MP4
- YouTube challenge solving with QuickJS-NG, and browser TLS fingerprints with curl_cffi
- Clipboard detection and a single paste or clear button inside the link field
- In-app updates from GitHub releases, and signed updates for the download engine
- Download log for the last 100 downloads, with save, share and clear
- Statistics in Settings

### Fixed

- Downloads failed because shrinking renamed the progress callback
- Vertical videos were labelled by their long side

## [1.0.0] - 2026-10-26

### Added

- Download from the share menu or a pasted link, with preview and quality choice
- Background downloads with a progress notification, saved to the gallery
- Download list with play, share, delete and retry
