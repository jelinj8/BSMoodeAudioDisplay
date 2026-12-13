# Page files

A page file describes what the display shows. It uses the same format as pydPiper page files, so most of them work without changes. A page file is a Python module that defines these dictionaries and lists:

| Name             | Purpose                                                   |
| ---------------- | --------------------------------------------------------- |
| `FONTS`          | Bitmap fonts (`.fnt` + `.png`). One of them must be `'default': True`. |
| `TRUETYPE_FONTS` | TrueType fonts at a given size                            |
| `IMAGES`         | PNG images for `image` and `progressimagebar` widgets     |
| `WIDGETS`        | Things to draw: text, progress bars, images, lines        |
| `CANVASES`       | Widgets placed together at positions; usually the size of the display |
| `SEQUENCES`      | Which canvases to show when                               |

> Page files are Python code, and conditionals are evaluated with `eval()`. Only use page files from sources you trust.

The service looks for a page file in three places, in this order:

1. the path as given
2. `/etc/bsmoodedisplay/pages/`
3. the bundled `bsmoodedisplay/pages/`

To customise a bundled page, copy it into `/etc/bsmoodedisplay/pages/`, edit it, and set `pagefile =` to its name.

## A minimal example

```python
FONTS = {
    'normal': {'default': True, 'file': 'latin1_5x8.fnt', 'size': (5, 8)},
}

WIDGETS = {
    'artist': {'type': 'text', 'format': '{0}', 'variables': ['artist'], 'font': 'normal'},
    'title':  {'type': 'text', 'format': '{0}', 'variables': ['title'], 'font': 'normal'},
    'time':   {'type': 'text', 'format': 'Time\n{0}', 'variables': ['utc|local|strftime+%H:%M'],
               'font': 'normal', 'just': 'center', 'size': (80, 16)},
}

CANVASES = {
    'playingsong': {'widgets': [('artist', 0, 0), ('title', 0, 8)], 'size': (80, 16)},
}

SEQUENCES = [
    {'name': 'seqPlay', 'canvases': [{'name': 'playingsong', 'duration': 15}],
     'conditional': "db['state'] == 'play'"},
    {'name': 'seqStop', 'canvases': [{'name': 'time', 'duration': 9999}],
     'conditional': "db['state'] != 'play'"},
]
```

## Widgets

Every widget has a `type`. A `size` of `(w, h)`, where allowed, sets the widget's minimum size. Content larger than that is cut off, unless the widget has a scroll effect.

### text: bitmap font text
- `format`: Python format string, e.g. `'{0} - {1}'`
- `variables`: list of variable names (with optional [transforms](#transforms))
- `font`: name from `FONTS`
- `just`: `left`, `center`, `right`, or `centerchar` (keeps characters on the grid of character displays)
- `varwidth`: `True` for proportional spacing, `False` for fixed width
- `size`

### ttext: TrueType text
Same keys as `text`, but `font` names an entry in `TRUETYPE_FONTS`. Example: `'title': {'file': 'DejaVuSans.ttf', 'size': 20}`. The font file is looked up by name in the system font directories, so install `fonts-dejavu-core` for DejaVu.

### progressbar
- `value`: a variable name or a number
- `rangeval`: `(low, high)`; each end can be a variable name or a number, e.g. `(0, 'length')`
- `size`: `(w, h)`. Bars 3 or more pixels high are drawn with an outline; thinner bars are a solid line.

### progressimagebar
- `image`: name from `IMAGES`. The fill shows through the image's transparent region.
- `value`, `rangeval`: as for `progressbar`
- `direction`: `left`, `right`, `up` or `down`

### image
- `image`: name from `IMAGES`
- `size`: optional crop

### line, rectangle
- `point`: `(x, y)`, the far corner from the origin
- line: `color` (0 or 1)
- rectangle: `fill` and `outline` (0 or 1)

### Effects
Add `'effect': (...)` to any widget or canvas.

`('scroll', direction, distance, speed, gap, hesitatetype, hesitatetime, threshold)`

| Parameter      | Meaning |
| -------------- | ------- |
| `direction`    | `left`, `right`, `up` or `down` |
| `distance`     | pixels moved per step |
| `speed`        | move every n-th frame (1 = every frame) |
| `gap`          | blank pixels between the end and the repeated start |
| `hesitatetype` | when to pause: `none`, `onstart` (once after the content changes) or `onloop` (after each loop) |
| `hesitatetime` | how long to pause, in seconds |
| `threshold`    | only scroll if the content is wider (or taller) than this many pixels |

For character displays, use a `distance` and a `gap` that are multiples of 5.

`('popup', dheight, duration, pduration)`: shows the top `dheight` pixels for `duration` seconds, then slides down to the bottom and stays there for `pduration` seconds.

## Canvases

```python
'playing': {'widgets': [('title', 0, 0), ('album', 0, 25)], 'size': (128, 64)}
```

Each entry is a tuple `(widget name, x, y)`, or `(widget name, x, y, conditional)`. With a conditional, the widget is drawn only while the expression is true. It is evaluated every frame, like sequence conditionals. For example, to make the elapsed time blink while paused:

```python
('elapsed', 0, 50, "db['state'] != 'pause' or db['blink']")
```

## Sequences

| Key             | Meaning |
| --------------- | ------- |
| `name`          | for log messages |
| `conditional`   | when the sequence is active (Python expression) |
| `canvases`      | list of `{'name': ..., 'duration': seconds, 'conditional': ...}`, shown in turn. A canvas is skipped while its conditional is false. |
| `coordinates`   | where to draw (default `(0, 0)`) |
| `minimum`       | once active, stay active at least this long (for pop-ups) |
| `coolingperiod` | after being active, stay inactive for this long |

All active sequences are drawn in list order, so later ones paint over earlier ones. Put pop-ups (volume, player change) after the main screens.

Conditionals can read `db` (the current values) and `dbp` (the values from the previous frame), so a pop-up can react to a change:

```python
'conditional': "db['volume'] != dbp['volume'] and dbp['volume'] != -1"
```

## Variables

### Player
| Variable | Description |
| -------- | ----------- |
| `state` | `play`, `pause`, `stop` (`starting` during the splash screen) |
| `title`, `artist`, `album` | track metadata. For moOde radio, `album` is the station name and `title` is the stream title. |
| `elapsed`, `length` | seconds |
| `playlist_position`, `playlist_length` | track x of y (needs MPD) |
| `playlist_display` | `"3/11"` or `"Radio"` |
| `volume` | 0–100 (-1 = unknown) |
| `mute` | `True` / `False` |
| `random`, `repeat`, `single` | booleans |
| `random_onoff`, `repeat_onoff`, `single_onoff` | `On` / `Off` |
| `actPlayer` | `MPD`, `AirPlay`, `Spotify`, `Bluetooth`, `Squeezelite`, `Roon`, ... |
| `renderer` | moOde renderer name while a renderer is active, otherwise empty |
| `stream` | `webradio`, `not webradio`, or `renderer` |
| `encoding` | `FLAC`, `MP3`, `webradio`, ... |
| `sample`, `bits`, `channels`, `kbps` | e.g. `44.1`, `16`, `2`, `"1411"` |
| `samplerate`, `bitdepth`, `bitrate`, `tracktype` | formatted, e.g. `44.1 kHz`, `16 bits`, `1411 kbps`, `FLAC Stereo 16 bit 44.1 kHz` |
| `outrate` | moOde output format, e.g. `PCM 16/44.1 kHz, 2ch` |
| `coverurl`, `file` | from moOde |
| `elapsed_formatted`, `remaining` | `1:15/4:14`, `2:59` |
| `state_seconds` | seconds since `state` last changed, e.g. to blank the screen after a long pause: `db['state'] == 'pause' and db['state_seconds'] >= 600` |
| `blink` | `True` and `False` in turn, each for `blink_interval` seconds (`[system]`, default 1), for blinking widgets |

### System
| Variable | Description |
| -------- | ----------- |
| `utc` | current time (use with transforms) |
| `localtime` | current time in the configured timezone |
| `time` | `HH:MM`, or `H:MM AM` when `time24hour = false` |
| `ip` | IP address |
| `system_temp_formatted`, `system_tempc`, `system_tempf` | CPU temperature |
| `disk_avail`, `disk_availp`, `disk_used`, `disk_usedp` | root filesystem |

The pydPiper weather variables (`outside_*`) still exist, so old page files load, but they are always empty.

## Transforms

To transform a variable, add transforms after its name, separated by `|`. Parameters follow `+`:

| Transform | Example | Result |
| --------- | ------- | ------ |
| `local` | `utc\|local\|strftime+%H:%M` | time in the configured timezone |
| `timezone+TZ` | `utc\|timezone+Europe/Prague\|strftime+%H:%M` | time in that timezone |
| `strftime+FMT` | `elapsed\|strftime+%-M:%S` | formats a time, or a number of seconds as a duration. `%-X` removes zero padding. |
| `onoff`, `yesno`, `truefalse` | `random\|onoff` | `on` / `off` |
| `upper`, `lower`, `capitalize`, `title` | `title\|upper` | changes case |
| `int` | `outside_temp_max\|int` | integer |
| `select+m1+r1+m2+r2...` | `state\|select+play+Playing+stop+Stopped` | the replacement for the first match, or a blank |

## Fonts

These bitmap fonts are bundled:

| Font | Notes |
| ---- | ----- |
| `latin1_5x8.fnt` | 5×8, full Latin-1 |
| `latin1_5x8_fixed.fnt` | for character displays |
| `latin1_5x8_lcd.fnt` | HD44780 look |
| `latin1_5x8_lcd_polish.fnt` | HD44780 look, Polish characters |
| `Vintl01_10x16.fnt` | 10×16, full Latin-1 |
| `Vintl01_10x16_fixed.fnt` | 10×16, for character displays |
| `BigFont_10x16.fnt`, `BigFont_10x16_fixed.fnt` | 10×16 |
| `upperascii_3x5.fnt` | 3×5, uppercase only |
| `upperasciiwide_3x5_fixed.fnt` | 5×5 cells, for character displays |

Put your own fonts (`.fnt` + `.png`, in AngelCode BMFont text format) next to your page file. The page file's directory is searched first.

Characters with diacritics (č, ř, ž, ...) are missing from the Latin-1 bitmap fonts and show up as `?`. Use a TrueType font (`ttext`) for them, like the default moOde page does for title, artist and album.
