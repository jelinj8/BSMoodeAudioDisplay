import os
import shutil
import threading
import time

from PIL import Image

from bsmoodedisplay.__main__ import build_config, parse_args
from bsmoodedisplay.app import App
from bsmoodedisplay.config import Config
from bsmoodedisplay.drivers import create_driver
from bsmoodedisplay.drivers.terminal import TerminalDriver

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def test_legacy_pydpiper_config(tmp_path):
    p = tmp_path / "pydPiper.cfg"
    p.write_text(
        "[DISPLAY]\ndisplay_driver = luma_i2c\ndisplay_devicetype = ssd1309\ndisplay_width = 128\n"
        "display_height = 64\nanimation_smoothing = 0.15\ndisplay_i2c_address = 0x3C\n"
        "[SOURCE]\nsource_type = moode;mpd\nmpd_server = localhost\n[SYSTEM]\ntimezone = Europe/Prague\n",
        encoding="utf-8")
    cfg = Config(str(p))
    assert cfg.get("display", "driver") == "luma_i2c"
    assert cfg.get("display", "device") == "ssd1309"
    assert cfg.getint("display", "i2c_address") == 0x3C
    assert cfg.getfloat("display", "fps") == 6.67
    assert cfg.get("source", "type") == "moode"
    assert cfg.get("system", "timezone") == "Europe/Prague"


def test_cli_overrides(tmp_path):
    p = tmp_path / "a.cfg"
    p.write_text("[display]\ndevice = ssd1306\n", encoding="utf-8")
    cfg = build_config(parse_args(["-c", str(p), "--device", "ssd1309", "--no-mpd", "-p", "x.py"]))
    assert cfg.get("display", "device") == "ssd1309"
    assert cfg.get("display", "pagefile") == "x.py"
    assert cfg.get("source", "use_mpd") == "no"


def test_luma_driver_with_dummy_device():
    # luma.core's dummy device stands in for hardware
    from bsmoodedisplay.drivers.luma import _LumaDriver

    class Dummy(_LumaDriver):
        family = "luma.core.device"
        default_device = "dummy"

        def make_serial(self):
            return None

    d = Dummy(128, 64, {"device": "dummy", "device_mode": "1", "contrast": "0"})
    img = Image.new("1", (128, 64))
    img.putpixel((5, 5), 1)
    d.update(img)
    assert d.device.image.getpixel((5, 5))


def test_driver_registry_by_class_path():
    d = create_driver("bsmoodedisplay.drivers.terminal:TerminalDriver", 16, 8, {})
    assert isinstance(d, TerminalDriver)
    text = d.render(Image.new("1", (16, 8), 1))
    assert "█" in text


def test_app_end_to_end(tmp_path):
    song = tmp_path / "currentsong.txt"
    shutil.copy(os.path.join(FIX, "currentsong_play.txt"), song)
    out = tmp_path / "frame.png"
    cfgfile = tmp_path / "test.cfg"
    cfgfile.write_text(
        "[display]\ndriver = image\nimage_path = {0}\nimage_scale = 1\nfps = 20\npagefile = oled_128x64_moode.py\n"
        "[source]\ntype = moode\ncurrentsong = {1}\nuse_mpd = no\npoll = 0.05\n"
        "[system]\nstartup_msg_duration = 0.2\ntimezone = Europe/Prague\n".format(out, song),
        encoding="utf-8")
    app = App(Config(str(cfgfile)))
    t = threading.Thread(target=app.run, daemon=True)
    t.start()
    try:
        deadline = time.time() + 5
        while time.time() < deadline and app.db.get("title") != "Nicotine & Gravy":
            time.sleep(0.05)
        time.sleep(0.3)
        assert app.db["title"] == "Nicotine & Gravy"
        assert app.db["state"] == "play"
        assert app.db["elapsed"] >= 75
        assert app.db["elapsed_formatted"].endswith("/4:14")
        assert out.exists()
        with Image.open(out) as im:
            assert im.size == (128, 64)
            assert im.getbbox() is not None
    finally:
        app.stop()
        t.join(5)


def test_brightness_presets():
    from bsmoodedisplay.drivers.luma import _LumaDriver

    class Fake:
        def __init__(self):
            self.calls = []

        def contrast(self, v):
            self.calls.append(("contrast", v))

        def command(self, *a):
            self.calls.append(a)

    d = _LumaDriver.__new__(_LumaDriver)
    d.options = {"brightness": "minimum", "vcomh": "0x10"}
    d.devicetype = "ssd1309"
    d.device = Fake()
    d.apply_brightness()
    assert d.device.calls == [("contrast", 0), (0xD9, 0x11), (0xDB, 0x10)]

    d.options = {"contrast": "200"}
    d.device = Fake()
    d.apply_brightness()
    assert d.device.calls == [("contrast", 200)]


def test_state_seconds_and_blink(tmp_path, monkeypatch):
    cfgfile = tmp_path / "test.cfg"
    cfgfile.write_text(
        "[display]\ndriver = image\nimage_path = {0}\n"
        "[source]\ntype = moode\ncurrentsong = {1}\nuse_mpd = no\n".format(tmp_path / "f.png", tmp_path / "none.txt"),
        encoding="utf-8")
    app = App(Config(str(cfgfile)))
    clock = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    app.queue.put({"state": "play"})
    app.apply_updates()
    assert app.db["state_seconds"] == 0
    clock[0] += 42.2
    app.apply_updates()
    assert app.db["state_seconds"] == 42
    assert app.db["blink"] is True  # 1042.2 s with 1 s phases: an "on" phase
    clock[0] += 1.0
    app.apply_updates()
    assert app.db["blink"] is False
    app.queue.put({"state": "pause"})
    app.apply_updates()
    assert app.db["state_seconds"] == 0
