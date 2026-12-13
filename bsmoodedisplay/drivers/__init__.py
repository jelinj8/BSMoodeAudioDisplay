"""Display driver registry.

The ``driver`` setting can be:

* a built-in name (see ``BUILTIN``),
* ``package.module:ClassName`` for a driver class in any importable module,
* the name of a ``bsmoodedisplay.drivers`` entry point installed by another package.
"""

import importlib
import logging
from importlib.metadata import entry_points

from .base import DisplayDriver

log = logging.getLogger(__name__)

BUILTIN = {
    "luma_oled": "bsmoodedisplay.drivers.luma:LumaOledDriver",
    "luma_lcd": "bsmoodedisplay.drivers.luma:LumaLcdDriver",
    "luma_emulator": "bsmoodedisplay.drivers.luma:LumaEmulatorDriver",
    "terminal": "bsmoodedisplay.drivers.terminal:TerminalDriver",
    "image": "bsmoodedisplay.drivers.imagefile:ImageFileDriver",
    # pydPiper name
    "luma_i2c": "bsmoodedisplay.drivers.luma:LumaOledDriver",
}


def _import(target):
    module_name, _, class_name = target.partition(":")
    module = importlib.import_module(module_name)
    return getattr(module, class_name)


def get_driver_class(name):
    if name in BUILTIN:
        return _import(BUILTIN[name])
    if ":" in name:
        return _import(name)
    for ep in entry_points(group="bsmoodedisplay.drivers"):
        if ep.name == name:
            return ep.load()
    raise ValueError("Unknown display driver {0!r}. Built-in drivers: {1}".format(name, ", ".join(sorted(BUILTIN))))


def create_driver(name, width, height, options):
    cls = get_driver_class(name)
    if not (isinstance(cls, type) and issubclass(cls, DisplayDriver)):
        log.warning("Driver %s does not derive from DisplayDriver", name)
    return cls(width, height, options)


__all__ = ["DisplayDriver", "BUILTIN", "create_driver", "get_driver_class"]
