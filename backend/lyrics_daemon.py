#!/usr/bin/env python3
"""Live Lyrics Daemon: captures 4s system audio, detects song via LLM/Shazam, fetches synced LRC lyrics, and streams active lines as JSON."""

import asyncio
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

import requests
from anyascii import anyascii
from shazamio import Shazam

GEMINI_KEY_FILE = Path.home() / ".config/illogical-impulse/gemini_api_key"
LRC_LINE_RE = re.compile(r"\[(\d{2}):(\d{2})\.(\d{2,3})\](.*)")


def emit(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False)
    print(line, flush=True)
    try:
        with open("/tmp/livelyrics.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
    except Exception:
        pass


def get_monitor_source() -> str:
    try:
        sink = subprocess.check_output(["pactl", "get-default-sink"], text=True, timeout=2).strip()
        if sink:
            return f"{sink}.monitor"
    except Exception:
        pass
    return "default"


def capture_audio(seconds: int = 4) -> Optional[str]:
    monitor = get_monitor_source()
    fd, wav_path = tempfile.mkstemp(prefix="livelyrics_", suffix=".wav")
    os.close(fd)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "pulse", "-i", monitor,
        "-t", str(seconds), "-ac", "1", "-ar", "16000", wav_path,
    ]
    try:
        subprocess.run(cmd, check=True, timeout=seconds + 5)
        if os.path.getsize(wav_path) > 1000:
            return wav_path
    except Exception:
        pass
    if os.path.exists(wav_path):
        os.unlink(wav_path)
    return None


def get_gemini_key() -> Optional[str]:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        return key.strip()
    if GEMINI_KEY_FILE.exists():
        val = GEMINI_KEY_FILE.read_text().strip()
        if val:
            return val
    return None


def detect_via_gemini(wav_path: str, api_key: str) -> Optional[dict]:
    try:
        audio_b64 = base64.b64encode(Path(wav_path).read_bytes()).decode("ascii")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        body = {
            "contents": [{
                "parts": [
                    {"inline_data": {"mime_type": "audio/wav", "data": audio_b64}},
                    {"text": "Identify the exact song title and artist in this audio clip. Reply ONLY with JSON: {\"title\": \"...\", \"artist\": \"...\"}. If unsure or silent, reply {\"title\": \"\", \"artist\": \"\"}."}
                ]
            }],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}
        }
        r = requests.post(url, json=body, timeout=15)
        r.raise_for_status()
        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        info = json.loads(txt)
        if info.get("title"):
            return {"title": info["title"].strip(), "artist": info.get("artist", "").strip(), "offset_ms": 0, "source": "gemini"}
    except Exception:
        pass
    return None


async def detect_via_shazam(wav_path: str) -> Optional[dict]:
    try:
        shazam = Shazam()
        out = await shazam.recognize(wav_path)
        track = out.get("track")
        if not track:
            return None
        offset_sec = 0.0
        for m in out.get("matches", []):
            if "offset" in m:
                offset_sec = float(m["offset"])
                break
        return {
            "title": track.get("title", "").strip(),
            "artist": track.get("subtitle", "").strip(),
            "offset_ms": int(offset_sec * 1000),
            "source": "shazam",
        }
    except Exception:
        return None


def clean_title_with_ollama(title: str, artist: str) -> tuple[str, str]:
    """Use local Ollama if running to strip noise like '(Official Video)' or 'feat.' for cleaner lyric lookup."""
    try:
        r = requests.post(
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": "qwen2.5-coder:3b",
                "prompt": f"Clean this song metadata for lyrics search by removing '(Official Video)', '[Lyrics]', etc. Reply ONLY JSON {{\"title\":\"...\",\"artist\":\"...\"}}.\nTitle: {title}\nArtist: {artist}",
                "stream": False,
                "format": "json",
            },
            timeout=3,
        )
        if r.ok:
            data = json.loads(r.json().get("response", "{}"))
            return data.get("title") or title, data.get("artist") or artist
    except Exception:
        pass
    cleaned_title = re.sub(r"\s*[\(\[].*?[\)\]]", "", title).strip()
    return cleaned_title or title, artist


_DEV_CONS = {
    "क":"k","ख":"kh","ग":"g","घ":"gh","ङ":"ng","च":"ch","छ":"chh","ज":"j","झ":"jh","ञ":"ny",
    "ट":"t","ठ":"th","ड":"d","ढ":"dh","ण":"n","त":"t","थ":"th","द":"d","ध":"dh","न":"n",
    "प":"p","फ":"ph","ब":"b","भ":"bh","म":"m","य":"y","र":"r","ल":"l","व":"v",
    "श":"sh","ष":"sh","स":"s","ह":"h","क़":"q","ख़":"kh","ग़":"gh","ज़":"z","ड़":"r","ढ़":"rh","फ़":"f",
}
_DEV_VOWEL = {
    "अ":"a","आ":"aa","इ":"i","ई":"ee","उ":"u","ऊ":"oo","ऋ":"ri","ए":"e","ऐ":"ai","ओ":"o","औ":"au",
}
_DEV_MATRA = {
    "ा":"aa","ि":"i","ी":"ee","ु":"u","ू":"oo","ृ":"ri","े":"e","ै":"ai","ो":"o","ौ":"au","ं":"n","ँ":"n","ः":"h",
}


def _devanagari_to_roman(text: str) -> str:
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        # Handle nukta (e.g. फ + ़ -> फ़)
        if i + 1 < n and text[i + 1] == "\u093c" and (ch + "\u093c") in _DEV_CONS:
            ch = ch + "\u093c"
            i += 1
        if ch in _DEV_CONS:
            out.append(_DEV_CONS[ch])
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == "\u094d":  # halant
                i += 1
            elif nxt in _DEV_MATRA:
                pass
            elif nxt == "" or not ("\u0900" <= nxt <= "\u097f"):
                pass  # word-final schwa deletion
            else:
                out.append("a")
        elif ch in _DEV_VOWEL:
            out.append(_DEV_VOWEL[ch])
        elif ch in _DEV_MATRA:
            out.append(_DEV_MATRA[ch])
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def romanize_line(text: str) -> str:
    if not any(ord(c) > 127 for c in text):
        return text
    if any("\u0900" <= c <= "\u097f" for c in text):
        text = _devanagari_to_roman(text)
    out = anyascii(text) if any(ord(c) > 127 for c in text) else text
    return re.sub(r"\s+", " ", out).strip() or text


def parse_lrc(lrc_text: str) -> list[tuple[int, str]]:
    lines = []
    for raw in lrc_text.splitlines():
        m = LRC_LINE_RE.match(raw.strip())
        if not m:
            continue
        mins, secs, frac, text = m.groups()
        ms = int(frac.ljust(3, "0")[:3])
        ts_ms = (int(mins) * 60 + int(secs)) * 1000 + ms
        txt = romanize_line(text.strip())
        if txt:
            lines.append((ts_ms, txt))
    lines.sort(key=lambda x: x[0])
    return lines


def _primary_artist(artist: str) -> str:
    return re.split(r"\s*(?:,|&|feat\.?|ft\.?|x)\s*", artist, maxsplit=1, flags=re.IGNORECASE)[0].strip()


def _plain_to_timed(plain_text: str, duration_sec: float = 210.0) -> list[tuple[int, str]]:
    raw_lines = [romanize_line(ln.strip()) for ln in plain_text.splitlines() if ln.strip()]
    if not raw_lines:
        return []
    step_ms = max(2500, int((duration_sec * 1000 * 0.85) / len(raw_lines)))
    return [(5000 + i * step_ms, ln) for i, ln in enumerate(raw_lines)]


def _script_score(text: str) -> int:
    if not any(ord(c) > 127 for c in text):
        return 3  # Already Latin/English
    if any("\u0900" <= c <= "\u0a7f" for c in text):
        return 2  # Devanagari / Gurmukhi (explicit vowels)
    return 1      # Urdu/Arabic/other


def _artist_matches(cand_artist: str, primary: str, full: str) -> bool:
    if not primary:
        return True
    c, p, f = cand_artist.lower(), primary.lower(), full.lower()
    return p in c or c in p or c in f


def fetch_synced_lyrics(title: str, artist: str) -> list[tuple[int, str]]:
    primary = _primary_artist(artist)
    best_synced: Optional[tuple[int, str]] = None
    best_plain: Optional[tuple[int, str, float]] = None

    def consider_synced(raw: str) -> None:
        nonlocal best_synced
        sc = _script_score(raw)
        if best_synced is None or sc > best_synced[0]:
            best_synced = (sc, raw)

    def consider_plain(raw: str, dur: float) -> None:
        nonlocal best_plain
        sc = _script_score(raw)
        if best_plain is None or sc > best_plain[0]:
            best_plain = (sc, raw, dur)

    for t, a in [(title, artist), (title, primary)]:
        try:
            r = requests.get(
                "https://lrclib.net/api/get",
                params={"track_name": t, "artist_name": a},
                timeout=8,
            )
            if r.ok:
                data = r.json()
                if data.get("syncedLyrics"):
                    consider_synced(data["syncedLyrics"])
                elif data.get("plainLyrics"):
                    consider_plain(data["plainLyrics"], float(data.get("duration") or 210))
        except Exception:
            pass

    for q in [f"{title} {primary}".strip(), title]:
        try:
            r = requests.get("https://lrclib.net/api/search", params={"q": q}, timeout=8)
            if r.ok:
                for item in r.json():
                    if not _artist_matches(item.get("artistName", ""), primary, artist):
                        continue
                    if item.get("syncedLyrics"):
                        consider_synced(item["syncedLyrics"])
                    elif item.get("plainLyrics"):
                        consider_plain(item["plainLyrics"], float(item.get("duration") or 210))
        except Exception:
            pass
        if best_synced and best_synced[0] >= 2:
            break

    if best_synced:
        return parse_lrc(best_synced[1])

    # Multi-provider fallback (Musixmatch, NetEase, Megalobiz, etc.)
    try:
        import syncedlyrics
        lrc = syncedlyrics.search(f"{title} {primary}".strip(), synced_only=True)
        if lrc:
            parsed = parse_lrc(lrc)
            if parsed:
                return parsed
        if not best_plain:
            plain = syncedlyrics.search(f"{title} {primary}".strip(), plain_only=True)
            if plain:
                consider_plain(plain, 210.0)
    except Exception:
        pass

    if best_plain:
        return _plain_to_timed(best_plain[1], best_plain[2])
    return []


def get_mpris_metadata() -> Optional[dict]:
    try:
        status = subprocess.check_output(["playerctl", "status"], text=True, timeout=1).strip()
        if status != "Playing":
            return None
        title = subprocess.check_output(["playerctl", "metadata", "title"], text=True, timeout=1).strip()
        artist = subprocess.check_output(["playerctl", "metadata", "artist"], text=True, timeout=1).strip()
        pos_s = float(subprocess.check_output(["playerctl", "position"], text=True, timeout=1).strip())
        if title:
            return {"title": title, "artist": artist, "offset_ms": int(pos_s * 1000), "source": "mpris"}
    except Exception:
        pass
    return None


def get_mpris_position_ms(expected_title: str) -> Optional[int]:
    try:
        status = subprocess.check_output(["playerctl", "status"], text=True, timeout=1).strip()
        if status != "Playing":
            return None
        title = subprocess.check_output(["playerctl", "metadata", "title"], text=True, timeout=1).strip()
        if expected_title.lower() in title.lower() or title.lower() in expected_title.lower():
            pos_s = float(subprocess.check_output(["playerctl", "position"], text=True, timeout=1).strip())
            return int(pos_s * 1000)
    except Exception:
        pass
    return None


class LyricsController:
    def __init__(self) -> None:
        self.resync_event = threading.Event()
        self.stop_event = threading.Event()
        self.user_offset_ms = 9000
        self.resync_event.set()

    def listen_stdin(self) -> None:
        for line in sys.stdin:
            cmd = line.strip()
            if cmd == "resync":
                self.resync_event.set()
            elif cmd == "stop":
                self.stop_event.set()
                self.resync_event.set()
                break
            elif cmd.startswith("offset:"):
                try:
                    self.user_offset_ms += int(cmd.split(":", 1)[1])
                except ValueError:
                    pass


def run_daemon() -> None:
    ctrl = LyricsController()
    threading.Thread(target=ctrl.listen_stdin, daemon=True).start()

    lyrics: list[tuple[int, str]] = []
    song_title = ""
    song_artist = ""
    anchor_time = 0.0
    anchor_pos_ms = 0
    last_sync_time = 0.0
    last_idx = -2

    while not ctrl.stop_event.is_set():
        if ctrl.resync_event.is_set():
            ctrl.resync_event.clear()
            emit({"status": "listening", "song": "", "artist": "", "prev": "", "current": "Listening to audio (4s)...", "next": "", "offsetMs": ctrl.user_offset_ms})
            t0 = time.monotonic()
            wav_path = capture_audio(4)
            if not wav_path:
                emit({"status": "error", "song": "", "artist": "", "prev": "", "current": "No audio captured", "next": "", "offsetMs": ctrl.user_offset_ms})
                time.sleep(2)
                continue

            emit({"status": "detecting", "song": "", "artist": "", "prev": "", "current": "Detecting song...", "next": "", "offsetMs": ctrl.user_offset_ms})
            info = None
            gem_key = get_gemini_key()
            if gem_key:
                info = detect_via_gemini(wav_path, gem_key)
            if not info:
                info = asyncio.run(detect_via_shazam(wav_path))
            if not info:
                info = get_mpris_metadata()
            if os.path.exists(wav_path):
                os.unlink(wav_path)

            if not info:
                emit({"status": "idle", "song": "", "artist": "", "prev": "", "current": "No song recognized. Click Resync.", "next": "", "offsetMs": ctrl.user_offset_ms})
                lyrics = []
                continue

            song_title, song_artist = clean_title_with_ollama(info["title"], info["artist"])
            emit({"status": "fetching", "song": song_title, "artist": song_artist, "prev": "", "current": f"Fetching lyrics for {song_title}...", "next": "", "offsetMs": ctrl.user_offset_ms})
            lyrics = fetch_synced_lyrics(song_title, song_artist)
            if not lyrics:
                emit({"status": "nolyrics", "song": song_title, "artist": song_artist, "prev": "", "current": "No synced lyrics found", "next": "", "offsetMs": ctrl.user_offset_ms})
                continue

            anchor_time = t0 + 4.0
            anchor_pos_ms = info.get("offset_ms", 0)
            last_sync_time = time.monotonic()

            mpris_ms = get_mpris_position_ms(song_title)
            init_pos_ms = mpris_ms if mpris_ms is not None else (
                anchor_pos_ms + int((time.monotonic() - anchor_time) * 1000) + ctrl.user_offset_ms
            )
            init_idx = -1
            for i, (ts, _) in enumerate(lyrics):
                if ts <= init_pos_ms:
                    init_idx = i
                else:
                    break
            last_idx = init_idx
            emit({
                "status": "synced_init",
                "song": song_title,
                "artist": song_artist,
                "lines": [txt for _, txt in lyrics],
                "currentIndex": init_idx,
                "offsetMs": ctrl.user_offset_ms,
            })

        if lyrics:
            if time.monotonic() - last_sync_time >= 180.0:
                ctrl.resync_event.set()
                continue
            mpris_ms = get_mpris_position_ms(song_title)
            if mpris_ms is not None:
                pos_ms = mpris_ms
            else:
                pos_ms = anchor_pos_ms + int((time.monotonic() - anchor_time) * 1000) + ctrl.user_offset_ms

            idx = -1
            for i, (ts, _) in enumerate(lyrics):
                if ts <= pos_ms:
                    idx = i
                else:
                    break

            if idx != last_idx:
                last_idx = idx
                emit({
                    "status": "synced",
                    "song": song_title,
                    "artist": song_artist,
                    "currentIndex": idx,
                    "offsetMs": ctrl.user_offset_ms,
                })

        time.sleep(0.2)


if __name__ == "__main__":
    run_daemon()
