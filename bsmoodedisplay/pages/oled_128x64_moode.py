# Page file for 128x64 OLED displays (SSD1306, SSD1309, SH1106) with moOde.
#
# Playing: scrolling title, album, track x/y, elapsed/length and a progress bar.
# Radio: title, station, elapsed.  Renderers (AirPlay, Spotify, ...): title, artist, renderer name.
# Paused: the playing screen with the bottom line (elapsed, x/y, length) and progress bar blinking; after 10 minutes of pause the
# screen goes blank like on stop (saves the OLED).  Stopped: blank screen.
# Volume change and player change pop up for 3 s.
#
# Format reference: docs/pages.md

FONTS = {
    'small': {'default': True, 'file': 'latin1_5x8.fnt', 'size': (5, 8)},
    'large': {'file': 'Vintl01_10x16.fnt', 'size': (10, 16)},
    'tiny': {'file': 'upperasciiwide_3x5_fixed.fnt', 'size': (5, 5)},
}

TRUETYPE_FONTS = {
    'title': {'file': 'DejaVuSans.ttf', 'size': 20},
    'artist': {'file': 'DejaVuSans.ttf', 'size': 14},
    'big35': {'file': 'DejaVuSans.ttf', 'size': 35},
    'big45': {'file': 'DejaVuSans.ttf', 'size': 45},
    'big50': {'file': 'DejaVuSans.ttf', 'size': 50},
}

IMAGES = {}

# scroll effect: ('scroll', direction, distance, speed, gap, hesitatetype, hesitatetime, threshold)
SCROLL = ('scroll', 'left', 2, 1, 100, 'onstart', 3, 128)

WIDGETS = {
    'songprogress': {'type': 'progressbar', 'value': 'elapsed', 'rangeval': (0, 'length'), 'size': (128, 2)},
    'xofy': {'type': 'text', 'format': '{0}/{1}', 'variables': ['playlist_position', 'playlist_length'], 'font': 'large', 'size': (128, 16), 'just': 'center', 'varwidth': True},
    'tracktype': {'type': 'text', 'format': '{0}kHz {1}b {3}ch {2}kbps', 'variables': ['sample', 'bits', 'kbps', 'channels'], 'font': 'small', 'just': 'center', 'size': (128, 8), 'varwidth': True},

    'volumelarge': {'type': 'ttext', 'format': '{0}', 'variables': ['volume'], 'font': 'big50', 'just': 'center', 'varwidth': True, 'size': (128, 40)},
    'volumebar': {'type': 'progressbar', 'value': 'volume', 'rangeval': (0, 100), 'size': (128, 8)},

    'title': {'type': 'ttext', 'format': '{0}', 'variables': ['title'], 'font': 'title', 'varwidth': True, 'effect': SCROLL, 'size': (128, 30), 'just': 'center'},
    'artist': {'type': 'ttext', 'format': '{0}', 'variables': ['artist'], 'font': 'artist', 'varwidth': True, 'effect': SCROLL, 'size': (128, 16), 'just': 'center'},
    'album': {'type': 'ttext', 'format': '{0}', 'variables': ['album'], 'font': 'artist', 'varwidth': True, 'effect': SCROLL, 'size': (128, 16), 'just': 'center'},
    'renderer': {'type': 'text', 'format': '{0}', 'variables': ['actPlayer'], 'font': 'large', 'size': (128, 16), 'just': 'center', 'varwidth': True},

    'elapsed1': {'type': 'text', 'format': '{0}', 'variables': ['elapsed|strftime+%-M:%S'], 'font': 'small', 'size': (30, 8), 'varwidth': True},
    'length1': {'type': 'text', 'format': '{0}', 'variables': ['length|strftime+%-M:%S'], 'font': 'small', 'size': (30, 8), 'just': 'right', 'varwidth': True},
    'elapsed2': {'type': 'text', 'format': '{0}', 'variables': ['elapsed|strftime+%M:%S'], 'font': 'small', 'size': (30, 8), 'varwidth': True},
    'length2': {'type': 'text', 'format': '{0}', 'variables': ['length|strftime+%M:%S'], 'font': 'small', 'size': (30, 8), 'just': 'right', 'varwidth': True},
    'elapsed3': {'type': 'text', 'format': '{0}', 'variables': ['elapsed|strftime+%-H:%M:%S'], 'font': 'small', 'size': (40, 8), 'varwidth': True},
    'length3': {'type': 'text', 'format': '{0}', 'variables': ['length|strftime+%-H:%M:%S'], 'font': 'small', 'size': (40, 8), 'just': 'right', 'varwidth': True},
    'radioelapsed': {'type': 'text', 'format': '{0}', 'variables': ['elapsed|strftime+%-H:%M:%S'], 'font': 'large', 'size': (128, 16), 'just': 'center', 'varwidth': True},

    'ttime': {'type': 'ttext', 'format': '{0}', 'variables': ['utc|local|strftime+%H:%M'], 'font': 'big45', 'just': 'center', 'varwidth': True, 'size': (128, 64)},

    'splash': {'type': 'ttext', 'format': 'moOde', 'font': 'big35', 'just': 'center', 'varwidth': True, 'size': (128, 64)},
    'player': {'type': 'ttext', 'format': '{0}', 'variables': ['actPlayer'], 'font': 'big35', 'just': 'center', 'varwidth': True, 'size': (128, 64)},
}

# A 4th item in a canvas entry is a conditional: the widget is drawn only while it is true.
# While paused the bottom line (elapsed, track x/y, length) and the progress bar blink.
BLINK = "db['state'] != 'pause' or db['blink']"

PLAYING_TOP = [('title', 0, 0), ('album', 0, 25), ('xofy', 0, 47, BLINK)]

# How long a pause keeps the screen on (seconds)
PAUSE_SCREEN = 600

CANVASES = {
    # track shorter than 10 minutes: -M:SS
    'playing1': {'widgets': PLAYING_TOP + [('elapsed1', 0, 50, BLINK), ('length1', 97, 50, BLINK), ('songprogress', 0, 62, BLINK)], 'size': (128, 64)},
    # shorter than an hour: MM:SS
    'playing2': {'widgets': PLAYING_TOP + [('elapsed2', 0, 50, BLINK), ('length2', 97, 50, BLINK), ('songprogress', 0, 62, BLINK)], 'size': (128, 64)},
    # longer: H:MM:SS
    'playing3': {'widgets': PLAYING_TOP + [('elapsed3', 0, 50, BLINK), ('length3', 87, 50, BLINK), ('songprogress', 0, 62, BLINK)], 'size': (128, 64)},
    # web radio: stream title, station name (moOde puts it in album), elapsed
    'playingradio': {'widgets': [('title', 0, 0), ('album', 0, 25), ('radioelapsed', 0, 47, BLINK)], 'size': (128, 64)},
    # AirPlay, Spotify Connect, Bluetooth, ...
    'playingrenderer': {'widgets': [('title', 0, 0), ('artist', 0, 25), ('renderer', 0, 47)], 'size': (128, 64)},

    # Blank while stopped.  For a clock instead, use: 'widgets': [('ttime', 0, 10)]
    'stoptime': {'widgets': [], 'size': (128, 64)},
    'splashw': {'widgets': [('splash', 0, 10)], 'size': (128, 64)},
    'volume_changed': {'widgets': [('volumelarge', 0, 0), ('volumebar', 0, 55)], 'size': (128, 64)},
}

# Sequences are drawn in order; a later active sequence paints over earlier ones.
# Conditionals are Python expressions over db (current values) and dbp (previous values).
SEQUENCES = [
    {
        'name': 'seqPlay',
        'canvases': [
            {'name': 'playingrenderer', 'duration': 999, 'conditional': "db['renderer'] != ''"},
            {'name': 'playingradio', 'duration': 999, 'conditional': "db['renderer'] == '' and db['stream'] == 'webradio'"},
            {'name': 'playing1', 'duration': 999, 'conditional': "db['renderer'] == '' and db['stream'] != 'webradio' and db['length'] < 600"},
            {'name': 'playing2', 'duration': 999, 'conditional': "db['renderer'] == '' and db['stream'] != 'webradio' and 600 <= db['length'] < 3600"},
            {'name': 'playing3', 'duration': 999, 'conditional': "db['renderer'] == '' and db['stream'] != 'webradio' and db['length'] >= 3600"},
        ],
        'conditional': "db['state'] == 'play' or (db['state'] == 'pause' and db['state_seconds'] < %d)" % PAUSE_SCREEN,
    },
    {
        'name': 'seqStop',
        'canvases': [{'name': 'stoptime', 'duration': 9999}],
        'conditional': "db['state'] == 'stop' or (db['state'] == 'pause' and db['state_seconds'] >= %d)" % PAUSE_SCREEN,
    },
    {
        'name': 'seqVolume',
        'coordinates': (0, 0),
        'canvases': [{'name': 'volume_changed', 'duration': 1}],
        'conditional': "db['volume'] != dbp['volume'] and dbp['volume'] != -1",
        'minimum': 3,
    },
    {
        'name': 'seqPlayer',
        'coordinates': (0, 0),
        'canvases': [{'name': 'player', 'duration': 1}],
        'conditional': "db['actPlayer'] != dbp['actPlayer'] and dbp['actPlayer'] != ''",
        'minimum': 3,
    },
    {
        'name': 'seqSplash',
        'canvases': [{'name': 'splashw', 'duration': 999}],
        'conditional': "db['state'] == 'starting'",
    },
]
