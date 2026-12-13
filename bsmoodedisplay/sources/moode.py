"""moOde audio player source.

Reads the metadata file moOde publishes (``/var/local/www/currentsong.txt``).
moOde only writes it when the "Metadata file" option is on
(Configure > Audio > MPD options > Metadata file).  It reports renderers
too (AirPlay, Spotify Connect, Bluetooth, Squeezelite, ...), which MPD can't see.

moOde rewrites the file only every few seconds (its worker loop runs every
3 s), so MPD, which answers immediately, also supplies the parts that change
on a key press while MPD plays: state, volume and, until the file catches up
with a track change, title/artist/album.  Besides that MPD gives the playlist
position and length, the exact elapsed time, and its ``audio`` format as a
fallback.  While a renderer is active only the file is used.

Options (``[source]`` section):

``currentsong``  path of the metadata file (default /var/local/www/currentsong.txt)
``poll``         seconds between checks of the file (default 0.25)
``use_mpd``      yes/no (default yes)
``mpd_host``, ``mpd_port``, ``mpd_password``, ``mpd_poll`` (default 0.25)
"""

import html
import logging
import os
import time

from .base import MusicSource, parse_audio_format, parse_bitrate_kbps, parse_mpd_audio
from .mpd import MpdConnection, _first, mpd_timing

log = logging.getLogger(__name__)

DEFAULT_PATH = "/var/local/www/currentsong.txt"
RENDERER_SUFFIX = " Active"

# moOde writes file=<name> Active while a renderer has the audio device.
# Map those names to friendlier actPlayer values; unknown names pass through.
RENDERERS = {
    "AirPlay": "AirPlay",
    "Spotify": "Spotify",
    "Soloist": "Spotify",
    "Qobuz": "Qobuz",
    "Squeezelite": "Squeezelite",
    "Roonbridge": "Roon",
    "RoonBridge": "Roon",
    "Bluetooth": "Bluetooth",
    "Plexamp": "Plexamp",
    "UPnP": "UPnP",
    "Deezer": "Deezer",
}


def parse_currentsong(text):
    """Parse the key=value lines of currentsong.txt into a dict (values HTML-unescaped)."""
    d = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        # moOde HTML-escapes every value except file
        d[k] = v if k == "file" else html.unescape(v)
    return d


def renderer_name(file_value):
    """'AirPlay Active' -> 'AirPlay', 'Analog Input Active' -> 'Analog Input', else ''."""
    if file_value.endswith(RENDERER_SUFFIX) and "/" not in file_value:
        return file_value[: -len(RENDERER_SUFFIX)].strip()
    return ""


def _int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


class MoodeSource(MusicSource):
    name = "moode"

    def __init__(self, queue, options=None):
        super().__init__(queue, options)
        o = self.options
        self.path = o.get("currentsong") or DEFAULT_PATH
        self.poll = float(o.get("poll") or 0.25)
        use_mpd = str(o.get("use_mpd", "yes")).lower() not in ("0", "no", "false", "off")
        self.mpd = MpdConnection(o.get("mpd_host") or "localhost", o.get("mpd_port") or 6600,
                                 o.get("mpd_password")) if use_mpd else None
        self.mpd_poll = float(o.get("mpd_poll") or 0.25)
        self.file_data = {}
        self._stamp = None
        self._next_mpd = 0
        self._mpd_status = None
        self._mpd_song = None
        self._warned_missing = False

    # ---------------------------------------------------------------- loop
    def run(self):
        while not self.stop_event.is_set():
            changed = self.read_file()
            now = time.monotonic()
            if self.mpd is not None and (changed or now >= self._next_mpd):
                self._next_mpd = now + self.mpd_poll
                result = self.mpd.query()
                status, song = result if result else (None, None)
                changed = changed or status != self._mpd_status or song != self._mpd_song
                self._mpd_status, self._mpd_song = status, song
            if changed:
                self.apply(self.file_data, self._mpd_status, self._mpd_song)
                self.send_update()
            self.stop_event.wait(self.poll)
        if self.mpd is not None:
            self.mpd.close()

    def read_file(self):
        """Re-read the file if it changed.  Returns True if new data was read."""
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            if not self._warned_missing:
                log.warning("%s not found. Enable Configure > Audio > Metadata file in moOde.", self.path)
                self._warned_missing = True
            return False
        stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        if stamp == self._stamp:
            return False
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError as e:
            log.debug("Cannot read %s: %s", self.path, e)
            return False
        self._stamp = stamp
        self._warned_missing = False
        self.file_data = parse_currentsong(text)
        return True

    # ---------------------------------------------------------------- mapping
    def apply(self, f, status=None, song=None):
        """Build musicdata from the parsed file (``f``) and optional MPD status and currentsong dicts."""
        md = self.musicdata
        file_value = f.get("file", "")
        renderer = renderer_name(file_value)

        md["file"] = file_value
        md["artist"] = f.get("artist", "")
        md["album"] = f.get("album", "")
        md["title"] = f.get("title", "")
        md["coverurl"] = f.get("coverurl", "")
        md["outrate"] = f.get("outrate", "")
        if "volume" in f:
            md["volume"] = _int(f["volume"], -1)
        md["mute"] = f.get("mute", "0") not in ("0", "", "no")
        md["musicdatasource"] = "moOde"

        encoded = f.get("encoded", "")
        enc, bits, sample, ch = parse_audio_format(encoded)
        if not bits:
            # Fall back to the output format (always present, also for renderers)
            _, bits, sample, ch2 = parse_audio_format(md["outrate"])
            ch = ch or ch2
        md["kbps"] = parse_bitrate_kbps(f.get("bitrate", ""))

        if renderer:
            md["renderer"] = renderer
            md["actPlayer"] = RENDERERS.get(renderer, renderer)
            md["state"] = "stop" if md["outrate"].lower().startswith("not playing") else "play"
            md["stream"] = "renderer"
            md["encoding"] = enc
            if not md["title"]:
                md["title"] = md["actPlayer"]
            md["elapsed"] = md["length"] = 0
            md["playlist_position"] = md["playlist_length"] = 0
        else:
            md["renderer"] = ""
            md["actPlayer"] = "MPD"
            state = f.get("state", "stop")
            md["state"] = state if state in ("play", "pause", "stop") else "stop"
            is_radio = file_value.startswith(("http://", "https://"))
            md["stream"] = "webradio" if is_radio else "not webradio"
            md["encoding"] = "webradio" if is_radio else (enc or (file_value.rsplit(".", 1)[-1].upper() if "." in file_value else ""))
            md["elapsed"] = _int(f.get("elapsed"))
            md["length"] = _int(f.get("duration"))
            md["playlist_position"] = md["playlist_length"] = 0

            if status:
                # MPD is current, the file can be up to one moOde worker cycle (3 s) old
                state = status.get("state", "stop")
                md["state"] = state if state in ("play", "pause", "stop") else "stop"
                vol = _int(status.get("volume"), -1)
                if vol >= 0 and not md["mute"]:  # -1: fixed volume; while muted keep moOde's level
                    md["volume"] = vol
                if song and song.get("file") and song["file"] != file_value:
                    # Track changed and the file has not caught up yet
                    md["file"] = file_value = song["file"]
                    is_radio = file_value.startswith(("http://", "https://"))
                    md["stream"] = "webradio" if is_radio else "not webradio"
                    md["title"] = _first(song.get("title", "")) or os.path.basename(file_value)
                    md["artist"] = _first(song.get("artist", "")) or (_first(song.get("name", "")) if is_radio else "")
                    md["album"] = _first(song.get("album", ""))
                    md["encoding"] = "webradio" if is_radio else (file_value.rsplit(".", 1)[-1].upper() if "." in file_value else "")
                    md["kbps"] = ""
                    md["length"] = 0
                    bits = 0
                elapsed, length, pos, plen = mpd_timing(status)
                md["elapsed"] = elapsed
                md["length"] = length or md["length"]
                md["playlist_position"], md["playlist_length"] = pos, plen
                md["repeat"] = status.get("repeat") == "1"
                md["random"] = status.get("random") == "1"
                md["single"] = status.get("single") == "1"
                if not bits:
                    bits, sample, ch = parse_mpd_audio(status.get("audio"))
                if not md["kbps"]:
                    md["kbps"] = parse_bitrate_kbps(status.get("bitrate"))

        md["bits"], md["sample"], md["channels"] = bits, sample, ch
        self.finish_derived()
