"""Music sources.  ``type`` in the ``[source]`` config section selects one.

Third-party sources can be given as ``package.module:ClassName``.
"""

import importlib

from .base import MusicSource

BUILTIN = {
    "moode": "bsmoodedisplay.sources.moode:MoodeSource",
    "mpd": "bsmoodedisplay.sources.mpd:MpdSource",
    "volumio": "bsmoodedisplay.sources.volumio:VolumioSource",
}


def create_source(name, queue, options):
    target = BUILTIN.get(name.lower(), name)
    if ":" not in target:
        raise ValueError("Unknown source {0!r}. Built-in sources: {1}".format(name, ", ".join(sorted(BUILTIN))))
    module_name, _, class_name = target.partition(":")
    cls = getattr(importlib.import_module(module_name), class_name)
    return cls(queue, options)


__all__ = ["MusicSource", "BUILTIN", "create_source"]
