import datetime
import glob
import os

import pytest

from bsmoodedisplay.app import SYSTEM_INIT
from bsmoodedisplay.engine import DisplayController
from bsmoodedisplay.engine.controller import BUNDLED_PAGES
from bsmoodedisplay.engine.transforms import format_seconds, strftime, transform
from bsmoodedisplay.sources.base import MUSICDATA_INIT

UTC = datetime.datetime(2026, 12, 13, 18, 5, 9, tzinfo=datetime.timezone.utc)


def test_transforms():
    assert transform(UTC, "utc|timezone+Europe/Prague|strftime+%H:%M") == "19:05"
    assert transform(UTC, "utc|timezone+Europe/Prague|strftime+%-I:%M %p") == "7:05 PM"
    assert transform(75, "elapsed|strftime+%-M:%S") == "1:15"
    assert transform(75, "elapsed|strftime+%M:%S") == "01:15"
    assert transform(3725, "elapsed|strftime+%-H:%M:%S") == "1:02:05"
    assert transform(True, "random|onoff") == "on"
    assert transform(False, "random|yesno") == "no"
    assert transform("3.7", "x|int") == 3
    assert transform("hello", "x|upper") == "HELLO"
    assert transform("play", "state|select+play+Playing+stop+Stopped") == "Playing"
    assert transform("pause", "state|select+play+Playing+stop+Stopped") == " "
    assert transform(5, "plain") == 5


def test_local_transform(monkeypatch):
    from bsmoodedisplay.engine import transforms
    monkeypatch.setattr(transforms, "LOCAL_TIMEZONE", "America/New_York")
    assert transform(UTC, "utc|local|strftime+%H:%M") == "13:05"


def test_strftime_nopad():
    assert strftime("%-d.%-m. %-H:%M", datetime.datetime(2026, 1, 2, 3, 4)) == "2.1. 3:04"
    assert format_seconds("%-M:%S", -5) == "0:00"


def make_db(**kw):
    db = dict(MUSICDATA_INIT)
    db.update(SYSTEM_INIT)
    db.update({
        "state": "play", "title": "Nicotine & Gravy", "artist": "Beck", "album": "Midnight Vultures",
        "playlist_position": 3, "playlist_length": 11, "elapsed": 75, "length": 254, "volume": 40,
        "utc": UTC, "actPlayer": "MPD", "sample": 44.1, "bits": 16, "kbps": "1411", "channels": 2,
        "stream": "not webradio",
    })
    db.update(kw)
    return db


PAGES = {
    "oled_128x64_moode.py": (128, 64),
    "oled_128x64_simple.py": (128, 64),
    "oled_128x64_classic.py": (128, 64),
    "lcd_16x2.py": (80, 16),
    "lcd_20x4.py": (100, 32),
    "winstar_weh_80x16.py": (80, 16),
    "winstar_weg_100x16.py": (100, 16),
}


def test_all_bundled_pages_listed():
    found = {os.path.basename(p) for p in glob.glob(os.path.join(BUNDLED_PAGES, "*.py")) if not p.endswith("__init__.py")}
    assert found == set(PAGES)


@pytest.mark.parametrize("page,size", sorted(PAGES.items()))
@pytest.mark.parametrize("state", ["play", "stop", "starting"])
def test_page_renders(page, size, state):
    db = make_db(state=state)
    dbp = dict(db)
    dc = DisplayController(size)
    dc.load(os.path.join(BUNDLED_PAGES, page), db, dbp)
    for _ in range(3):
        img = dc.next()
    assert img.size == size
    assert img.mode == "1"
    if state == "play":
        assert img.getbbox() is not None, "play screen should not be blank"


def render(db, dbp, frames=3):
    dc = DisplayController((128, 64))
    dc.load(os.path.join(BUNDLED_PAGES, "oled_128x64_moode.py"), db, dbp)
    img = None
    for _ in range(frames):
        img = dc.next()
    return dc, img


def test_moode_page_states():
    # stopped: blank
    db = make_db(state="stop")
    _, img = render(db, dict(db))
    assert img.getbbox() is None

    # volume change pops up over the stop screen
    db = make_db(state="stop", volume=60)
    dbp = dict(db, volume=40)
    _, img = render(db, dbp, frames=1)
    assert img.getbbox() is not None

    # renderer and radio screens render
    for kw in ({"renderer": "AirPlay", "actPlayer": "AirPlay", "length": 0},
               {"stream": "webradio", "length": 0, "elapsed": 4000}):
        db = make_db(**kw)
        _, img = render(db, dict(db))
        assert img.getbbox() is not None



def test_moode_page_pause_blinks_then_blanks():
    elapsed_box = (0, 47, 128, 62)  # bottom line: elapsed, x/y, length (above the progress bar)

    db = make_db(state="pause", state_seconds=5, blink=True)
    dc, on = render(db, dict(db))
    assert on.getbbox() is not None
    assert on.crop(elapsed_box).getbbox() is not None

    db["blink"] = False
    off = dc.next()
    assert off.getbbox() is not None, "the track stays on screen"
    assert off.crop(elapsed_box).getbbox() is None, "bottom line hidden in the off phase"

    db["blink"] = True
    assert dc.next().crop(elapsed_box).getbbox() is not None

    # playing never blinks
    db = make_db(state="play", blink=False)
    _, img = render(db, dict(db))
    assert img.crop(elapsed_box).getbbox() is not None

    # a long pause blanks the screen
    db = make_db(state="pause", state_seconds=700)
    _, img = render(db, dict(db))
    assert img.getbbox() is None


def test_canvas_conditional_child():
    from bsmoodedisplay.engine.widgets import CanvasWidget, RectangleWidget

    db = {"show": True}
    canvas = CanvasWidget((10, 10))
    canvas.evaluator = lambda cond: bool(eval(cond, {}, {"db": db}))
    canvas.add(RectangleWidget((5, 5), 1, 1), (0, 0), conditional="db['show']")
    assert canvas.image.getbbox() is not None
    db["show"] = False
    assert canvas.update() is True
    assert canvas.image.getbbox() is None
    assert canvas.update() is False  # nothing changed, no redraw


def test_progressbar_follows_elapsed():
    db = make_db(elapsed=0)
    dbp = dict(db)
    dc, img0 = render(db, dbp)
    bar0 = 256 - img0.crop((0, 62, 128, 64)).histogram()[0]
    db["elapsed"] = 254
    img1 = dc.next()
    bar1 = 256 - img1.crop((0, 62, 128, 64)).histogram()[0]
    assert bar1 > bar0
