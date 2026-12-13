"""Bitmap fonts in AngelCode BMFont text format (.fnt + .png sprite sheet)."""

import logging
import os

from PIL import Image

log = logging.getLogger(__name__)

FONT_DIR = os.path.dirname(os.path.abspath(__file__))


def _parse_line(line, name):
    d = {}
    for item in line.split(name, 1)[1].split():
        if "=" in item:
            k, v = item.split("=", 1)
            d[k.strip()] = v.strip()
    return d


class BMFont:
    """Loads a BMFont file into ``fontpkg``: a dict of character code -> PIL image.

    ``fontpkg['size']`` holds ``(max char width, line height)``.
    """

    def __init__(self, fontfile, search_dirs=()):
        self.fontpkg = {}
        self.chardata = {}

        path = self._find(fontfile, search_dirs)
        log.debug("Loading font from %s", path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = [ln for ln in (l.strip() for l in f) if ln]

        def expect(idx, name):
            if idx >= len(lines) or not lines[idx].startswith(name):
                raise ValueError("Font file {0} is not readable ({1} line missing)".format(fontfile, name))
            return _parse_line(lines[idx], name)

        info = expect(0, "info")
        self.face = info.get("face", "")
        common = expect(1, "common")
        self.lineHeight = int(common.get("lineHeight", 0))
        page = expect(2, "page")
        self.file = page.get("file", "").strip("'\"")
        count = int(expect(3, "chars").get("count", 0))

        maxw = 0
        for i in range(count):
            d = expect(4 + i, "char")
            try:
                cid = int(d["id"])
                x, y, w, h = int(d["x"]), int(d["y"]), int(d["width"]), int(d["height"])
                xadvance = int(d["xadvance"])
            except (KeyError, ValueError):
                raise ValueError("Font file {0} has a bad char line {1}".format(fontfile, i))
            self.chardata[cid] = (x, y, w, h, xadvance)
            maxw = max(maxw, w)
        self.fontpkg["size"] = (maxw, self.lineHeight)

        sheet_path = os.path.join(os.path.dirname(path), self.file)
        with Image.open(sheet_path) as im:
            im = im.convert("1")
            for cid, (x, y, w, h, xadvance) in self.chardata.items():
                # Crop the glyph, then widen/narrow it to its advance width
                img = im.crop((x, y, x + w, y + h)).crop((0, 0, xadvance, h))
                self.fontpkg[cid] = img

    @staticmethod
    def _find(fontfile, search_dirs):
        if os.path.isabs(fontfile) and os.path.exists(fontfile):
            return fontfile
        for d in list(search_dirs) + [FONT_DIR]:
            p = os.path.join(d, fontfile)
            if os.path.exists(p):
                return p
        raise FileNotFoundError("Font file {0} not found".format(fontfile))


# Backwards compatible name
bmfont = BMFont
