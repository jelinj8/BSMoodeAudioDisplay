"""Drivers for every display supported by the luma libraries.

* ``luma_oled``: luma.oled devices: ssd1306, ssd1309, ssd1305, ssd1315, ssd1322,
  ssd1325, ssd1327, ssd1331, ssd1351, ssd1362, sh1106, sh1107, ch1115, and the
  Winstar character OLEDs ws0010 / winstar_weh (``interface = parallel``)
* ``luma_lcd``: luma.lcd devices: st7735, st7789, ili9341, pcd8544, uc1701x,
  hd44780 (PCF8574 backpack), ...  (``pip install luma.lcd``)
* ``luma_emulator``: luma.emulator devices for desktop testing: pygame, capture,
  gifanim, asciiart, asciiblock  (``pip install luma.emulator``)

Config options (``[display]`` section):

``device``           device class name, e.g. ssd1306 or ssd1309
``interface``        i2c (default), spi, or parallel/pcf8574/bitbang for luma.lcd
``i2c_port``         I2C bus number (default 1)
``i2c_address``      I2C address (default 0x3C)
``spi_port``, ``spi_device``, ``spi_bus_speed_hz``, ``gpio_dc``, ``gpio_rst``
``rotate``           0-3, in steps of 90 degrees
``contrast``         0-255; leave empty to keep the device default
``persist``          keep the last frame on screen on exit (default no)
``device_<name>``    passed to the device constructor as ``<name>=value``
                     (numbers are converted), e.g. ``device_mode = RGB``
"""

import importlib
import logging
import time

from .base import DisplayDriver

log = logging.getLogger(__name__)


def _value(v):
    try:
        return int(v, 0)
    except (TypeError, ValueError):
        pass
    try:
        return float(v)
    except (TypeError, ValueError):
        pass
    low = str(v).lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    return v


class _LumaDriver(DisplayDriver):
    family = None  # python module holding the device classes
    default_device = None

    def __init__(self, width, height, options=None):
        super().__init__(width, height, options)
        devicetype = (self.opt("device") or self.opt("devicetype") or self.default_device).lower()
        module = importlib.import_module(self.family)
        cls = getattr(module, devicetype, None)
        if cls is None:
            raise ValueError("{0} is not a device in {1}".format(devicetype, self.family))

        kwargs = {"width": self.width, "height": self.height, "rotate": self.opt_int("rotate", 0)}
        for k, v in self.options.items():
            if k.startswith("device_") and v != "":
                name = k[len("device_"):]
                # "mode" is a PIL mode string ("1", "RGB"), never a number
                kwargs[name] = v if name == "mode" else _value(v)

        self._last = None
        serial = self.make_serial()
        log.info("Opening %s %s (%dx%d)", self.family, devicetype, self.width, self.height)
        self.device = cls(serial, **kwargs) if serial is not None else cls(**kwargs)
        self.device.persist = self.opt_bool("persist", False)

        contrast = self.opt_int("contrast")
        if contrast is not None and hasattr(self.device, "contrast"):
            self.device.contrast(contrast)

    def make_serial(self):
        from luma.core.interface import serial

        interface = (self.opt("interface") or "i2c").lower()
        if interface == "i2c":
            return serial.i2c(port=self.opt_int("i2c_port", 1), address=self.opt_int("i2c_address", 0x3C))
        if interface == "spi":
            kw = {
                "port": self.opt_int("spi_port", 0),
                "device": self.opt_int("spi_device", 0),
                "gpio_DC": self.opt_int("gpio_dc", 24),
                "gpio_RST": self.opt_int("gpio_rst", 25),
            }
            speed = self.opt_int("spi_bus_speed_hz")
            if speed:
                kw["bus_speed_hz"] = speed
            return serial.spi(**kw)
        if interface == "pcf8574":
            return serial.pcf8574(port=self.opt_int("i2c_port", 1), address=self.opt_int("i2c_address", 0x27))
        if interface in ("parallel", "bitbang_6800"):
            # 4-bit 6800 bus, e.g. Winstar WEH/WEG (ws0010) or HD44780 wired to GPIO
            from luma.core.interface import parallel
            return parallel.bitbang_6800(RS=self.opt_int("gpio_rs", 7), E=self.opt_int("gpio_e", 8),
                                         PINS=[int(p) for p in (self.opt("gpio_data") or "25,24,23,27").split(",")])
        raise ValueError("Unknown interface {0!r}".format(interface))

    def update(self, image):
        img = image
        if img.size != (self.device.width, self.device.height):
            img = img.crop((0, 0, self.device.width, self.device.height))
        if img.mode != self.device.mode:
            img = img.convert(self.device.mode)
        data = img.tobytes()
        if data == self._last:
            # Unchanged frame: don't resend it (a full 128x64 frame is ~1 kB over a slow I2C bus)
            return
        for attempt in range(5):
            try:
                self.device.display(img)
                self._last = data
                return
            except OSError as e:
                # I2C glitches happen (long cables, bus contention); retry a few times
                log.debug("Display write failed (%s), retrying", e)
                time.sleep(0.01)
        log.warning("Display write failed 5 times")

    def clear(self):
        self.device.clear()
        self._last = None

    def cleanup(self):
        try:
            self.device.cleanup()
        except Exception:  # noqa: BLE001 - nothing useful to do on shutdown
            log.debug("Device cleanup failed", exc_info=True)


class LumaOledDriver(_LumaDriver):
    family = "luma.oled.device"
    default_device = "ssd1306"


class LumaLcdDriver(_LumaDriver):
    family = "luma.lcd.device"
    default_device = "st7735"


class LumaEmulatorDriver(_LumaDriver):
    family = "luma.emulator.device"
    default_device = "pygame"

    def make_serial(self):
        return None
