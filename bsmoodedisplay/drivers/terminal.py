"""Show frames in the terminal with Unicode half-block characters.

Good for trying page files over SSH or on a desktop without any display
hardware.  Needs a terminal at least ``width`` columns wide and ``height/2 + 1``
rows tall.

Options: ``terminal_border = yes`` draws a frame around the image.
"""

import sys

from .base import DisplayDriver

_BLOCKS = {(0, 0): " ", (1, 0): "▀", (0, 1): "▄", (1, 1): "█"}


class TerminalDriver(DisplayDriver):
    def __init__(self, width, height, options=None):
        super().__init__(width, height, options)
        self.border = self.opt_bool("terminal_border", True)
        self.out = sys.stdout
        self._last = None
        self.out.write("\x1b[2J")

    def render(self, image):
        img = image.convert("1")
        px = img.load()
        w, h = img.size
        lines = []
        for y in range(0, h, 2):
            row = []
            for x in range(w):
                top = 1 if px[x, y] else 0
                bottom = 1 if (y + 1 < h and px[x, y + 1]) else 0
                row.append(_BLOCKS[(top, bottom)])
            lines.append("".join(row))
        if self.border:
            lines = ["┌" + "─" * w + "┐"] + ["│" + l + "│" for l in lines] + ["└" + "─" * w + "┘"]
        return "\n".join(lines)

    def update(self, image):
        text = self.render(image)
        if text == self._last:
            return
        self._last = text
        self.out.write("\x1b[H" + text + "\n")
        self.out.flush()

    def cleanup(self):
        self.out.write("\n")
        self.out.flush()
