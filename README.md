# hypr-live-lyrics

A minimal, floating **Live Lyrics** desktop widget for **Hyprland + Quickshell** that listens to 4 seconds of system audio, detects the playing track via an LLM / Shazam audio agent, fetches synced lyrics, romanizes non-Latin scripts into English letters, and scrolls live on your wallpaper.

## Features
- **Zero clutter UI:** Plain floating typography on your wallpaper—no boxes, borders, or button bars.
- **Runs only when enabled:** Audio capture and detection start only when toggled on.
- **4-second audio recognition:** Captures system output via `ffmpeg` + PipeWire/PulseAudio (`pactl get-default-sink`).
- **Dual detection pipeline:**
  - **Gemini 2.5 Flash** audio recognition (optional, via `GEMINI_API_KEY` or `~/.config/illogical-impulse/gemini_api_key`).
  - **Shazam (`shazamio`)** + local **Ollama** title cleanup fallback (zero API key required).
- **Multi-provider lyrics + Romanization:** Searches `lrclib.net` and `syncedlyrics` (Musixmatch, NetEase, Megalobiz) with automatic plain-lyrics pacing fallback, and transliterates non-Latin scripts (Hindi, Punjabi, Japanese, Korean, etc.) via `anyascii`.
- **Two display modes (click lyrics to toggle):**
  - **Focus mode:** Highlighted active line with stepped fade on surrounding lines.
  - **Uniform scroll mode:** All ~9–10 visible lines at equal readability.
- **Auto-resync every 3 minutes** + MPRIS (`playerctl`) sync when available.

## Requirements
- Hyprland + Quickshell
- `python3`, `ffmpeg`, `pactl` (PipeWire/PulseAudio), `playerctl` (optional, for exact MPRIS sync)

## Installation
```bash
chmod +x install.sh
./install.sh
```

Copy `quickshell/LiveLyricsWidget.qml` into your Quickshell widgets directory (e.g. `~/.config/quickshell/<config>/modules/ii/background/widgets/livelyrics/LiveLyricsWidget.qml`) and register `liveLyrics` in `Config.qml` and `WidgetsLoader.qml`.

## Shortcuts (Hyprland)
| Action | Shortcut | IPC |
| --- | --- | --- |
| Toggle On / Off | `SUPER + ALT + L` | `qs ipc call liveLyrics toggle` |
| Resync (4s audio) | `SUPER + SHIFT + ALT + L` | `qs ipc call liveLyrics resync` |
| Toggle Focus / Scroll Format | `SUPER + ALT + Y` (or click widget) | `qs ipc call liveLyrics toggleFormat` |
| Toggle Always-on-Top Overlay / Wallpaper | `SUPER + ALT + O` | `qs ipc call liveLyrics toggleOverlay` |
| Nudge Timing `-0.5s` / `+0.5s` | `SUPER + ALT + ,` / `.` | `offsetMinus` / `offsetPlus` |

## License
MIT
