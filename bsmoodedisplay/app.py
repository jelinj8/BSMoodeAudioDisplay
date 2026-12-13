"""Main loop: merges source updates into the variable db and renders frames.

Port of pydPiper's music_controller (Ron Ritchey).  Differences: one render
loop owns the db (no separate update thread), elapsed time is interpolated
between source updates, and time values are timezone-aware datetimes instead of
``moment`` objects.
"""

import datetime
import logging
import queue
import shutil
import socket
import threading
import time

from . import drivers, sources
from .engine import DisplayController, find_pagefile
from .engine import transforms
from .sources.base import MUSICDATA_INIT

log = logging.getLogger(__name__)

SYSTEM_INIT = {
    "utc": None,
    "localtime": None,
    "time": "",
    "time_ampm": "",
    "time_formatted": "",
    "current_time": "",
    "current_time_sec": "",
    "current_time_formatted": "",
    "elapsed_formatted": "",
    "state_seconds": 0,  # seconds since state last changed
    "blink": True,  # alternates every blink_interval seconds, for blinking widgets
    "position": "",
    "remaining": "",
    "repeat_onoff": "Off",
    "single_onoff": "Off",
    "random_onoff": "Off",
    "ip": "",
    "current_ip": "",
    "system_temp": 0.0,
    "system_tempc": 0.0,
    "system_tempf": 0.0,
    "system_temp_formatted": "",
    "current_tempc": 0.0,
    "current_tempf": 0.0,
    "disk_avail": 0,
    "disk_availp": 0,
    "disk_used": 0,
    "disk_usedp": 0,
    # Weather is not provided any more; kept so old page files still render
    "outside_conditions": "",
    "outside_temp": 0,
    "outside_temp_min": 0,
    "outside_temp_max": 0,
    "outside_temp_formatted": "",
    "outside_temp_min_formatted": "",
    "outside_temp_max_formatted": "",
}

# Values ignored when deciding whether to print an update (--showupdates)
_NOISY = {"utc", "localtime", "time", "time_ampm", "current_time", "current_time_sec", "time_formatted",
          "current_time_formatted", "elapsed", "current", "elapsed_formatted", "position", "remaining",
          "state_seconds", "blink"}


def _fmt_seconds(s):
    return transforms.format_seconds("%-M:%S", s)


def get_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # UDP connect sends nothing; it only picks the outgoing interface
            return s.getsockname()[0]
    except OSError:
        return ""


def get_cpu_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return round(int(f.read()) / 1000.0, 1)
    except (OSError, ValueError):
        return 0.0


class App:
    def __init__(self, config, showupdates=False):
        self.config = config
        self.showupdates = showupdates
        self.stop_event = threading.Event()
        self.lock = threading.Lock()

        tz = config.get("system", "timezone")
        self.zone = transforms.get_zone(tz) if tz else None
        transforms.LOCAL_TIMEZONE = tz
        self.time24 = config.getbool("system", "time24hour", True)
        self.celsius = config.get("system", "temperature", "celsius").lower().startswith("c")

        self.db = dict(MUSICDATA_INIT)
        self.db.update(SYSTEM_INIT)
        self.update_time_vars()
        self.dbp = dict(self.db)

        width = config.getint("display", "width", 128)
        height = config.getint("display", "height", 64)
        self.size = (width, height)

        self.queue = queue.Queue()
        self.source = sources.create_source(config.get("source", "type", "moode"), self.queue, config.section("source"))
        self.driver = drivers.create_driver(config.get("display", "driver", "luma_oled"), width, height,
                                            config.section("display"))

        pages_dir = config.get("system", "pages_dir")
        search = [pages_dir] if pages_dir else []
        pagefile = find_pagefile(config.get("display", "pagefile", "oled_128x64_moode.py"), search)
        self.dc = DisplayController(self.size)
        self.dc.load(pagefile, self.db, self.dbp, search)

        self.frame_delay = 1.0 / max(config.getfloat("display", "fps", 8), 0.5)
        # Seconds per blink phase (on, then off), like an old CD player's paused time
        self.blink_interval = max(config.getfloat("system", "blink_interval", 1.0), 0.1)
        self.startup_until = time.monotonic() + config.getfloat("system", "startup_msg_duration", 3)
        self.timesongstarted = None
        self.laststate = self.db.get("state")
        self.state_changed = time.monotonic()

    # ---------------------------------------------------------------- variables
    def update_time_vars(self):
        db = self.db
        utc = datetime.datetime.now(datetime.timezone.utc)
        local = utc.astimezone(self.zone) if self.zone else utc.astimezone()
        db["utc"] = utc
        db["localtime"] = local
        db["time_ampm"] = local.strftime("%p").strip()
        if self.time24:
            db["time"] = local.strftime("%H:%M")
            db["current_time_sec"] = local.strftime("%H:%M:%S")
        else:
            db["time"] = transforms.strftime("%-I:%M %p", local)
            db["current_time_sec"] = transforms.strftime("%-I:%M:%S %p", local)
        db["current_time"] = db["time"]
        db["time_formatted"] = db["current_time_formatted"] = local.strftime("%H:%M")

    def apply_updates(self):
        db = self.db
        while True:
            try:
                updates = self.queue.get_nowait()
            except queue.Empty:
                break
            db.update(updates)
            if "elapsed" in updates:
                self.timesongstarted = time.monotonic() - db["elapsed"]

        now = time.monotonic()
        if db["state"] != self.laststate:
            self.laststate = db["state"]
            self.state_changed = now
        db["state_seconds"] = int(now - self.state_changed)
        db["blink"] = int(now / self.blink_interval) % 2 == 0

        if db["state"] == "play" and self.timesongstarted is not None and db.get("renderer", "") == "":
            elapsed = int(time.monotonic() - self.timesongstarted)
            if db["length"] > 0:
                elapsed = min(elapsed, db["length"])
            db["elapsed"] = db["current"] = elapsed

        if db["length"] > 0:
            db["elapsed_formatted"] = "{0}/{1}".format(_fmt_seconds(db["elapsed"]), _fmt_seconds(db["length"]))
            db["remaining"] = _fmt_seconds(db["length"] - db["elapsed"])
        else:
            db["elapsed_formatted"] = db["remaining"] = _fmt_seconds(db["elapsed"])
        db["position"] = db["elapsed_formatted"]
        for k in ("random", "single", "repeat"):
            db[k + "_onoff"] = "On" if db.get(k) else "Off"

    def system_vars_loop(self):
        while not self.stop_event.is_set():
            tempc = get_cpu_temp()
            tempf = round(tempc * 9 / 5 + 32, 1)
            try:
                du = shutil.disk_usage("/")
                usedp = int(round(du.used * 100.0 / du.total))
                disk = (du.free, 100 - usedp, du.used, usedp)
            except OSError:
                disk = (0, 0, 0, 0)
            ip = get_ip()
            with self.lock:
                db = self.db
                db["system_tempc"] = db["current_tempc"] = tempc
                db["system_tempf"] = db["current_tempf"] = tempf
                db["system_temp"] = tempc if self.celsius else tempf
                db["system_temp_formatted"] = "{0}°{1}".format(int(db["system_temp"]), "c" if self.celsius else "f")
                db["disk_avail"], db["disk_availp"], db["disk_used"], db["disk_usedp"] = disk
                db["ip"] = db["current_ip"] = ip
            self.stop_event.wait(300)

    def show_updates(self):
        changed = {k: v for k, v in self.db.items() if k not in _NOISY and self.dbp.get(k) != v}
        if changed:
            print("Status at {0}".format(self.db["localtime"].strftime("%H:%M:%S")))
            for k in sorted(changed):
                print("    [{0}]={1!r}".format(k, changed[k]))

    # ---------------------------------------------------------------- loop
    def run(self):
        self.driver.clear()
        self.source.start()
        threading.Thread(target=self.system_vars_loop, name="sysvars", daemon=True).start()
        log.info("Running")
        try:
            while not self.stop_event.is_set():
                start = time.monotonic()
                with self.lock:
                    self.update_time_vars()
                    if start < self.startup_until:
                        self.db["state"] = "starting"
                    else:
                        if self.db["state"] == "starting":
                            self.db["state"] = "stop"
                        self.apply_updates()
                    if self.showupdates:
                        self.show_updates()
                    img = self.dc.next()
                    # dbp lags db by one frame so pages can detect changes (e.g. volume popups)
                    self.dbp.clear()
                    self.dbp.update(self.db)
                self.driver.update(img)
                self.stop_event.wait(max(self.frame_delay - (time.monotonic() - start), 0.01))
        finally:
            self.source.stop()
            self.driver.cleanup()

    def stop(self):
        self.stop_event.set()
