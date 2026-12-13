"""Command line entry point: ``bsmoodedisplay`` or ``python -m bsmoodedisplay``."""

import argparse
import logging
import signal
import sys

from . import __version__
from .config import Config

LEVELS = {"debug": logging.DEBUG, "info": logging.INFO, "warning": logging.WARNING, "error": logging.ERROR}


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="bsmoodedisplay", description="Music player status display for moOde/MPD on OLED and LCD displays")
    p.add_argument("-c", "--config", help="config file (default: /etc/bsmoodedisplay/bsmoodedisplay.cfg)")
    p.add_argument("-d", "--driver", help="display driver: luma_oled, luma_lcd, luma_emulator, terminal, image or module:Class")
    p.add_argument("--device", help="display device, e.g. ssd1306, ssd1309, sh1106 (luma drivers) or pygame (emulator)")
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--i2c-address", help="e.g. 0x3C")
    p.add_argument("--i2c-port", type=int)
    p.add_argument("--rotate", type=int, choices=[0, 1, 2, 3])
    p.add_argument("--contrast", type=int)
    p.add_argument("-p", "--pages", help="page file name or path")
    p.add_argument("-s", "--source", help="music source: moode, mpd, volumio or module:Class")
    p.add_argument("--currentsong", help="path of moOde's currentsong.txt")
    p.add_argument("--no-mpd", action="store_true", help="moode source: do not connect to MPD")
    p.add_argument("--mpd-host")
    p.add_argument("--mpd-port", type=int)
    p.add_argument("--timezone", help="IANA timezone, e.g. Europe/Prague")
    p.add_argument("--loglevel", choices=sorted(LEVELS))
    p.add_argument("--showupdates", action="store_true", help="print changed values to the console")
    p.add_argument("--version", action="version", version="%(prog)s " + __version__)
    return p.parse_args(argv)


def build_config(args):
    cfg = Config(args.config)
    for key, attr in (("driver", "driver"), ("device", "device"), ("width", "width"), ("height", "height"),
                      ("i2c_address", "i2c_address"), ("i2c_port", "i2c_port"), ("rotate", "rotate"),
                      ("contrast", "contrast"), ("pagefile", "pages")):
        cfg.set("display", key, getattr(args, attr))
    cfg.set("source", "type", args.source)
    cfg.set("source", "currentsong", args.currentsong)
    cfg.set("source", "mpd_host", args.mpd_host)
    cfg.set("source", "mpd_port", args.mpd_port)
    if args.no_mpd:
        cfg.set("source", "use_mpd", "no")
    cfg.set("system", "timezone", args.timezone)
    cfg.set("system", "loglevel", args.loglevel)
    return cfg


def setup_logging(cfg):
    level = LEVELS.get(cfg.get("system", "loglevel", "info").lower(), logging.INFO)
    handlers = [logging.StreamHandler()]
    logfile = cfg.get("system", "logfile")
    if logfile:
        handlers.append(logging.FileHandler(logfile))
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)
    for noisy in ("mpd", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main(argv=None):
    args = parse_args(argv)
    cfg = build_config(args)
    setup_logging(cfg)
    log = logging.getLogger("bsmoodedisplay")
    log.info("bsmoodedisplay %s starting (config: %s)", __version__, cfg.path or "defaults")

    from .app import App

    try:
        app = App(cfg, showupdates=args.showupdates)
    except Exception as e:  # noqa: BLE001 - report startup problems clearly, then exit non-zero
        log.critical("Startup failed: %s", e, exc_info=log.isEnabledFor(logging.DEBUG))
        return 1

    signal.signal(signal.SIGTERM, lambda *_: app.stop())
    try:
        app.run()
    except KeyboardInterrupt:
        app.stop()
    log.info("Exiting")
    return 0


if __name__ == "__main__":
    sys.exit(main())
