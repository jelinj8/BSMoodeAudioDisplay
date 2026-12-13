"""Plain MPD source (any MPD based player), using python-mpd2.

Options (``[source]`` section): ``mpd_host`` (localhost), ``mpd_port`` (6600),
``mpd_password``, ``mpd_poll`` (seconds between status polls, default 0.5).
"""

import logging

from .base import MusicSource, parse_bitrate_kbps, parse_mpd_audio

log = logging.getLogger(__name__)


class MpdConnection:
    """A python-mpd2 client that reconnects on demand."""

    def __init__(self, host="localhost", port=6600, password=None):
        self.host = host
        self.port = int(port)
        self.password = password or None
        self.client = None
        self._warned = False

    def _connect(self):
        import mpd

        client = mpd.MPDClient()
        client.timeout = 5
        client.connect(self.host, self.port)
        if self.password:
            client.password(self.password)
        self.client = client
        self._warned = False
        log.info("Connected to MPD at %s:%s", self.host, self.port)

    def query(self):
        """Return (status, currentsong) or None if MPD is not reachable."""
        try:
            if self.client is None:
                self._connect()
            return self.client.status(), self.client.currentsong()
        except Exception as e:  # noqa: BLE001 - connection refused, broken pipe, protocol errors
            if not self._warned:
                log.warning("MPD at %s:%s not available (%s); will keep retrying", self.host, self.port, e)
                self._warned = True
            self.close()
            return None

    def close(self):
        if self.client is not None:
            try:
                self.client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        self.client = None


def mpd_timing(status):
    """elapsed, length, playlist position and length from an MPD status dict."""
    try:
        elapsed = int(float(status.get("elapsed", 0)))
    except ValueError:
        elapsed = 0
    try:
        length = int(float(status.get("duration", 0)))
    except ValueError:
        length = 0
    if not length and ":" in status.get("time", ""):
        length = int(status["time"].split(":")[1] or 0)
    pos = int(status["song"]) + 1 if "song" in status else 0
    return elapsed, length, pos, int(status.get("playlistlength", 0))


class MpdSource(MusicSource):
    name = "mpd"

    def __init__(self, queue, options=None):
        super().__init__(queue, options)
        o = self.options
        self.conn = MpdConnection(o.get("mpd_host") or "localhost", o.get("mpd_port") or 6600, o.get("mpd_password"))
        self.poll = float(o.get("mpd_poll") or 0.5)

    def run(self):
        while not self.stop_event.is_set():
            result = self.conn.query()
            if result is None:
                self.stop_event.wait(5)
                continue
            self.apply(*result)
            self.send_update()
            self.stop_event.wait(self.poll)
        self.conn.close()

    def apply(self, status, song):
        md = self.musicdata
        state = status.get("state", "stop")
        md["state"] = state if state in ("play", "pause", "stop") else "stop"
        md["file"] = song.get("file", "")
        md["artist"] = _first(song.get("artist", ""))
        md["title"] = _first(song.get("title", ""))
        md["album"] = _first(song.get("album", ""))
        md["volume"] = int(status.get("volume", -1))
        md["repeat"] = status.get("repeat") == "1"
        md["random"] = status.get("random") == "1"
        md["single"] = status.get("single") == "1"
        md["elapsed"], md["length"], md["playlist_position"], md["playlist_length"] = mpd_timing(status)
        md["actPlayer"] = md["musicdatasource"] = "MPD"

        is_radio = md["file"].startswith(("http://", "https://"))
        md["stream"] = "webradio" if is_radio else "not webradio"
        if is_radio:
            md["encoding"] = "webradio"
            if not md["artist"]:
                md["artist"] = _first(song.get("name", ""))
        else:
            md["encoding"] = md["file"].rsplit(".", 1)[-1].upper() if "." in md["file"] else ""

        md["bits"], md["sample"], md["channels"] = parse_mpd_audio(status.get("audio"))
        md["kbps"] = parse_bitrate_kbps(status.get("bitrate"))
        self.finish_derived()


def _first(v):
    # Multi-valued tags come back as lists
    return v[0] if isinstance(v, list) and v else (v or "")
