#!/bin/bash
# Install BSMoodeAudioDisplay as a systemd service on Raspberry Pi OS / moOde.
#
#   git clone <repo> && cd BSMoodeAudioDisplay
#   sudo ./install.sh [--device ssd1309] [--address 0x3C] [--pages file.py] [--spi]
#   sudo ./install.sh --uninstall
#
# Re-running the script upgrades the installation and keeps the config.

set -euo pipefail

APP=bsmoodedisplay
PREFIX=/opt/$APP
VENV=$PREFIX/venv
CONFDIR=/etc/$APP
CONF=$CONFDIR/$APP.cfg
UNIT=/etc/systemd/system/$APP.service
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DEVICE=""
ADDRESS=""
PAGES=""
UNINSTALL=0
EXTRAS=""
SPI=0

usage() {
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    echo "Options: --device NAME --address 0xNN --pages FILE --with-lcd --spi --uninstall"
    exit "${1:-0}"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --device) DEVICE="$2"; shift 2 ;;
        --address) ADDRESS="$2"; shift 2 ;;
        --pages) PAGES="$2"; shift 2 ;;
        --with-lcd) EXTRAS="[lcd]"; shift ;;
        --spi) SPI=1; shift ;;
        --uninstall) UNINSTALL=1; shift ;;
        -h|--help) usage 0 ;;
        *) echo "Unknown option $1"; usage 1 ;;
    esac
done

if [ "$(id -u)" -ne 0 ]; then
    echo "Run with sudo: sudo $0 $*" >&2
    exit 1
fi

if [ "$UNINSTALL" -eq 1 ]; then
    systemctl disable --now $APP.service 2>/dev/null || true
    rm -f "$UNIT" /usr/local/bin/bsmoode-playpause
    systemctl daemon-reload
    rm -rf "$PREFIX"
    userdel $APP 2>/dev/null || true
    echo "Uninstalled.  The config in $CONFDIR was kept; remove it with: sudo rm -r $CONFDIR"
    exit 0
fi

echo "==> Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv python3-dev i2c-tools fonts-dejavu-core libjpeg-dev zlib1g-dev libfreetype6-dev libopenjp2-7 >/dev/null

# SPI is enabled only on request: it claims GPIO 7-11, which are often used for buttons.
echo "==> Enabling I2C$([ "$SPI" -eq 1 ] && echo " and SPI")"
if command -v raspi-config >/dev/null; then
    raspi-config nonint do_i2c 0 || true
    if [ "$SPI" -eq 1 ]; then raspi-config nonint do_spi 0 || true; fi
else
    echo "    raspi-config not found: enable I2C yourself (dtparam=i2c_arm=on in config.txt)"
fi

echo "==> Creating service user $APP"
if ! id $APP >/dev/null 2>&1; then
    useradd --system --no-create-home --shell /usr/sbin/nologin $APP
fi
for g in i2c spi gpio; do
    if getent group $g >/dev/null; then usermod -aG $g $APP; fi
done

echo "==> Installing Python package into $VENV"
mkdir -p "$PREFIX"
if [ ! -x "$VENV/bin/python" ]; then
    python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q --upgrade pip
# Build from a clean temporary copy: no root-owned build/ files in the checkout,
# and no stale build reused when the version number has not changed
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
tar -C "$SRC" --exclude=.git --exclude=.venv --exclude=build --exclude='*.egg-info' -cf - . | tar -C "$BUILD" -xf -
"$VENV/bin/pip" install -q --upgrade "$BUILD$EXTRAS"
"$VENV/bin/pip" install -q --force-reinstall --no-deps "$BUILD"

echo "==> Config"
mkdir -p "$CONFDIR/pages"
if [ ! -f "$CONF" ]; then
    cp "$SRC/config/$APP.cfg.example" "$CONF"
    TZ_NAME="$(timedatectl show -p Timezone --value 2>/dev/null || true)"
    [ -n "$TZ_NAME" ] && sed -i "s|^timezone =.*|timezone = $TZ_NAME|" "$CONF"
    echo "    created $CONF"
else
    echo "    keeping existing $CONF"
fi
[ -n "$DEVICE" ] && sed -i "s|^device =.*|device = $DEVICE|" "$CONF"
[ -n "$ADDRESS" ] && sed -i "s|^i2c_address =.*|i2c_address = $ADDRESS|" "$CONF"
[ -n "$PAGES" ] && sed -i "s|^pagefile =.*|pagefile = $PAGES|" "$CONF"

echo "==> Installing button helper /usr/local/bin/bsmoode-playpause"
install -m 755 "$SRC/extras/buttons/bsmoode-playpause" /usr/local/bin/bsmoode-playpause

echo "==> Installing systemd service"
install -m 644 "$SRC/systemd/$APP.service" "$UNIT"
systemctl daemon-reload
systemctl enable $APP.service >/dev/null
systemctl restart $APP.service

echo
echo "Done.  Current display settings:"
grep -E '^(driver|device|i2c_address|pagefile) =' "$CONF" | sed 's/^/    /'
echo
if [ -e /dev/i2c-1 ]; then
    echo "Devices on I2C bus 1 (the display is usually 3c or 3d):"
    i2cdetect -y 1 || true
else
    echo "/dev/i2c-1 does not exist yet: reboot to activate I2C, then check with: i2cdetect -y 1"
fi
if [ -d /var/local/www ] && [ ! -s /var/local/www/currentsong.txt ]; then
    echo
    echo "NOTE: moOde's metadata file is empty or missing."
    echo "      Turn it on in moOde: Configure > Audio > Metadata file."
fi
echo
echo "Logs:    journalctl -u $APP -f"
echo "Config:  $CONF  (then: sudo systemctl restart $APP)"
