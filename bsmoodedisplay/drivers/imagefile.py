"""Write frames to a PNG file: for headless testing and screenshots.

Options:

``image_path``   file to write (default ``bsmoodedisplay.png``); it is rewritten
                 only when the frame changes
``image_scale``  integer zoom factor (default 4)
"""

import os

from .base import DisplayDriver


class ImageFileDriver(DisplayDriver):
    def __init__(self, width, height, options=None):
        super().__init__(width, height, options)
        self.path = self.opt("image_path", "bsmoodedisplay.png")
        self.scale = max(self.opt_int("image_scale", 4), 1)
        self._last = None

    def update(self, image):
        data = image.tobytes()
        if data == self._last:
            return
        self._last = data
        img = image.convert("L")
        if self.scale != 1:
            img = img.resize((img.width * self.scale, img.height * self.scale), 0)
        tmp = self.path + ".tmp"
        img.save(tmp, format="PNG")
        os.replace(tmp, self.path)

    def cleanup(self):
        pass
