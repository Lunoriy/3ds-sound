# 3DS Sound

A music player for Linux in the look of the one on the Nintendo 3DS: choose your folders, and the songs play from a spinning record. GTK 4, GStreamer and Python, one file, everything drawn from scratch.

![The record spinning while a song plays](images/spinning.webp)

| Billie Jean | Levitating | Wide window |
| --- | --- | --- |
| ![Playing](images/playing.png) | ![Levitating](images/levitating.png) | ![Wide window](images/wide.png) |

- **Folders** pick one or more with **Folders…**, Ctrl+O or by dropping them onto the window. The first start opens your Music folder.
- **Record** turns at 33⅓ rpm, needs a moment to start and stop, and moves along when you scroll. The cover of the song becomes its label.
- **Songs** MP3, FLAC, M4A, Ogg, Opus, WAV and whatever else GStreamer plays. Repeat folder, repeat one, shuffle or off.
- **Desktop** media keys and the player widget of the desktop work (MPRIS).

No emulator, and no files from Nintendo.

## Install
```sh
sudo pacman -S python-gobject python-numpy gtk4 gst-plugins-base gst-plugins-good gst-libav   # Arch Linux
git clone https://github.com/Lunoriy/3ds-sound.git && cd 3ds-sound
./install.sh            # ./install.sh --remove takes it away again, your music is never touched
```

## Controls
| | |
| --- | --- |
| Click, click again | choose, then open or play |
| Scroll, drag, Up/Down | turn the list |
| Space | pause |
| Left/Right | previous/next song |
| L | repeat mode |
| Esc, right click | back |
| Delete (first page) | take a folder off the list, the files stay |
| F11, Ctrl+Q | full screen, quit |

Settings are in `~/.config/3ds-sound.json`.

## For developers
Tests: `bash tests/test.sh OUT_FOLDER MUSIC_FOLDER` drives the real app in an invisible window. It needs mutter, ffmpeg and the test music described at the top of `tests/test.py`.

MIT, see [LICENSE](LICENSE). Not affiliated with Nintendo.
