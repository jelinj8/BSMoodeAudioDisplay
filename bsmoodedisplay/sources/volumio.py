"""Volumio 2/3 source (community supported, untested by the author).

Polls Volumio's REST API ``http://<host>:<port>/api/v1/getState``.

Options (``[source]`` section): ``volumio_host`` (localhost), ``volumio_port``
(3000), ``volumio_poll`` (seconds, default 1).
"""

import json
import logging
import urllib.request

from .base import MusicSource, parse_bitrate_kbps

log = logging.getLogger(__name__)


def _num(v, default=0):
    try:
        return float(str(v).split()[0])
    except (TypeError, ValueError, IndexError):
        return default


class VolumioSource(MusicSource):
    name = "volumio"

    def __init__(self, queue, options=None):
        super().__init__(queue, options)
        o = self.options
        host = o.get("volumio_host") or "localhost"
        port = o.get("volumio_port") or 3000
        self.url = "http://{0}:{1}/api/v1/getState".format(host, port)
        self.poll = float(o.get("volumio_poll") or 1.0)
        self._warned = False

    def fetch(self):
        with urllib.request.urlopen(self.url, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))

    def run(self):
        while not self.stop_event.is_set():
            try:
                state = self.fetch()
                self._warned = False
            except (OSError, ValueError) as e:
                if not self._warned:
                    log.warning("Volumio API %s not available (%s); will keep retrying", self.url, e)
                    self._warned = True
                self.stop_event.wait(5)
                continue
            self.apply(state)
            self.send_update()
            self.stop_event.wait(self.poll)

    def apply(self, s):
        md = self.musicdata
        status = s.get("status", "stop")
        md["state"] = status if status in ("play", "pause", "stop") else "stop"
        md["title"] = s.get("title") or ""
        md["artist"] = s.get("artist") or ""
        md["album"] = s.get("album") or ""
        md["file"] = s.get("uri") or ""
        md["coverurl"] = s.get("albumart") or ""
        md["elapsed"] = int(_num(s.get("seek")) / 1000)
        md["length"] = int(_num(s.get("duration")))
        md["volume"] = int(_num(s.get("volume"), -1))
        md["mute"] = bool(s.get("mute"))
        md["repeat"] = bool(s.get("repeat"))
        md["random"] = bool(s.get("random"))
        md["single"] = bool(s.get("repeatSingle"))
        md["playlist_position"] = int(_num(s.get("position"), -1)) + 1
        md["playlist_length"] = 0
        service = s.get("service") or ""
        md["actPlayer"] = service or "Volumio"
        md["musicdatasource"] = "Volumio"
        md["stream"] = "webradio" if service == "webradio" or s.get("stream") is True else "not webradio"
        md["encoding"] = "webradio" if md["stream"] == "webradio" else (s.get("trackType") or "").upper()
        md["sample"] = _nice(_num(s.get("samplerate")))
        md["bits"] = int(_num(s.get("bitdepth")))
        md["channels"] = int(_num(s.get("channels"))) or (2 if md["bits"] else 0)
        md["kbps"] = parse_bitrate_kbps(s.get("bitrate"))
        self.finish_derived()


def _nice(v):
    v = round(v, 1)
    return int(v) if v == int(v) else v
