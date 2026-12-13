"""Base class for music sources.

A source runs in its own daemon thread, keeps ``self.musicdata`` up to date and
puts a dict of changed values on the queue it was given (``send_update``).
"""

import abc
import logging
import re
import threading

log = logging.getLogger(__name__)

MUSICDATA_INIT = {
    "state": "stop",
    "musicdatasource": "",
    "actPlayer": "",
    "renderer": "",
    "artist": "",
    "title": "",
    "album": "",
    "uri": "",
    "file": "",
    "coverurl": "",
    "encoding": "",
    "tracktype": "",
    "bitdepth": "",
    "bitrate": "",
    "samplerate": "",
    "outrate": "",
    "elapsed": 0,
    "length": 0,
    "channels": 0,
    "volume": -1,
    "mute": False,
    "repeat": False,
    "single": False,
    "random": False,
    "playlist_display": "",
    "playlist_position": 0,
    "playlist_length": 0,
    "stream": "",
    # values added by Jakub's pydPiper fork, used by the bundled pages
    "sample": 0,
    "bits": 0,
    "kbps": "",
    "chann": 0,
    # deprecated pydPiper names
    "current": 0,
    "duration": 0,
    "playlist_count": 0,
}

_FORMAT_RE = re.compile(r"(?P<bits>\d+)\s*/\s*(?P<rate>[\d.]+)\s*(?P<unit>[kM]?Hz)?(?:.*?(?P<ch>\d+)\s*ch)?", re.I)


def parse_audio_format(text):
    """Parse moOde style "FLAC 24/96 kHz, 2ch" / "PCM 16/44.1 kHz, 2ch" strings.

    Returns (encoding, bits, sample rate in kHz, channels); missing parts are "" / 0.
    """
    if not text:
        return "", 0, 0, 0
    enc = text.split()[0] if text.split() else ""
    m = _FORMAT_RE.search(text)
    if not m:
        return (enc if not enc[0].isdigit() else ""), 0, 0, 0
    bits = int(m.group("bits"))
    rate = float(m.group("rate"))
    unit = (m.group("unit") or "kHz").lower()
    if unit == "hz":
        rate /= 1000.0
    elif unit == "mhz":
        rate *= 1000.0
    ch = int(m.group("ch")) if m.group("ch") else 0
    if enc and enc[0].isdigit():
        enc = ""
    return enc, bits, _nice_rate(rate), ch


def parse_mpd_audio(audio):
    """Parse MPD's ``audio`` status field "44100:16:2" -> (bits, kHz, channels)."""
    try:
        rate, bits, ch = audio.split(":")
        bits = int(bits) if bits.isdigit() else bits  # "f" = float, "dsd" etc.
        return bits, _nice_rate(float(rate) / 1000.0), int(ch)
    except (AttributeError, ValueError):
        return 0, 0, 0


def parse_bitrate_kbps(text):
    """ "320 kbps" -> "320", "1.411 Mbps" -> "1411", "1411" -> "1411"."""
    if text is None:
        return ""
    m = re.match(r"\s*([\d.]+)\s*([kM]?)(?:bps)?", str(text), re.I)
    if not m:
        return ""
    v = float(m.group(1))
    if m.group(2).lower() == "m":
        v *= 1000
    elif m.group(2) == "" and v > 100000:  # plain bps
        v /= 1000
    return str(int(round(v))) if v else ""


def _nice_rate(khz):
    """44.1 -> 44.1, 48.0 -> 48 (int when whole)."""
    khz = round(khz, 1)
    return int(khz) if khz == int(khz) else khz


def channels_name(n):
    return {0: "", 1: "Mono", 2: "Stereo"}.get(n, "Multi")


class MusicSource(abc.ABC):
    name = "source"

    def __init__(self, queue, options=None):
        self.queue = queue
        self.options = dict(options or {})
        self.musicdata = dict(MUSICDATA_INIT)
        self.musicdata_prev = dict(self.musicdata)
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._run_safe, name=self.name, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def _run_safe(self):
        while not self.stop_event.is_set():
            try:
                self.run()
                return
            except Exception:  # noqa: BLE001 - keep the source alive whatever happens
                log.exception("Source %s crashed, restarting in 5 s", self.name)
                self.stop_event.wait(5)

    @abc.abstractmethod
    def run(self):
        """Monitor the music service until ``self.stop_event`` is set."""

    def finish_derived(self):
        """Fill in derived and backwards compatible values from the basic ones."""
        md = self.musicdata
        md["current"] = md["elapsed"]
        md["duration"] = md["length"]
        md["playlist_count"] = md["playlist_length"]
        md["chann"] = md["channels"]
        md["uri"] = md.get("file", "")
        if md["bits"] and md["sample"]:
            md["bitdepth"] = "{0} bits".format(md["bits"])
            md["samplerate"] = "{0} kHz".format(md["sample"])
            md["tracktype"] = " ".join(
                s for s in (md["encoding"], channels_name(md["channels"]),
                            "{0} bit".format(md["bits"]), "{0} kHz".format(md["sample"])) if s)
        else:
            md["bitdepth"] = md["samplerate"] = ""
            md["tracktype"] = md["encoding"] or md["actPlayer"]
        md["bitrate"] = "{0} kbps".format(md["kbps"]) if md["kbps"] else ""
        if md["stream"] == "webradio":
            md["playlist_display"] = "Radio"
        elif md["playlist_length"]:
            md["playlist_display"] = "{0}/{1}".format(md["playlist_position"], md["playlist_length"])
        else:
            md["playlist_display"] = ""

    def send_update(self):
        """Put the values that changed since the last call on the queue."""
        changed = {k: v for k, v in self.musicdata.items() if self.musicdata_prev.get(k, object()) != v}
        if changed:
            # Always send elapsed and state so the controller can resync its timer
            changed["elapsed"] = self.musicdata["elapsed"]
            changed["state"] = self.musicdata["state"]
            self.queue.put(changed)
            self.musicdata_prev = dict(self.musicdata)
