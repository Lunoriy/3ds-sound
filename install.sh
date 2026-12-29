#!/bin/sh
# Installs 3DS Sound for the current user. --remove takes it away again; the music is never touched.
set -eu
cd "$(dirname "$0")"
id=io.github.lunoriy.Sound3DS
data="${XDG_DATA_HOME:-$HOME/.local/share}"; app="$data/3ds-sound"; bin="$HOME/.local/bin/3ds-sound"; desktop="$data/applications/$id.desktop"; icon="$data/icons/hicolor/scalable/apps/$id.svg"; glass="$data/icons/GlasIcons/scalable/apps/$id.svg"
if [ "${1:-}" = "--remove" ]; then rm -f "$app/sound3ds.py" "$bin" "$desktop" "$icon" "$glass" "${XDG_CONFIG_HOME:-$HOME/.config}/3ds-sound.json"; rmdir "$app" 2>/dev/null || true; echo "Removed."; exit 0; fi
python3 -c 'import numpy, gi; [gi.require_version(*x) for x in (("Gtk","4.0"),("Gst","1.0"),("GstPbutils","1.0"))]; from gi.repository import Gtk, GstPbutils' ||
  { echo "Missing packages: sudo pacman -S python-gobject python-numpy gtk4 gst-plugins-base gst-plugins-good gst-libav"; exit 1; }
mkdir -p "$app" "$(dirname "$bin")" "$(dirname "$desktop")" "$(dirname "$icon")"
cp sound3ds.py "$app/"; cp icon.svg "$icon"; if [ -d "$(dirname "$glass")" ]; then cp icon.svg "$glass"; fi
rm -f "$bin"; printf '#!/bin/sh\nexec python3 "%s/sound3ds.py" "$@"\n' "$app" > "$bin"; chmod +x "$bin"
cat > "$desktop" <<END
[Desktop Entry]
Type=Application
Name=3DS Sound
GenericName=Music player
Comment=Your music folders on a spinning record
Exec="$bin" %F
Icon=$id
Categories=AudioVideo;Audio;Player;
Keywords=Music;Nintendo;3DS;2DS;Record;Vinyl;
StartupWMClass=$id
StartupNotify=true
END
update-desktop-database "$data/applications" 2>/dev/null || true
for t in hicolor GlasIcons; do gtk-update-icon-cache -qtf "$data/icons/$t" 2>/dev/null || true; done
echo "Done. Start it from the app menu or with: 3ds-sound"
