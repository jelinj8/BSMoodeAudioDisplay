"""Configuration file handling.

Sections: ``[display]``, ``[source]``, ``[system]``.  pydPiper style files
(``[DISPLAY] display_driver = ...``, ``[SOURCE] source_type = ...``) are also accepted.
"""

import configparser
import os

DEFAULT_PATHS = [
    "/etc/bsmoodedisplay/bsmoodedisplay.cfg",
    os.path.expanduser("~/.config/bsmoodedisplay/bsmoodedisplay.cfg"),
    "bsmoodedisplay.cfg",
]

DEFAULTS = {
    "display": {
        "driver": "luma_oled",
        "device": "ssd1306",
        "interface": "i2c",
        "i2c_port": "1",
        "i2c_address": "0x3C",
        "width": "128",
        "height": "64",
        "rotate": "0",
        "contrast": "",
        "pagefile": "oled_128x64_moode.py",
        "fps": "8",
    },
    "source": {
        "type": "moode",
        "currentsong": "/var/local/www/currentsong.txt",
        "mpd_host": "localhost",
        "mpd_port": "6600",
    },
    "system": {
        "timezone": "",
        "time24hour": "true",
        "temperature": "celsius",
        "loglevel": "info",
        "logfile": "",
        "startup_msg_duration": "3",
        "pages_dir": "/etc/bsmoodedisplay/pages",
    },
}

# pydPiper key -> (section, new key)
_LEGACY = {
    ("display", "display_driver"): "driver",
    ("display", "display_devicetype"): "device",
    ("display", "display_width"): "width",
    ("display", "display_height"): "height",
    ("display", "display_i2c_port"): "i2c_port",
    ("display", "display_i2c_address"): "i2c_address",
    ("display", "display_pin_rs"): "gpio_rs",
    ("display", "display_pin_e"): "gpio_e",
    ("source", "source_type"): "type",
    ("source", "mpd_server"): "mpd_host",
    ("source", "volumio_server"): "volumio_host",
}


class Config:
    def __init__(self, path=None):
        self.path = path
        self.data = {s: dict(v) for s, v in DEFAULTS.items()}
        if path is None:
            path = next((p for p in DEFAULT_PATHS if os.path.exists(p)), None)
            self.path = path
        if path:
            if not os.path.exists(path):
                raise FileNotFoundError("Config file {0} not found".format(path))
            self._read(path)

    def _read(self, path):
        cp = configparser.RawConfigParser(inline_comment_prefixes=("#", ";"))
        cp.optionxform = str.lower
        with open(path, encoding="utf-8") as f:
            cp.read_file(f)
        explicit_fps = False
        for section in cp.sections():
            s = section.lower()
            target = self.data.setdefault(s, {})
            for key, value in cp.items(section):
                key = _LEGACY.get((s, key), key)
                target[key] = value.strip()
                explicit_fps = explicit_fps or (s == "display" and key == "fps")
        # pydPiper: display_pin_d4..d7 -> gpio_data
        d = self.data["display"]
        pins = [d.pop("display_pin_d{0}".format(n), None) for n in (4, 5, 6, 7)]
        if all(pins) and "gpio_data" not in d:
            d["gpio_data"] = ",".join(pins)
        # pydPiper: several sources separated by ';' -> use the first one
        self.data["source"]["type"] = self.data["source"]["type"].split(";")[0].strip()
        # pydPiper's "animation_smoothing" was the delay between frames
        if "animation_smoothing" in d and not explicit_fps:
            try:
                d["fps"] = str(round(1.0 / float(d["animation_smoothing"]), 2))
            except (ValueError, ZeroDivisionError):
                pass

    def section(self, name):
        return self.data.setdefault(name, {})

    def get(self, section, key, default=None):
        v = self.data.get(section, {}).get(key)
        return default if v is None or v == "" else v

    def getint(self, section, key, default=0):
        v = self.get(section, key)
        return default if v is None else int(str(v), 0)

    def getfloat(self, section, key, default=0.0):
        v = self.get(section, key)
        return default if v is None else float(v)

    def getbool(self, section, key, default=False):
        v = self.get(section, key)
        return default if v is None else str(v).lower() in ("1", "true", "yes", "on")

    def set(self, section, key, value):
        if value is not None:
            self.data.setdefault(section, {})[key] = str(value)
