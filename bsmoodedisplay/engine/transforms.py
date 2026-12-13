"""Variable transforms used in page files.

A widget variable can be followed by transforms, separated by ``|``.
Each transform can take parameters, separated by ``+``::

    'utc|timezone+Europe/Prague|strftime+%H:%M'
    'elapsed|strftime+%-M:%S'
    'random|onoff'
    'state|select+play+Playing+stop+Stopped'

Supported transforms:

``onoff`` ``truefalse`` ``yesno``
    Boolean to text.
``int``
    Convert to integer (0 if not convertible).
``upper`` ``lower`` ``capitalize`` ``title``
    String case.
``timezone+TZ``
    Convert a datetime to the named IANA timezone.
``local``
    Convert a datetime to the configured local timezone.
``strftime+FMT``
    Format a datetime, or an integer number of seconds (as a duration).
``select+match+replace+match+replace...``
    Replace a value by the first matching pair, or a blank if none match.
"""

import datetime
import logging
import re
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

log = logging.getLogger(__name__)

# Timezone used by the ``local`` transform.  Set by the application from config.
LOCAL_TIMEZONE = None

_GNU_NOPAD = re.compile(r"%-([a-zA-Z])")


def strftime(fmt, value):
    """strftime that also supports the glibc ``%-X`` (no padding) flag everywhere."""
    def repl(m):
        s = value.strftime("%" + m.group(1)).lstrip("0") or "0"
        return s.replace("%", "%%")
    return value.strftime(_GNU_NOPAD.sub(repl, fmt))


def format_seconds(fmt, seconds):
    """Format a duration (in seconds) with a strftime format, like time.gmtime() did."""
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        seconds = 0
    seconds = max(seconds, 0)
    t = time.gmtime(seconds)
    dt = datetime.datetime(2000, 1, 1, t.tm_hour, t.tm_min, t.tm_sec)
    return strftime(fmt, dt)


def get_zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        log.debug("Unknown timezone %s", name)
        return None


def transform(val, name):
    """Apply the transforms encoded in ``name`` (``var|t1+p|t2``) to ``val``."""
    transforms = name.split("|")
    if len(transforms) <= 1:
        return val

    retval = val
    for spec in transforms[1:]:
        parts = spec.split("+")
        request = parts[0].lower()
        params = parts[1:]

        if request in ("onoff", "truefalse", "yesno"):
            if not isinstance(retval, bool):
                return val
            yes, no = {"onoff": ("on", "off"), "truefalse": ("true", "false"), "yesno": ("yes", "no")}[request]
            retval = yes if retval else no

        elif request == "int":
            try:
                retval = int(float(retval))
            except (TypeError, ValueError):
                retval = 0

        elif request in ("upper", "lower", "capitalize", "title"):
            if not isinstance(retval, str):
                log.debug("Transform %s on %s requires a string", request, name)
                return val
            retval = getattr(retval, request)()

        elif request == "local":
            if isinstance(retval, datetime.datetime) and LOCAL_TIMEZONE:
                zone = get_zone(LOCAL_TIMEZONE)
                if zone:
                    retval = retval.astimezone(zone)

        elif request == "timezone":
            if not params:
                retval = "Err"
            elif isinstance(retval, datetime.datetime):
                zone = get_zone(params[0])
                if zone:
                    retval = retval.astimezone(zone)

        elif request == "strftime":
            if not params:
                retval = "Err"
            elif isinstance(retval, datetime.datetime):
                try:
                    retval = strftime(params[0], retval)
                except ValueError:
                    log.debug("Bad strftime format %s", params[0])
                    retval = "Err"
            elif isinstance(retval, (int, float)) and not isinstance(retval, bool):
                retval = format_seconds(params[0], retval)
            else:
                log.debug("strftime expects a datetime or seconds, got %s", type(retval))

        elif request == "select":
            if len(params) == 0 or len(params) % 2:
                retval = "Err"
            else:
                for i in range(0, len(params), 2):
                    if str(retval) == params[i]:
                        retval = params[i + 1]
                        break
                else:
                    retval = " "
        else:
            log.debug("Unknown transform %s", request)

    return retval
