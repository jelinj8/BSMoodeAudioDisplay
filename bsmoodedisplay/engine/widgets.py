"""Widgets: the building blocks of a display page.

Ported from pydPiper's displays/display.py (Ron Ritchey).  Every widget renders
into a 1-bit PIL image (``self.image``).  ``update()`` re-renders the widget and
returns True if the image has changed.
"""

import logging
import time

from PIL import Image, ImageDraw

from .transforms import transform

log = logging.getLogger(__name__)


def _justify(just, maxw, cx, fx=1):
    if just == "center":
        return (maxw - cx) // 2
    if just == "centerchar":
        # Character displays: keep characters on the character grid
        return int(fx * round(((maxw - cx) / 2) / fx))
    if just == "right":
        return maxw - cx
    return 0


def _as_size(size):
    if isinstance(size, (tuple, list)) and len(size) == 2:
        return int(size[0]), int(size[1])
    return 0, 0


class Widget:
    def __init__(self, variabledict=None):
        self.width = 0
        self.height = 0
        self.size = (0, 0)
        self.type = None
        self.image = None
        self.variables = []
        self.currentvardict = {}
        self.variabledict = variabledict if variabledict is not None else {}
        self.curMsg = None
        self._initialized = False

    # ------------------------------------------------------------------ helpers
    def updatesize(self):
        if self.image is not None:
            self.size = self.image.size
            self.width, self.height = self.size
        else:
            self.width = self.height = 0
            self.size = (0, 0)

    def evaltext(self, formatstring, variables):
        parms = []
        for v in variables:
            varname = v.split("|")[0]
            if varname not in self.variabledict:
                log.debug("Variable %s not found. Requested %s", varname, variables)
                return "VarErr"
            parms.append(transform(self.variabledict[varname], v))
        try:
            return formatstring.format(*parms)
        except (IndexError, KeyError, ValueError, TypeError):
            log.debug("Format error: format %r, parms %r, vars %r", formatstring, parms, variables)
            return "VarErr"

    def _remember(self, variables):
        self.currentvardict = {}
        for v in variables:
            jv = v.split("|")[0]
            if jv in self.variabledict:
                self.currentvardict[jv] = self.variabledict[jv]

    def _resolve(self, value):
        """Return (numeric value, variable name or None) for a static number or a variable name."""
        if isinstance(value, str):
            if value in self.variabledict:
                v = self.variabledict[value]
                try:
                    return float(v), value
                except (TypeError, ValueError):
                    return 0, value
            return 0, None
        if isinstance(value, (int, float)):
            return value, None
        return 0, None

    # ------------------------------------------------------------------ update
    def update(self, reset=False):
        t = self.type
        if t == "text":
            return self.text(self.formatstring, self.variables, self.fontpkg, self.varwidth, self.specifiedsize, self.just)
        if t == "ttext":
            return self.ttext(self.formatstring, self.variables, self.fontpkg, self.varwidth, self.specifiedsize, self.just)
        if t == "progressbar":
            return self.progressbar(self.value, self.rangeval, self.size, self.style)
        if t == "progressimagebar":
            return self.progressimagebar(self.maskimage, self.value, self.rangeval, self.direction)
        if t == "canvas":
            changed = bool(reset)
            visible = self._visible()
            if visible != self.shown:
                self.shown = visible
                changed = True
            for widget, x, y, w, h, cond in self.widgets:
                if widget.update(reset):
                    changed = True
            if changed:
                self.clear()
                for (widget, x, y, w, h, cond), show in zip(self.widgets, self.shown):
                    if show:
                        self.place(widget, (x, y), (w, h))
            return changed
        if t == "scroll":
            return self.scroll(self.widget, self.direction, self.distance, self.speed, self.gap,
                               self.hesitatetype, self.hesitatetime, self.threshold, reset)
        if t == "popup":
            return self.popup(self.widget, self.dheight, self.duration, self.pduration)
        # Static content (image, line, rectangle)
        return False

    # ------------------------------------------------------------------ canvas
    def canvas(self, size):
        w, h = size
        self.type = "canvas"
        self.image = Image.new("1", (w, h))
        self.updatesize()
        self.widgets = []
        self.shown = []
        # Callable(conditional) -> bool for children added with a conditional; set by the controller
        self.evaluator = None

    def _visible(self):
        """Which children are shown now: a child with a conditional only while it is true."""
        ev = self.evaluator
        return [cond is None or ev is None or ev(cond) for _, _, _, _, _, cond in self.widgets]

    def add(self, widget, xy, size=(0, 0), conditional=None):
        """Add a child at xy.  With a conditional the child is drawn only while it evaluates true."""
        if self.type != "canvas":
            log.warning("Trying to add a widget to something that is not a canvas")
            return None
        x, y = xy
        w, h = size
        self.widgets.append((widget, x, y, w, h, conditional))
        show = conditional is None or self.evaluator is None or self.evaluator(conditional)
        self.shown.append(show)
        if show:
            self.place(widget, (x, y), (w, h))
        return self

    def clear(self):
        if self.type != "canvas":
            log.warning("Trying to clear a widget that is not a canvas")
            return
        self.image = Image.new("1", self.image.size)

    def place(self, widget, xy, size=(0, 0)):
        if self.type != "canvas":
            log.warning("Trying to place a widget on something that is not a canvas")
            return
        if widget.image is None:
            return
        w, h = size
        img = widget.image.crop((0, 0, w, h)) if (w > 0 or h > 0) else widget.image
        self.image.paste(img, tuple(xy))

    # ------------------------------------------------------------------ bitmap text
    @staticmethod
    def _glyph(fontpkg, c):
        img = fontpkg.get(ord(c))
        if img is None:
            img = fontpkg.get(ord("?"))
        return img

    def textsize(self, msg, fontpkg, varwidth):
        maxw = maxh = cx = 0
        fx, fy = fontpkg["size"]
        for c in msg:
            if c == "\n":
                maxh += fy
                maxw = max(maxw, cx)
                cx = 0
                continue
            img = self._glyph(fontpkg, c)
            cx += img.size[0] if (varwidth and img is not None) else fx
        maxw = max(maxw, cx)
        maxh += fy
        return maxw, maxh

    def text(self, formatstring, variables, fontpkg, varwidth=True, specifiedsize=(0, 0), just="left"):
        self._remember(variables)
        self.type = "text"
        self.formatstring = formatstring
        self.variables = variables
        self.fontpkg = fontpkg
        self.varwidth = varwidth
        self.just = just
        self.specifiedsize = specifiedsize

        fx, fy = fontpkg["size"]
        msg = self.evaltext(formatstring, variables)
        if msg == self.curMsg:
            return False
        self.curMsg = msg
        if msg == "":
            msg = " "

        maxw, maxh = self.textsize(msg, fontpkg, varwidth)
        width, height = _as_size(specifiedsize)
        maxw = max(maxw, width)
        maxh = max(maxh, height)
        self.image = Image.new("1", (maxw, maxh), 0)

        cx = cy = 0
        lineimage = Image.new("1", (maxw, fy), 0)
        for c in msg:
            if c == "\n":
                self.image.paste(lineimage, (_justify(just, maxw, cx, fx), cy))
                lineimage = Image.new("1", (maxw, fy), 0)
                cy += fy
                cx = 0
                continue

            charimg = self._glyph(fontpkg, c)
            if charimg is None:
                cx += fx
                continue
            if not varwidth:
                offset = (fx - charimg.size[0]) // 2
                charimg = charimg.crop((-offset, 0, fx - offset, fy))
                charimg.load()

            lineimage.paste(charimg, (cx, 0))
            # Erase the column after the character
            ImageDraw.Draw(lineimage).rectangle((cx + charimg.size[0], 0, cx + charimg.size[0], fy - 1), 0)
            cx += charimg.size[0] if varwidth else fx

        self.image.paste(lineimage, (_justify(just, maxw, cx, fx), cy))
        self.updatesize()
        return True

    # ------------------------------------------------------------------ truetype text
    def ttext(self, formatstring, variables, fontpkg, varwidth=True, specifiedsize=(0, 0), just="left"):
        self._remember(variables)
        self.type = "ttext"
        self.formatstring = formatstring
        self.variables = variables
        self.fontpkg = fontpkg
        self.varwidth = varwidth
        self.just = just
        self.specifiedsize = specifiedsize

        msg = self.evaltext(formatstring, variables)
        if msg == self.curMsg:
            return False
        self.curMsg = msg
        if msg == "":
            msg = " "

        # Equivalent of the removed FreeTypeFont.getsize(): bbox measured from the origin
        _, _, right, bottom = fontpkg.getbbox(msg)
        textw, texth = max(int(right), 1), max(int(bottom), 1)
        textimage = Image.new("1", (textw, texth), 0)
        ImageDraw.Draw(textimage).text((0, 0), msg, font=fontpkg, fill=1)

        width, height = _as_size(specifiedsize)
        maxw = max(textw, width)
        maxh = max(texth, height)
        self.image = Image.new("1", (maxw, maxh), 0)
        self.image.paste(textimage, (_justify(just, maxw, textw), 0))
        self.updatesize()
        return True

    # ------------------------------------------------------------------ image
    def imagewidget(self, image, size=(0, 0)):
        self.image = image.convert("1") if image.mode != "1" else image.copy()
        self.type = "image"
        width, height = _as_size(size)
        width = width or self.image.size[0]
        height = height or self.image.size[1]
        self.image = self.image.crop((0, 0, width, height))
        self.updatesize()
        return True

    # ------------------------------------------------------------------ progress bars
    def _range_percent(self, value, rangeval):
        self.variables = []
        v, name = self._resolve(value)
        if name:
            self.variables.append(name)
        lo, hi = rangeval
        rvlow, name = self._resolve(lo)
        if name:
            self.variables.append(name)
        rvhigh, name = self._resolve(hi)
        if name:
            self.variables.append(name)
        self._remember(self.variables)

        if rvhigh < rvlow:
            rvlow, rvhigh = rvhigh, rvlow
        v = min(max(v, rvlow), rvhigh)
        try:
            return (v - rvlow) / float(rvhigh - rvlow)
        except ZeroDivisionError:
            return 0

    def progressbar(self, value, rangeval, size, style="square"):
        percent = self._range_percent(value, rangeval)
        self.value = value
        self.rangeval = rangeval
        self.style = style
        self.type = "progressbar"
        if percent == self.curMsg:
            return False
        self.curMsg = percent

        width, height = size
        self.image = Image.new("1", (width, height), 0)
        draw = ImageDraw.Draw(self.image)
        if height > 2:
            # Outlined bar
            draw.line((0, 0, 0, height - 1), 1)
            filled = int((width - 2) * percent)
            if filled > 0:
                draw.rectangle((1, 0, filled, height - 1), 1)
            if filled < width - 2:
                draw.line((filled + 1, 0, width - 2, 0), 1)
                draw.line((filled + 1, height - 1, width - 2, height - 1), 1)
            draw.line((width - 1, 0, width - 1, height - 1), 1)
        else:
            filled = int(width * percent)
            if filled > 0:
                draw.rectangle((0, 0, filled - 1, height - 1), 1)
        self.updatesize()
        return True

    def progressimagebar(self, maskimage, value, rangeval, direction="right"):
        percent = self._range_percent(value, rangeval)
        self.value = value
        self.rangeval = rangeval
        self.direction = direction
        self.maskimage = maskimage
        self.type = "progressimagebar"
        if percent == self.curMsg:
            return False
        self.curMsg = percent

        width, height = maskimage.size
        if direction in ("up", "down"):
            bwidth, bheight = width, int(height * percent)
        else:
            bwidth, bheight = int(width * percent), height

        background = Image.new("1", (width, height), 0)
        if bwidth > 0 and bheight > 0:
            block = Image.new("1", (bwidth, bheight), 1)
            if direction == "right":
                background.paste(block, (width - bwidth, 0))
            elif direction == "up":
                background.paste(block, (0, height - bheight))
            else:
                background.paste(block, (0, 0))

        # Draw the template over the fill; its transparent region lets the fill show through
        rgba = maskimage.convert("RGBA")
        background.paste(rgba.convert("1"), (0, 0), rgba.getchannel("A"))
        self.image = background
        self.updatesize()
        return True

    # ------------------------------------------------------------------ shapes
    def _ensure_canvas(self, x, y):
        if self.image is None:
            self.image = Image.new("1", (x + 1, y + 1), 0)
        elif self.image.size[0] <= x or self.image.size[1] <= y:
            self.image = self.image.crop((0, 0, max(x + 1, self.image.size[0]), max(y + 1, self.image.size[1])))

    def line(self, xy, color=1):
        x, y = xy
        self._ensure_canvas(x, y)
        ImageDraw.Draw(self.image).line((0, 0, x, y), color)
        self.updatesize()
        self.xy = (x, y)
        self.color = color
        self.type = "line"
        return True

    def rectangle(self, xy, fill=0, outline=1):
        x, y = xy
        self._ensure_canvas(x, y)
        ImageDraw.Draw(self.image).rectangle((0, 0, x, y), fill, outline)
        self.updatesize()
        self.xy = (x, y)
        self.fill = fill
        self.outline = outline
        self.type = "rectangle"
        return True

    # ------------------------------------------------------------------ effects
    def popup(self, widget, dheight, duration=15, pduration=10):
        if not self._initialized:
            self._initialized = True
            self.type = "popup"
            self.popped = False
            self.end = time.time() + duration
            self.index = 0
            self.widget = widget
            self.dheight = dheight
            self.duration = duration
            self.pduration = pduration

        self.widget.update()
        if self.end <= time.time():
            if self.popped:
                if self.index > 0:
                    self.index -= 1
                else:
                    self.popped = False
                    self.end = time.time() + self.duration
            else:
                if self.index < self.widget.size[1] - self.dheight:
                    self.index += 1
                else:
                    self.popped = True
                    self.end = time.time() + self.pduration

        self.image = self.widget.image.crop((0, self.index, self.widget.size[0], self.index + self.dheight))
        self.updatesize()
        return True

    def _scroll_prepare(self):
        horizontal = self.direction in ("left", "right")
        self.eheight = self.widget.size[1] if horizontal else self.widget.size[1] + self.gap
        self.ewidth = self.widget.size[0] + self.gap if horizontal else self.widget.size[0]
        self.hindex = 0
        self.vindex = 0
        self.speedcount = self.speed
        self.expanded_image = self.widget.image.crop((0, 0, self.ewidth, self.eheight))
        self.image = self.expanded_image.copy()
        if horizontal:
            self.shouldscroll = self.widget.size[0] > self.threshold
        else:
            self.shouldscroll = self.widget.size[1] > self.threshold
        self._restart_hesitation()
        self.updatesize()

    def _restart_hesitation(self):
        self.start = time.time()
        self.end = self.start + self.hesitatetime if self.hesitatetype in ("onstart", "onloop") else 0

    def scroll(self, widget, direction="left", distance=1, speed=1, gap=20, hesitatetype="onloop",
               hesitatetime=2, threshold=0, reset=False):
        if not self._initialized:
            self._initialized = True
            self.type = "scroll"
            self.widget = widget
            direction = direction.lower()
            self.direction = direction if direction in ("left", "right", "up", "down") else "left"
            self.distance = distance
            self.speed = max(int(speed), 1)
            self.gap = gap
            self.hesitatetype = hesitatetype.lower()
            self.hesitatetime = hesitatetime
            self.threshold = threshold
            self._scroll_prepare()
            return True

        if self.widget.update(reset) or reset:
            self._scroll_prepare()
            return True

        # Slow the scroll down: only move every `speed` calls
        self.speedcount -= 1
        if self.speedcount > 0:
            return False
        self.speedcount = self.speed

        if self.end > time.time() or not self.shouldscroll:
            return False

        d = self.direction
        if d == "left":
            self.hindex += self.distance
            if self.hindex >= self.ewidth:
                self.hindex = 0
        elif d == "right":
            self.hindex -= self.distance
            if self.hindex < 0:
                self.hindex = self.ewidth
        elif d == "up":
            self.vindex += self.distance
            if self.vindex >= self.eheight:
                self.vindex = 0
        elif d == "down":
            self.vindex -= self.distance
            if self.vindex < 0:
                self.vindex = self.eheight

        exp = self.expanded_image
        if d in ("left", "right"):
            body = exp.crop((self.hindex, 0, self.ewidth, self.eheight))
            wrap = exp.crop((0, 0, self.hindex, self.eheight))
            self.image.paste(body, (0, 0))
            self.image.paste(wrap, (self.ewidth - self.hindex, 0))
        else:
            body = exp.crop((0, self.vindex, self.ewidth, self.eheight))
            wrap = exp.crop((0, 0, self.ewidth, self.vindex))
            self.image.paste(body, (0, 0))
            self.image.paste(wrap, (0, self.eheight - self.vindex))

        if self.hesitatetype == "onloop" and (
            (self.hindex == 0 and d in ("left", "right")) or (self.vindex == 0 and d in ("up", "down"))
        ):
            self._restart_hesitation()
        return True


# ---------------------------------------------------------------------- constructors

def TextWidget(formatstring, fontpkg, variabledict=None, variables=(), varwidth=True, size=(0, 0), just="left"):
    w = Widget(variabledict)
    w.text(formatstring, list(variables), fontpkg, varwidth, size, just)
    return w


def TTextWidget(formatstring, fontpkg, variabledict=None, variables=(), varwidth=True, size=(0, 0), just="left"):
    w = Widget(variabledict)
    w.ttext(formatstring, list(variables), fontpkg, varwidth, size, just)
    return w


def ProgressBarWidget(value, rangeval, size, style="square", variabledict=None):
    w = Widget(variabledict)
    w.progressbar(value, rangeval, size, style)
    return w


def ProgressImageBarWidget(maskimage, value, rangeval, direction="left", variabledict=None):
    w = Widget(variabledict)
    w.progressimagebar(maskimage, value, rangeval, direction)
    return w


def ImageWidget(image, size=(0, 0)):
    w = Widget()
    w.imagewidget(image, size)
    return w


def LineWidget(xy, color=1):
    w = Widget()
    w.line(xy, color)
    return w


def RectangleWidget(xy, fill=0, outline=1):
    w = Widget()
    w.rectangle(xy, fill, outline)
    return w


def CanvasWidget(size):
    w = Widget()
    w.canvas(size)
    return w


def PopupWidget(widget, dheight, duration=15, pduration=10):
    w = Widget()
    w.popup(widget, dheight, duration, pduration)
    return w


def ScrollWidget(widget, direction="left", distance=1, speed=1, gap=20, hesitatetype="onloop",
                 hesitatetime=2, threshold=0, reset=False):
    w = Widget()
    w.scroll(widget, direction, distance, speed, gap, hesitatetype, hesitatetime, threshold, reset)
    return w
