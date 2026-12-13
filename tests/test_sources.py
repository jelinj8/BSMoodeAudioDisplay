import json
import os
import queue

import pytest

from bsmoodedisplay.sources.base import parse_audio_format, parse_bitrate_kbps, parse_mpd_audio
from bsmoodedisplay.sources.moode import MoodeSource, parse_currentsong, renderer_name
from bsmoodedisplay.sources.mpd import MpdSource
from bsmoodedisplay.sources.volumio import VolumioSource

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def moode(name, status=None):
    src = MoodeSource(queue.Queue(), {"use_mpd": "no"})
    src.apply(parse_currentsong(read(name)), status)
    return src.musicdata


@pytest.mark.parametrize("text,expected", [
    ("FLAC 16/44.1 kHz, 2ch", ("FLAC", 16, 44.1, 2)),
    ("PCM 24/96 kHz, 2ch", ("PCM", 24, 96, 2)),
    ("DSD 1/2822.4 kHz, 2ch", ("DSD", 1, 2822.4, 2)),
    ("ALAC", ("ALAC", 0, 0, 0)),
    ("", ("", 0, 0, 0)),
])
def test_parse_audio_format(text, expected):
    assert parse_audio_format(text) == expected


def test_parse_bitrate_and_mpd_audio():
    assert parse_bitrate_kbps("320 kbps") == "320"
    assert parse_bitrate_kbps("1.411 Mbps") == "1411"
    assert parse_bitrate_kbps("") == ""
    assert parse_bitrate_kbps("0 bps") == ""
    assert parse_mpd_audio("44100:16:2") == (16, 44.1, 2)
    assert parse_mpd_audio("96000:24:2") == (24, 96, 2)
    assert parse_mpd_audio(None) == (0, 0, 0)


def test_renderer_name():
    assert renderer_name("AirPlay Active") == "AirPlay"
    assert renderer_name("Analog Input Active") == "Analog Input"
    assert renderer_name("NAS/Music/Some Active") == ""
    assert renderer_name("song.flac") == ""


def test_moode_track():
    md = moode("currentsong_play.txt")
    assert md["title"] == "Nicotine & Gravy"  # HTML unescaped
    assert md["file"].endswith("Nicotine & Gravy.flac")
    assert md["state"] == "play"
    assert (md["elapsed"], md["length"]) == (75, 254)
    assert (md["bits"], md["sample"], md["channels"], md["kbps"]) == (16, 44.1, 2, "1411")
    assert md["volume"] == 40 and md["mute"] is False
    assert md["actPlayer"] == "MPD" and md["renderer"] == ""
    assert md["encoding"] == "FLAC"
    assert md["tracktype"] == "FLAC Stereo 16 bit 44.1 kHz"


def test_moode_track_with_mpd_status():
    status = {"state": "play", "elapsed": "76.3", "duration": "254.1", "song": "2", "playlistlength": "11",
              "audio": "44100:16:2", "bitrate": "1411", "random": "1"}
    md = moode("currentsong_play.txt", status)
    assert (md["elapsed"], md["length"]) == (76, 254)
    assert (md["playlist_position"], md["playlist_length"]) == (3, 11)
    assert md["random"] is True
    assert md["playlist_display"] == "3/11"



def test_moode_mpd_overrides_stale_file():
    # The file still says play/volume 40 for the old track; MPD already moved on
    status = {"state": "pause", "volume": "45", "elapsed": "3.0", "duration": "180.0", "song": "3",
              "playlistlength": "11", "audio": "96000:24:2"}
    song = {"file": "NAS/Music/Other/02 Next Song.flac", "title": "Next Song", "artist": "Someone",
            "album": "Other"}
    src = MoodeSource(queue.Queue(), {"use_mpd": "no"})
    src.apply(parse_currentsong(read("currentsong_play.txt")), status, song)
    md = src.musicdata
    assert md["state"] == "pause"
    assert md["volume"] == 45
    assert (md["title"], md["artist"], md["album"]) == ("Next Song", "Someone", "Other")
    assert md["encoding"] == "FLAC"
    assert (md["bits"], md["sample"], md["length"]) == (24, 96, 180)


def test_moode_mpd_volume_ignored_when_fixed_or_muted():
    src = MoodeSource(queue.Queue(), {"use_mpd": "no"})
    src.apply(parse_currentsong(read("currentsong_play.txt")), {"state": "play", "volume": "-1"})
    assert src.musicdata["volume"] == 40
    src.apply(parse_currentsong(read("currentsong_pause.txt")), {"state": "pause", "volume": "0"})
    assert src.musicdata["mute"] is True and src.musicdata["volume"] != 0


def test_moode_radio():
    md = moode("currentsong_radio.txt")
    assert md["stream"] == "webradio"
    assert md["encoding"] == "webradio"
    assert md["album"] == "Radio Example FM"
    assert md["kbps"] == "128"
    assert md["bits"] == 16  # from outrate
    assert md["playlist_display"] == "Radio"


def test_moode_airplay():
    md = moode("currentsong_airplay.txt")
    assert md["renderer"] == "AirPlay"
    assert md["actPlayer"] == "AirPlay"
    assert md["state"] == "play"
    assert md["title"] == "Do Right Woman, Do Right Man"
    assert md["elapsed"] == 0 and md["length"] == 0


def test_moode_bluetooth_without_metadata():
    md = moode("currentsong_bluetooth.txt")
    assert md["actPlayer"] == "Bluetooth"
    assert md["title"] == "Bluetooth"
    assert (md["bits"], md["sample"]) == (16, 48)


def test_moode_pause_and_mute():
    md = moode("currentsong_pause.txt")
    assert md["state"] == "pause"
    assert md["mute"] is True


def test_moode_file_watch(tmp_path):
    path = tmp_path / "currentsong.txt"
    path.write_text(read("currentsong_play.txt"), encoding="utf-8")
    q = queue.Queue()
    src = MoodeSource(q, {"use_mpd": "no", "currentsong": str(path)})
    assert src.read_file() is True
    assert src.read_file() is False  # unchanged
    src.apply(src.file_data)
    src.send_update()
    first = q.get_nowait()
    assert first["title"] == "Nicotine & Gravy"

    # moOde writes a temp file and renames it over the old one
    tmp = tmp_path / "currentsong.tmp"
    tmp.write_text(read("currentsong_airplay.txt"), encoding="utf-8")
    os.replace(tmp, path)
    assert src.read_file() is True
    src.apply(src.file_data)
    src.send_update()
    second = q.get_nowait()
    assert second["actPlayer"] == "AirPlay"
    assert "album" in second and "volume" not in second  # only changed values (+ elapsed/state)


def test_moode_missing_file(tmp_path):
    src = MoodeSource(queue.Queue(), {"use_mpd": "no", "currentsong": str(tmp_path / "nope.txt")})
    assert src.read_file() is False


def test_mpd_source_mapping():
    src = MpdSource(queue.Queue(), {})
    src.apply({"state": "play", "volume": "55", "elapsed": "10.2", "duration": "200.0", "song": "0",
               "playlistlength": "4", "audio": "96000:24:2", "bitrate": "2304"},
              {"file": "Music/a.flac", "title": "T", "artist": ["A1", "A2"], "album": "Al"})
    md = src.musicdata
    assert md["artist"] == "A1"
    assert (md["elapsed"], md["length"], md["playlist_position"]) == (10, 200, 1)
    assert (md["bits"], md["sample"], md["kbps"]) == (24, 96, "2304")
    assert md["encoding"] == "FLAC"


def test_volumio_mapping():
    src = VolumioSource(queue.Queue(), {})
    src.apply(json.loads(read("volumio_state.json")))
    md = src.musicdata
    assert md["state"] == "play"
    assert (md["elapsed"], md["length"], md["playlist_position"]) == (75, 254, 3)
    assert (md["bits"], md["sample"], md["channels"]) == (16, 44.1, 2)
    assert md["encoding"] == "FLAC"
    assert md["title"] == "Nicotine & Gravy"
