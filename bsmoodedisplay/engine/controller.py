"""Page file loader, sequences and the display controller.

Ported from pydPiper's displays/display.py (Ron Ritchey).

A page file is a Python module defining FONTS, TRUETYPE_FONTS, IMAGES, WIDGETS,
CANVASES and SEQUENCES.  See docs/pages.md.  Page files are executed as Python
code and their conditionals are evaluated with eval(): only load page files you trust.
"""

import importlib.util
import logging
import os
import time

from PIL import Image, ImageFont

from .. import fonts
from . import widgets as w

log = logging.getLogger(__name__)

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLED_PAGES = os.path.join(PACKAGE_DIR, "pages")
BUNDLED_IMAGES = os.path.join(PACKAGE_DIR, "images")
SYSTEM_FONT_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype",
    "/usr/share/fonts",
]

WIDGET_TYPES = ("canvas", "text", "ttext", "progressbar", "progressimagebar", "line", "rectangle", "image")


def find_pagefile(name, search_dirs=()):
    """Find a page file by path or by name in search_dirs, then in the bundled pages."""
    if os.path.exists(name):
        return os.path.abspath(name)
    for d in list(search_dirs) + [BUNDLED_PAGES]:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
        if not name.endswith(".py") and os.path.exists(p + ".py"):
            return p + ".py"
    raise FileNotFoundError("Page file {0} not found (looked in {1})".format(name, list(search_dirs) + [BUNDLED_PAGES]))


def load_truetype(fontfile, size, search_dirs=()):
    try:
        return ImageFont.truetype(fontfile, size)
    except OSError:
        pass
    for d in list(search_dirs) + [fonts.FONT_DIR] + SYSTEM_FONT_DIRS:
        p = os.path.join(d, fontfile)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    if fontfile not in _missing_fonts:
        _missing_fonts.add(fontfile)
        log.warning("TrueType font %s not found, using Pillow's default font. Install fonts-dejavu-core.", fontfile)
    return ImageFont.load_default(size)


_missing_fonts = set()


def evaluate(conditional, db, dbp):
    """Evaluate a page-file conditional over db/dbp.  Errors count as False."""
    # NOT safe: conditionals come from the (trusted) page file
    try:
        return bool(eval(conditional, {"__builtins__": __builtins__}, {"db": db, "dbp": dbp}))
    except Exception:
        return False


class Sequence:
    """A list of canvases shown in turn while the sequence's conditional is true."""

    def __init__(self, name, conditional, db, dbp, coolingperiod=0, minimum=0, coordinates=(0, 0)):
        self.widgets = []
        self.name = name
        self.conditional = conditional
        self.coordinates = tuple(coordinates)
        self.db = db
        self.dbp = dbp
        self.coolingperiod = coolingperiod
        self.coolingexpires = 0
        self.end = 0
        self.currentwidget = 0
        self.minimum = minimum
        self.expires = 0

    def add(self, widget, duration, conditional):
        if not self.widgets:
            self.end = time.time() + duration
        self.widgets.append((widget, duration, conditional))

    def evalconditional(self, conditional):
        return evaluate(conditional, self.db, self.dbp)

    def get(self, restart=False):
        now = time.time()
        if self.expires < now and (not self.evalconditional(self.conditional) or self.coolingexpires > now):
            return None

        if self.expires < now and self.minimum > 0:
            self.expires = now + self.minimum

        widget, duration, conditional = self.widgets[self.currentwidget]

        if restart:
            self.currentwidget = 0
            self.coolingexpires = 0
            widget, duration, conditional = self.widgets[0]
            self.end = duration + now

        if self.end < now or not self.evalconditional(conditional):
            # Current widget expired or went inactive: find the next active one
            for _ in range(len(self.widgets)):
                self.currentwidget = (self.currentwidget + 1) % len(self.widgets)
                widget, duration, conditional = self.widgets[self.currentwidget]
                if self.evalconditional(conditional):
                    self.end = duration + now
                    widget.update(True)
                    return widget
            return None

        widget.update()
        return widget


class DisplayController:
    """Loads a page file and produces the next frame (a 1-bit PIL image) on demand."""

    def __init__(self, size):
        self.size = tuple(size)
        self.sequences = []
        self.widgets = {}
        self.pages = None
        self.defaultwidget = None

    def load(self, pagefile, db, dbp, search_dirs=()):
        self.file = pagefile
        self.db = db
        self.dbp = dbp
        self.widgets = {}
        self.sequences = []
        self.defaultfontpkg = None

        log.info("Loading page file %s", pagefile)
        spec = importlib.util.spec_from_file_location("bsmoodedisplay_pages", pagefile)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.pages = module

        search_dirs = [os.path.dirname(os.path.abspath(pagefile))] + list(search_dirs)

        for name, v in getattr(module, "FONTS", {}).items():
            fontfile = v.get("file", "")
            if not fontfile:
                log.error("No font file given for font %s", name)
                continue
            v["fontpkg"] = fonts.BMFont(fontfile, search_dirs).fontpkg
            if v.get("default", False):
                self.defaultfontpkg = v["fontpkg"]

        for name, v in getattr(module, "TRUETYPE_FONTS", {}).items():
            fontfile = v.get("file", "")
            if not fontfile:
                log.error("No font file given for font %s", name)
                continue
            v["fontpkg"] = load_truetype(fontfile, v.get("size", 8), search_dirs)

        if self.defaultfontpkg is None:
            raise RuntimeError("Page file must define a default font (FONTS entry with 'default': True)")

        self.defaultwidget = w.TextWidget("No active widgets", self.defaultfontpkg, {}, [], True)

        for name, v in getattr(module, "IMAGES", {}).items():
            imagefile = v.get("file", "")
            if not imagefile:
                log.error("No file given for image %s", name)
                continue
            for d in search_dirs + [BUNDLED_IMAGES]:
                p = os.path.join(d, imagefile)
                if os.path.exists(p):
                    v["image"] = Image.open(p)
                    v["image"].load()
                    break
            else:
                log.error("Image file %s for image %s not found", imagefile, name)

        canvases = getattr(module, "CANVASES", {})
        for v in canvases.values():
            v["type"] = "canvas"

        self.loadwidgets(getattr(module, "WIDGETS", {}))
        self.loadwidgets(canvases)
        self.loadsequences(getattr(module, "SEQUENCES", []))

    def _font(self, table, name):
        entry = getattr(self.pages, table, {}).get(name, {})
        return entry.get("fontpkg")

    def _image(self, name):
        return getattr(self.pages, "IMAGES", {}).get(name, {}).get("image")

    def loadwidgets(self, page_widgets):
        for k, v in page_widgets.items():
            typeval = v.get("type", "").lower()
            if typeval not in WIDGET_TYPES:
                log.warning("Widget %s has an unsupported or missing type %r. Skipping.", k, typeval)
                continue

            size = tuple(v.get("size", (0, 0)))

            if typeval in ("text", "ttext"):
                fmt = v.get("format", "")
                fontpkg = self._font("FONTS" if typeval == "text" else "TRUETYPE_FONTS", v.get("font", ""))
                if not fmt or not fontpkg:
                    log.warning("Text widget %s has no format or an unknown font. Skipping.", k)
                    continue
                ctor = w.TextWidget if typeval == "text" else w.TTextWidget
                widget = ctor(fmt, fontpkg, self.db, v.get("variables", []), v.get("varwidth", True), size,
                              v.get("just", "left"))
            elif typeval == "progressbar":
                value = v.get("value")
                if not value or not v.get("size"):
                    log.warning("Progressbar widget %s needs a value and a size. Skipping.", k)
                    continue
                widget = w.ProgressBarWidget(value, v.get("rangeval", (0, 100)), size, v.get("style", "square"), self.db)
            elif typeval == "progressimagebar":
                mask = self._image(v.get("image", ""))
                value = v.get("value")
                if not value or mask is None:
                    log.warning("Progressimagebar widget %s needs a value and an image. Skipping.", k)
                    continue
                widget = w.ProgressImageBarWidget(mask, value, v.get("rangeval", (0, 100)), v.get("direction", "left"), self.db)
            elif typeval == "image":
                image = self._image(v.get("image", ""))
                if image is None:
                    log.warning("Image widget %s has no image. Skipping.", k)
                    continue
                widget = w.ImageWidget(image, size)
            elif typeval == "line":
                if not v.get("point"):
                    log.warning("Line widget %s has no point. Skipping.", k)
                    continue
                widget = w.LineWidget(v["point"], v.get("color", 1))
                size = widget.size
            elif typeval == "rectangle":
                if not v.get("point"):
                    log.warning("Rectangle widget %s has no point. Skipping.", k)
                    continue
                widget = w.RectangleWidget(v["point"], v.get("fill", 0), v.get("outline", 1))
                size = widget.size
            else:  # canvas
                if not v.get("size"):
                    log.warning("Canvas %s has no size. Skipping.", k)
                    continue
                widget = w.CanvasWidget(size)
                widget.evaluator = lambda cond: evaluate(cond, self.db, self.dbp)
                for entry in v.get("widgets", []):
                    try:
                        wname, x, y, *rest = entry
                        if len(rest) > 1:
                            raise ValueError
                    except (TypeError, ValueError):
                        log.warning("Canvas %s: widget entry %r must be (name, x, y[, conditional]). Skipping.", k, entry)
                        continue
                    cond = rest[0] if rest else None
                    if not isinstance(x, int) or not isinstance(y, int):
                        log.warning("Canvas %s: widget %s has an invalid position. Skipping.", k, wname)
                        continue
                    child = self.widgets.get(wname)
                    if child is None:
                        log.warning("Canvas %s: widget %s not found. Skipping.", k, wname)
                        continue
                    widget.add(child, (x, y), conditional=cond)

            effect = v.get("effect")
            if effect:
                etype = effect[0] if len(effect) else ""
                if etype == "scroll":
                    widget = w.ScrollWidget(widget, *effect[1:])
                    tw, th = size
                    # Limit the scrolling widget to the requested size
                    if (tw or th) and (widget.size[0] > tw or widget.size[1] > th):
                        holder = w.CanvasWidget(size)
                        holder.add(widget, (0, 0))
                        widget = holder
                elif etype == "popup":
                    widget = w.PopupWidget(widget, *effect[1:])
                else:
                    log.warning("Widget %s has an unknown effect %r. Ignoring.", k, etype)
            else:
                tw, th = size
                if (tw or th) and (widget.size[0] > tw or widget.size[1] > th):
                    widget.image = widget.image.crop((0, 0, tw, th))
                    widget.updatesize()

            self.widgets[k] = widget

    def loadsequences(self, sequences):
        for value in sequences:
            name = value.get("name", "name not provided")
            seq = Sequence(name, value.get("conditional", "True"), self.db, self.dbp,
                           value.get("coolingperiod", 0), value.get("minimum", 0), value.get("coordinates", (0, 0)))
            for c in value.get("canvases", []):
                cname = c.get("name", "")
                duration = c.get("duration", 0)
                cond = c.get("conditional", "True")
                if not (cname and duration and cond):
                    continue
                widget = self.widgets.get(cname)
                if widget is None:
                    log.warning("Sequence %s: canvas %s not found", name, cname)
                    continue
                seq.add(widget, duration, cond)
            if seq.widgets:
                self.sequences.append(seq)
            else:
                log.warning("Sequence %s has no canvases. Skipping.", name)

    def next(self):
        """Compute and return the next frame."""
        now = time.time()
        active = []
        for s in self.sequences:
            widget = s.get()
            if widget is not None:
                active.append((widget, s.coordinates))
                if s.coolingexpires < now:
                    s.coolingexpires = s.coolingperiod + now

        img = None
        for widget, (x, y) in active:
            if img is None:
                img = Image.new("1", self.size)
            # Later (higher priority) sequences paint over earlier ones
            img.paste(widget.image, (x, y))

        if img is None:
            img = self.defaultwidget.image.copy() if self.defaultwidget else Image.new("1", self.size)

        return img.crop((0, 0) + self.size)
