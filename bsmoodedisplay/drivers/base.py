"""Base class for display drivers.

A driver receives finished frames (1-bit PIL images the size of the display)
and puts them on the hardware.  To add a display that luma does not cover, write
a subclass and select it in the config with ``driver = mypackage.mymodule:MyDriver``,
or register it as a ``bsmoodedisplay.drivers`` entry point.
"""

import abc


class DisplayDriver(abc.ABC):
    """Interface every display driver implements.

    ``options`` holds the raw ``[display]`` section of the config file (all values
    are strings), so a driver can read any setting it needs.  Use ``opt_int`` and
    ``opt_bool`` for typed access.
    """

    def __init__(self, width, height, options=None):
        self.width = int(width)
        self.height = int(height)
        self.options = dict(options or {})

    @property
    def size(self):
        return self.width, self.height

    # --- helpers for reading options
    def opt(self, name, default=None):
        v = self.options.get(name)
        return default if v is None or v == "" else v

    def opt_int(self, name, default=None):
        v = self.opt(name)
        return default if v is None else int(str(v), 0)

    def opt_bool(self, name, default=False):
        v = self.opt(name)
        if v is None:
            return default
        return str(v).strip().lower() in ("1", "true", "yes", "on")

    # --- interface
    @abc.abstractmethod
    def update(self, image):
        """Show a frame.  ``image`` is a mode "1" PIL image of the display size."""

    def clear(self):
        """Blank the display."""
        from PIL import Image
        self.update(Image.new("1", self.size))

    def cleanup(self):
        """Release the hardware.  Called once on exit."""
        self.clear()
