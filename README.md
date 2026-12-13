# BSMoodeAudioDisplay

Shows what your music player is playing on a small OLED or LCD attached to a Raspberry Pi: title, artist, album, progress, volume and more. It is made for [moOde audio player](https://moodeaudio.org/) and also works with plain MPD and Volumio.

This is a Python 3 successor of [pydPiper](https://github.com/dhrone/pydPiper) by Ron Ritchey (dhrone). It keeps pydPiper's display engine and page-file format, but:

- runs natively on current Raspberry Pi OS / moOde 9 and 10 (Python 3.11+). There is no Docker and no Python 2.
- reads moOde's metadata file (`currentsong.txt`), so it also shows **AirPlay, Spotify Connect, Bluetooth, Squeezelite, Roon** and other renderers, not only MPD
- supports every display in [luma.oled](https://github.com/rm-hull/luma.oled) and [luma.lcd](https://github.com/rm-hull/luma.lcd): SSD1306, SSD1309, SH1106, SSD1322, SSD1351, ST7735, ILI9341, Winstar WEH/WEG, HD44780 behind a PCF8574 backpack, and more. Other displays can be added as plug-in drivers.
- installs with a single script as a systemd service

## Hardware

Any display luma supports works. The bundled default page is made for **128×64 monochrome OLEDs on I2C**. Common modules:

| Module | `device =` |
| ------ | ---------- |
| 0.96" OLED 128×64 | `ssd1306` |
| 1.3" OLED 128×64 | `sh1106` (sometimes `ssd1306`) |
| 1.5"–2.42" OLED 128×64 | `ssd1309` |

Wiring for I2C: VCC → 3.3 V (pin 1), GND → GND (pin 6), SDA → GPIO2 (pin 3), SCL → GPIO3 (pin 5).

## Installation (moOde 9/10, Raspberry Pi OS Bookworm/Trixie)

1. In moOde, turn on **Configure → Audio → Metadata file** (in the MPD options section). This makes moOde write `/var/local/www/currentsong.txt`.
2. On the Pi:

   ```sh
   sudo apt install -y git
   git clone https://github.com/jelinj8/BSMoodeAudioDisplay.git
   cd BSMoodeAudioDisplay
   sudo ./install.sh --device ssd1306     # or ssd1309, sh1106, ...
   ```

The installer:

- installs the system packages it needs
- enables I2C (and SPI with `--spi`, for SPI displays; it is left off by default because SPI takes over GPIO 7–11, which buttons often use)
- creates a `bsmoodedisplay` service user
- installs the program into a virtualenv in `/opt/bsmoodedisplay`
- writes `/etc/bsmoodedisplay/bsmoodedisplay.cfg`
- starts the `bsmoodedisplay` service

If I2C was just enabled, reboot once.

```sh
journalctl -u bsmoodedisplay -f                          # logs
sudo nano /etc/bsmoodedisplay/bsmoodedisplay.cfg         # settings
sudo systemctl restart bsmoodedisplay                    # apply settings
```

To **update**, run `git pull` and then `sudo ./install.sh` again. The config is kept. To **uninstall**, run `sudo ./install.sh --uninstall`.

## Configuration

See [config/bsmoodedisplay.cfg.example](config/bsmoodedisplay.cfg.example). The settings you most likely need to change:

```ini
[display]
driver = luma_oled
device = ssd1309
i2c_address = 0x3C
brightness = low        # minimum/low/medium/high: dimmer = less OLED burn-in
pagefile = oled_128x64_moode.py

[source]
type = moode

[system]
timezone = Europe/Prague
```

Old pydPiper `pydPiper.cfg` files are understood too (`display_driver`, `display_devicetype`, `source_type`, ...).

Command line options override the config file. Run `bsmoodedisplay --help` for the full list.

## Screens (page files)

| Page file | For |
| --------- | --- |
| `oled_128x64_moode.py` (default) | 128×64 OLED. Shows title, album, x/y, time and a progress bar while playing, plus separate radio and renderer screens. When paused, the bottom line (time, track x/y, length) and the progress bar blink; after 10 minutes of pause the screen goes blank. Blank when stopped. Volume and player pop-ups. |
| `oled_128x64_simple.py` | 128×64 OLED, simpler layout |
| `oled_128x64_classic.py` | pydPiper's original SSD1306 page |
| `lcd_16x2.py`, `lcd_20x4.py` | HD44780 character LCDs |
| `winstar_weh_80x16.py`, `winstar_weg_100x16.py` | Winstar character/graphic OLEDs |

Screens are fully configurable. See **[docs/pages.md](docs/pages.md)**. Put your own page files in `/etc/bsmoodedisplay/pages/`.

## Trying it without hardware

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e .[test]
# Draw in the terminal, from a sample moOde metadata file:
bsmoodedisplay --driver terminal --currentsong tests/fixtures/currentsong_play.txt --no-mpd
# Or write PNG frames:
bsmoodedisplay --driver image --currentsong tests/fixtures/currentsong_play.txt --no-mpd
# Or a window (pip install luma.emulator pygame):
bsmoodedisplay --driver luma_emulator --device pygame --currentsong tests/fixtures/currentsong_play.txt --no-mpd
pytest
```

## Music sources

| `type =` | Notes |
| -------- | ----- |
| `moode` | Reads `currentsong.txt` for metadata and renderers. moOde rewrites that file only every 3 seconds, so while MPD plays, play state, volume and track changes come from MPD (if `use_mpd = yes`, the default), as do the playlist position and exact elapsed time. |
| `mpd` | Any MPD-based player |
| `volumio` | Volumio 2/3 through its REST API. **Community supported: not tested by the author.** |

## Stop on a button (moOde)

moOde's web UI has no Stop button: Play/Pause only pauses, except on web radio. The remotes' STOP key (`mpc stop`) and the play/pause button can stop.

moOde runs a GPIO button's command when the button is released, so a long press can't be detected. Instead, `install.sh` installs `/usr/local/bin/bsmoode-playpause`. A single press toggles play/pause; a double press stops. To use it, set these in moOde under Configure > Peripherals > GPIO buttons:

- **Command** of the play/pause button: `/usr/local/bin/bsmoode-playpause`. Add `,0.4` to change the double-press window (default 0.5 s).
- **Debounce time:** about 30 ms. On moOde 10, debounce comes from lgpio: a press counts only once the pin has stayed at its new level for the whole debounce time. A long debounce therefore swallows short presses, which merges a double press into one, and it delays every button.

A single press acts only after the window has passed, so it reacts about half a second later.

## Writing a display driver

Subclass `bsmoodedisplay.drivers.DisplayDriver` and implement `update(image)`. `image` is a 1-bit PIL image the size of the display. You can also override `clear()` and `cleanup()`. Then select it with `driver = mypackage.mymodule:MyDriver`, or publish it as a `bsmoodedisplay.drivers` entry point. Every option in the `[display]` section is passed to the driver. Music sources plug in the same way (`type = mypackage.mymodule:MySource`, subclassing `bsmoodedisplay.sources.MusicSource`).

## Differences from pydPiper

- Python 3 only. Time values are `datetime` objects, not `moment`. Page files using `utc|timezone+X|strftime+F` work unchanged, and `utc|local|...` uses the configured timezone.
- `pause` is a separate state (pydPiper reported it as `stop`).
- Removed: the weather services (Weather Underground's API no longer exists), RuneAudio, LMS and spop sources, the keg sensor, Docker, and the GPIO HD44780/Winstar drivers. luma's `hd44780`, `ws0010` and `winstar_weh` devices replace those drivers.

## Credits

- [pydPiper](https://github.com/dhrone/pydPiper) by Ron Ritchey (dhrone): the display engine, page format and fonts. See its README for the font credits (AngelCode BMFont, Dwarf Fortress tilesets, WoodUino BigFont).
- [luma.oled / luma.core](https://github.com/rm-hull/luma.oled) by Richard Hull and contributors
- [moOde audio player](https://moodeaudio.org/)

## License

MIT. See [LICENSE](LICENSE).
