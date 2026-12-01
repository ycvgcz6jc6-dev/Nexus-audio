#!/usr/bin/with-contenv bashio
set -e
# rc6 : état d'Inferno (identité Dante, abonnements) au même endroit qu'en rc5 : rien à refaire dans Dante Controller.
export XDG_STATE_HOME=/data/inferno-state
mkdir -p "$XDG_STATE_HOME"
# Shairport Sync (AirPlay) a besoin d'Avahi sur le bus système du conteneur.
mkdir -p /run/dbus
dbus-daemon --system --fork || true
avahi-daemon --daemonize --no-chroot || true
exec python3 /app/main.py
