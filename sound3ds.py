#!/usr/bin/env python3
"""3DS Sound: pick your music folders and play them from a spinning record, in the look of the Nintendo 3DS music player."""
import json, math, os, random, re, sys, threading, unicodedata
from pathlib import Path
os.environ.setdefault('GSK_RENDERER', 'gl')           # half the CPU time of the Vulkan one on NVIDIA
import gi
for n, v in (('Gtk', '4.0'), ('Gdk', '4.0'), ('Gsk', '4.0'), ('Gst', '1.0'), ('GstPbutils', '1.0')): gi.require_version(n, v)
from gi.repository import Gtk, Gdk, Gsk, Gst, GstPbutils, Gio, GLib, Graphene, Pango
import numpy as np

ID = 'io.github.lunoriy.Sound3DS'
CONF = Path(GLib.get_user_config_dir())/'3ds-sound.json'
EXT = {'.mp3', '.flac', '.m4a', '.aac', '.ogg', '.oga', '.opus', '.wav', '.wma', '.aif', '.aiff', '.ape', '.wv', '.mka'}
LOOPS = ['folder', 'one', 'shuffle', 'off']
FONT = 'Nunito, Rounded Mplus 1c, Varela Round, Cantarell, Noto Sans CJK JP, Sans'
STEP, START = 13.4, 20.0                      # degrees between two entries and position of the blue bar, as on the 3DS
RPM = 200.0                                   # degrees per second, 33 1/3 turns a minute


def col(h, a=1.0):
    r = Gdk.RGBA(); r.parse(h); r.alpha = a; return r
def rect(x, y, w, h): return Graphene.Rect().init(x, y, w, h)
def pt(x, y): return Graphene.Point().init(x, y)
def rrect(x, y, w, h, r):
    q = Gsk.RoundedRect(); q.init_from_rect(rect(x, y, w, h), r); return q
def stops(*a):
    o = []
    for p, c in a: s = Gsk.ColorStop(); s.offset = p; s.color = c; o.append(s)
    return o
def natural(s): return [(0, int(x), '') if x.isdecimal() else (1, 0, x.casefold()) for x in re.split(r'(\d+)', s)]
def nfc(s): return unicodedata.normalize('NFC', s)              # files from a Mac split ガ into two signs
def clock(s): s = max(0, int(s)); return f'{s//3600}:{s//60%60:02}:{s%60:02}'


# ---------------------------------------------------------------- folders
class Item:
    __slots__ = ('path', 'dir', 'title', 'artist', 'album', 'known')
    def __init__(s, path, is_dir):
        s.path = path; s.dir = is_dir; s.title = nfc((path.name or str(path)) if is_dir else path.stem); s.artist = s.album = ''; s.known = is_dir

def is_song(name): return os.path.splitext(name)[1].lower() in EXT

def has_music(d, depth=6):
    """Whether a folder is worth showing: a song in it or somewhere below."""
    try:
        subs = []
        with os.scandir(d) as it:
            for e in it:
                if e.name.startswith('.'): continue
                if e.is_dir(): subs.append(e.path)
                elif is_song(e.name): return True
        return depth > 0 and any(has_music(x, depth-1) for x in subs)
    except OSError: return False

def listing(d):
    ds, fs = [], []
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.name.startswith('.'): continue
                if e.is_dir(): ds.append(e.name)
                elif is_song(e.name): fs.append(e.name)
    except OSError: return []
    return [Item(d/n, True) for n in sorted(ds, key=natural) if has_music(d/n)] + [Item(d/n, False) for n in sorted(fs, key=natural)]


# ---------------------------------------------------------------- shapes
def vinyl(n=1400):
    """The record as a picture, seen from above."""
    rng = np.random.default_rng(3); y, x = np.mgrid[0:n, 0:n].astype(np.float32); c = (n-1)/2; x -= c; y -= c
    r = np.hypot(x, y)/(n/2); th = np.arctan2(y, x)
    lines = np.interp(np.arange(4096), np.arange(0, 4096, 3), rng.normal(0, 1, 1366))
    v = 20 + 5.5*lines[np.clip(r*4095, 0, 4095).astype(int)]
    sheen = np.zeros_like(v)                                                       # uneven streaks of light that travel with the record, so that you see it turn
    for at, wide, much in ((.3, .20, 1.), (.72, .07, .55), (2.2, .10, .60), (3.5, .26, .85), (4.15, .06, .5), (5.3, .13, .7)):
        d = np.abs((th - at - .22*(r-.7) + np.pi) % (2*np.pi) - np.pi); sheen += much*np.exp(-(d/wide)**2)
    v += sheen*(98 + 16*lines[np.clip(r*2047, 0, 4095).astype(int)])
    for g in (.47, .58, .66, .77, .86):                                            # gaps between the songs
        v = np.where(np.abs(r-g) < .0045, 9, v); v = np.where(np.abs(r-g-.006) < .0013, 62, v)
    v = np.where(r > .965, 24, v); v = np.where(np.abs(r-.968) < .0018, 70, v); v = np.where(np.abs(r-.992) < .004, 95, v); v = np.where(r < .375, 13, v)
    a = np.clip((1-r)*n/2, 0, 1); p = np.empty((n, n, 4), np.uint8); v = np.clip(v, 0, 255)*a
    p[..., 0] = v; p[..., 1] = v; p[..., 2] = np.clip(v*1.05, 0, 255); p[..., 3] = a*255
    return Gdk.MemoryTexture.new(n, n, Gdk.MemoryFormat.R8G8B8A8_PREMULTIPLIED, GLib.Bytes.new(p.tobytes()), n*4)

def ellipse(cx, cy, rx, ry):
    b = Gsk.PathBuilder.new(); k = .5523
    b.move_to(cx+rx, cy); b.cubic_to(cx+rx, cy+ry*k, cx+rx*k, cy+ry, cx, cy+ry); b.cubic_to(cx-rx*k, cy+ry, cx-rx, cy+ry*k, cx-rx, cy)
    b.cubic_to(cx-rx, cy-ry*k, cx-rx*k, cy-ry, cx, cy-ry); b.cubic_to(cx+rx*k, cy-ry, cx+rx, cy-ry*k, cx+rx, cy); b.close(); return b.to_path()

def fill(sn, path, c): sn.append_fill(path, Gsk.FillRule.WINDING, c)

def poly(sn, c, *p):
    b = Gsk.PathBuilder.new(); b.move_to(*p[0])
    for q in p[1:]: b.line_to(*q)
    b.close(); fill(sn, b.to_path(), c)

def note(sn, x, y, k, c):
    """Two joined notes, k = height."""
    for ex, ey in ((.18, .84), (.74, .72)): fill(sn, ellipse(x+k*ex, y+k*ey, k*.19, k*.145), c)
    for ax, ay in ((.30, .16), (.86, .04)): sn.append_color(c, rect(x+k*ax, y+k*ay, k*.075, k*.68))
    poly(sn, c, (x+k*.30, y+k*.14), (x+k*.935, y), (x+k*.935, y+k*.22), (x+k*.30, y+k*.36))

def folder(sn, x, y, k, c):
    poly(sn, c, (x, y+k*.14), (x+k*.38, y+k*.14), (x+k*.48, y+k*.27), (x+k, y+k*.27), (x+k, y+k*.88), (x, y+k*.88))


# ---------------------------------------------------------------- playing
class Player:
    def __init__(s, changed):
        s.changed = changed; s.bin = Gst.ElementFactory.make('playbin3', None) or Gst.ElementFactory.make('playbin', None)
        s.bin.set_property('video-sink', Gst.ElementFactory.make('fakesink', None))
        s.queue = []; s.at = -1; s.playing = False; s.mode = 'folder'; s.fails = 0; s.past = []; s.message = ''; s.dead = None
        b = s.bin.get_bus(); b.add_signal_watch(); b.connect('message::eos', lambda *_: s.ended()); b.connect('message::error', s.failed)
        b.connect('message::duration-changed', lambda *_: s.changed()); b.connect('message::async-done', lambda *_: s.fine())
    @property
    def item(s): return s.queue[s.at] if 0 <= s.at < len(s.queue) else None
    def fine(s): s.fails = 0; s.message = ''; s.changed()
    def play(s, queue, at): s.queue = queue; s.at = at; s.past = []; s.fails = 0; s.start()
    def load(s, state):
        s.dead = None; s.bin.set_state(Gst.State.READY); s.bin.set_property('uri', s.item.path.as_uri()); s.bin.set_state(state); s.playing = state == Gst.State.PLAYING; s.changed()
    def start(s):
        if s.item: s.load(Gst.State.PLAYING)
    def toggle(s):
        if s.item: s.playing = not s.playing; s.bin.set_state(Gst.State.PLAYING if s.playing else Gst.State.PAUSED); s.changed()
    def stop(s): s.bin.set_state(Gst.State.NULL); s.playing = False
    def step(s, d):
        n = len(s.queue)
        if not n: return
        if d < 0 and s.position() > 3: return s.seek(0)                             # first back to the start of the song
        if s.mode == 'shuffle' and n > 1:
            if d > 0: s.past.append(s.at); s.at = random.choice([i for i in range(n) if i != s.at])
            elif s.past: s.at = s.past.pop()
        else: s.at = (s.at + d) % n
        s.start()
    def ended(s):
        if s.mode == 'one': s.start()
        elif s.mode == 'off' and s.at + 1 >= len(s.queue): s.at = 0; s.load(Gst.State.PAUSED)
        else: s.step(1)
    def failed(s, bus, m):
        if not s.item or s.dead is s.item: return                                       # one broken file reports several errors
        s.dead = s.item
        print('Could not play', s.item.path, m.parse_error()[0].message, file=sys.stderr); s.fails += 1; s.message = f'Could not play {s.item.title}'; s.bin.set_state(Gst.State.READY)
        if s.mode == 'one' or s.fails >= min(20, len(s.queue)): s.playing = False; s.changed(); return
        s.changed(); bad = s.item; GLib.timeout_add(700, lambda: s.step(1) if s.playing and s.item is bad else None)
    def position(s):
        ok, t = s.bin.query_position(Gst.Format.TIME); return t/Gst.SECOND if ok else 0
    def duration(s):
        ok, t = s.bin.query_duration(Gst.Format.TIME); return t/Gst.SECOND if ok and t > 0 else 0
    def seek(s, t):
        if s.item: s.bin.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, int(max(0, t)*Gst.SECOND)); s.changed()


class Tags:
    """Reads titles and covers in the background."""
    def __init__(s, done): s.done = done; s.jobs = []; s.cv = threading.Condition(); threading.Thread(target=s.run, daemon=True).start()
    def want(s, items):
        with s.cv: s.jobs = [i for i in items if not i.known]; s.cv.notify()
    def first(s, item):
        with s.cv: s.jobs = [item] + [i for i in s.jobs if i is not item]; s.cv.notify()
    def run(s):
        d = GstPbutils.Discoverer.new(5*Gst.SECOND)
        while True:
            with s.cv:
                while not s.jobs: s.cv.wait()
                i = s.jobs.pop(0)
            t = ['', '', '']; img = None
            try:
                g = d.discover_uri(i.path.as_uri()).get_tags()
                if g:
                    for n, k in enumerate(('title', 'artist', 'album')): ok, x = g.get_string(k); t[n] = x if ok and x else ''
                    for k in ('image', 'preview-image'):
                        ok, smp = g.get_sample(k)
                        if ok and not img: b = smp.get_buffer(); img = b.extract_dup(0, b.get_size())
            except GLib.Error: pass
            if not img:
                for n in ('cover.jpg', 'folder.jpg', 'cover.png', 'Cover.jpg', 'Folder.jpg', 'front.jpg'):
                    try: img = (i.path.parent/n).read_bytes(); break
                    except OSError: pass
            GLib.idle_add(s.store, i, *t, img)
    def store(s, i, t, a, al, img): i.title = nfc(t or i.path.stem); i.artist = nfc(a); i.album = nfc(al); i.known = True; s.done(i, img)


# ---------------------------------------------------------------- the picture. All sizes in units of the 3DS screen (320 wide), scaled to the window
class Plate(Gtk.Widget):
    def __init__(s, app):
        super().__init__(hexpand=True, vexpand=True, focusable=True)
        s.app = app; s.disc = vinyl(); s.cover = None; s.angle = 0.; s.speed = 0.; s.view = 0.; s.last = 0; s.tick = 0; s.hits = []; s.down = None; s.over = None; s.seekto = None; s.marq = 0.; s.acc = 0.; s.rec = 0; s.bar = (0, 1); s.nodes = {}; s.rev = 0
        c = Gtk.GestureDrag(); c.connect('drag-begin', s.press); c.connect('drag-update', s.drag); c.connect('drag-end', s.release); s.add_controller(c)
        w = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL); w.connect('scroll', s.wheel); s.add_controller(w)
        m = Gtk.EventControllerMotion(); m.connect('motion', s.move); m.connect('leave', lambda *_: s.move(None, -1, -1)); s.add_controller(m)
        r = Gtk.GestureClick(button=3); r.connect('pressed', lambda *_: app.back()); s.add_controller(r)
    def do_measure(s, o, f): return (320, 640, -1, -1) if o == Gtk.Orientation.HORIZONTAL else (264, 528, -1, -1)
    def wake(s):
        s.rev += 1; s.queue_draw()
        if not s.tick: s.last = 0; s.tick = s.add_tick_callback(s.frame)
    def frame(s, w, fc):
        now = fc.get_frame_time(); dt = min(.05, (now-s.last)/1e6) if s.last else .016; s.last = now; a = s.app
        goal = RPM if a.player.playing else 0; s.speed += (goal-s.speed)*(1-math.exp(-dt*(3.2 if goal else 2.2)))     # the motor needs a moment, both ways
        if abs(goal-s.speed) < .4: s.speed = goal
        old = s.view; s.view += (a.sel-s.view)*(1-math.exp(-dt*16))
        if abs(a.sel-s.view) < .002: s.view = float(a.sel)
        s.angle = (s.angle + s.speed*dt + (s.view-old)*STEP) % 360; s.marq += dt*28; s.queue_draw()                    # browsing turns the record along
        if s.speed == 0 and s.view == a.sel and not a.player.playing: s.tick = 0; return False
        return True

    # pointer
    def geo(s): k = min(s.get_width()/320, s.get_height()/264); return k, s.get_width()/k, s.get_height()/k
    def hit(s, x, y): return next((n for n, (a, b, w, h) in reversed(s.hits) if a <= x < a+w and b <= y < b+h), None)
    def move(s, c, x, y):
        k = s.geo()[0]; h = s.hit(x/k, y/k)
        if h != s.over: s.over = h; s.set_cursor_from_name('pointer' if h is not None else None); s.queue_draw()
    def press(s, g, x, y):
        s.grab_focus(); k = s.geo()[0]; x /= k; y /= k; s.down = s.hit(x, y); s.p0 = (x, y); s.sel0 = s.app.sel; s.moved = False
        if s.down == 'seek': s.seekx(x)
        s.queue_draw()
    def seekx(s, x): a, w = s.bar; s.seekto = min(1, max(0, (x-a)/w)); s.queue_draw()
    def drag(s, g, dx, dy):
        k = s.geo()[0]; dx /= k; dy /= k
        if s.down == 'seek': s.seekx(s.p0[0]+dx)
        elif (s.down is None or isinstance(s.down, int)) and s.p0[1] < s.rec and (s.moved or abs(dy) > 7): s.moved = True; s.app.select(s.sel0 - round(dy/27))
    def release(s, g, dx, dy):
        d, s.down = s.down, None; k = s.geo()[0]; a = s.app
        if d == 'seek' and s.seekto is not None: a.player.seek(s.seekto*a.player.duration()); s.seekto = None
        elif d is not None and not s.moved and s.hit(s.p0[0]+dx/k, s.p0[1]+dy/k) == d:
            if not isinstance(d, int): a.do(d)
            elif d == a.sel: a.enter()
            else: a.select(d)
        s.queue_draw()
    def wheel(s, c, dx, dy):
        s.acc += dy; n = int(s.acc)
        if n: s.acc -= n; s.app.select(s.app.sel + n)
        return True

    # drawing
    def cached(s, sn, name, key, draw):
        """Parts that rarely change are only drawn anew when their key does, together with their clickable spots."""
        c = s.nodes.get(name)
        if not c or c[0] != key: old, s.hits = s.hits, []; q = Gtk.Snapshot(); draw(q); c = s.nodes[name] = (key, q.to_node(), s.hits); s.hits = old
        if c[1]: sn.append_node(c[1])
        s.hits += c[2]
    def pango(s, t, size, bold=False):
        l = s.create_pango_layout(t); f = Pango.FontDescription(FONT); f.set_absolute_size(size*Pango.SCALE); f.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.SEMIBOLD); l.set_font_description(f); return l
    def text(s, sn, t, x, y, size, c, width=0, center=False, bold=False, shadow=None):
        l = s.pango(t, size, bold)
        if width:
            l.set_width(int(width*Pango.SCALE)); l.set_ellipsize(Pango.EllipsizeMode.END)
            if center: l.set_alignment(Pango.Alignment.CENTER)
        w, h = (v/Pango.SCALE for v in l.get_size()); px = x-w/2 if center and not width else x
        for c2, o in ((shadow, .9), (c, 0)):
            if c2: sn.save(); sn.translate(pt(px+o*.6, y-h/2+o)); sn.append_layout(l, c2); sn.restore()
    def button(s, sn, n, x, y, w, h, dark=False, off=False, r=7):
        p = s.down == n; e = 1 if p else 0; hv = s.over == n and not p
        if not off: s.hits.append((n, (x, y, w, h)))
        q = rrect(x, y+e, w, h, r); sn.append_outset_shadow(q, col('#000', .35), 0, 1, 0, 1.5); sn.push_rounded_clip(q)
        a, b = (('#6b6562' if hv else '#5a5654'), '#2b2826') if dark else (('#cfc8c2', '#e6e0da') if p else ('#ffffff' if hv else '#f8f5f1', '#cdc6bf'))
        sn.append_linear_gradient(rect(x, y+e, w, h), pt(x, y+e), pt(x, y+e+h), stops((0, col(a)), (.45, col(a)), (1, col(b)))); sn.pop()
        sn.append_border(q, [.6]*4, [col('#000' if dark else '#fff', .55)]*4); return e
    def veil(s, sn, x, y, w, h, r=7): sn.push_rounded_clip(rrect(x, y, w, h, r)); sn.append_color(col('#2a70ea', .55), rect(x, y, w, h)); sn.pop()      # switched off

    def do_snapshot(s, sn):
        p = s.app.player; k, W, H = s.geo(); s.hits = []; sn.save(); sn.scale(k, k); sn.push_clip(rect(0, 0, W, H))
        strip = 20 if p.item else 0; panel = 88; s.rec = H-panel
        s.draw_record(sn, W, strip, s.rec)
        if strip: s.draw_title(sn, W, strip)
        dur, pos = (p.duration(), p.position()) if p.item else (0, 0); f = s.seekto if s.seekto is not None else min(1, pos/dur) if dur else 0
        t = f'{clock(f*dur if s.seekto is not None else pos)} / {clock(dur)}'; f = round(f*W*4)/W/4; s.cached(sn, 'panel', (W, H, s.rev, s.down, s.over, p.mode, t, f), lambda q: s.draw_panel(q, W, H, panel, f, t))
        sn.pop(); sn.restore()

    def draw_record(s, sn, W, top, rec):
        a = s.app; p = a.player; h = rec-top; size = (W, top, rec)
        cx, cy, rx, ry = W*.735, top+h*.31, W*.715, h*.655; lr = rx*.34; by = cy + ry*math.sin(math.radians(START)); s.cached(sn, 'floor', size, lambda q: s.draw_floor(q, W, rec, cx, cy, rx, ry)); sn.push_clip(rect(0, top, W, h))
        sn.save(); sn.translate(pt(cx, cy)); sn.scale(1, ry/rx); sn.save(); sn.rotate(s.angle)                              # seen from the side like on the console
        sn.append_scaled_texture(s.disc, Gsk.ScalingFilter.TRILINEAR, rect(-rx, -rx, 2*rx, 2*rx)); s.cached(sn, 'label', (size, id(s.cover)), lambda q: s.draw_label(q, lr)); sn.restore()
        s.cached(sn, 'light', size, lambda q: s.draw_light(q, rx, lr)); sn.restore()
        s.cached(sn, 'list', (size, s.rev, s.view), lambda q: s.draw_list(q, W, top, cx, cy, rx, ry, lr, by))
        if a.items: t = 5+1.2*math.sin(s.marq/4) if p.playing else 5; poly(sn, col('#fff'), (4, by-7), (t*2+9, by), (4, by+7)); poly(sn, col('#e02a2a'), (5.6, by-4.6), (5.6+t*2, by), (5.6, by+4.6))
        sn.pop()

    def draw_floor(s, sn, W, rec, cx, cy, rx, ry):
        T = 22; sn.append_color(col('#e7ded5'), rect(0, 0, W, rec))                                        # chequered floor
        for i in range(int(W/T)+1):
            for j in range(int(rec/T)+1):
                if (i+j) % 2: sn.append_color(col('#ddd3c9'), rect(i*T, j*T, T, T))
        fill(sn, ellipse(cx-3, cy+7, rx, ry), col('#4a3a30', .28)); fill(sn, ellipse(cx, cy+3.2, rx, ry), col('#0a0a0b'))

    def draw_label(s, sn, lr):
        sn.push_rounded_clip(rrect(-lr, -lr, 2*lr, 2*lr, lr))
        if s.cover:
            iw, ih = s.cover.get_width(), s.cover.get_height(); f = 2*lr/min(iw, ih); sn.append_scaled_texture(s.cover, Gsk.ScalingFilter.TRILINEAR, rect(-iw*f/2, -ih*f/2, iw*f, ih*f))
        else:
            sn.append_linear_gradient(rect(-lr, -lr, 2*lr, 2*lr), pt(0, -lr), pt(0, lr), stops((0, col('#4b8cf7')), (.5, col('#2a70ea')), (.5, col('#1d55bd')), (1, col('#1a4aa6'))))
            for q in (.93, .88): sn.append_border(rrect(-lr*q, -lr*q, 2*lr*q, 2*lr*q, lr*q), [lr*.012]*4, [col('#fff', .55)]*4)
            note(sn, -lr*.27, -lr*.78, lr*.5, col('#fff')); s.text(sn, '3DS SOUND', 0, lr*.42, lr*.17, col('#fff'), center=True, bold=True); s.text(sn, '33⅓', 0, lr*.66, lr*.13, col('#fff', .8), center=True)
        sn.pop()

    def draw_light(s, sn, rx, lr):                                                                              # stays where the lamp is while the record turns
        none = col('#fff', 0); sn.push_rounded_clip(rrect(-rx*.99, -rx*.99, rx*1.98, rx*1.98, rx*.99))
        sn.append_conic_gradient(rect(-rx, -rx, 2*rx, 2*rx), pt(0, 0), 0, stops((0, col('#fff', .10)), (.06, none), (.40, none), (.47, col('#fff', .08)), (.515, col('#fff', .22)), (.56, col('#fff', .07)), (.63, none), (.72, none), (.775, col('#dfe8ff', .10)), (.83, none), (.94, none), (1, col('#fff', .10)))); sn.pop()
        for q, c in ((.075, '#8d8d92'), (.055, '#d9d9de'), (.028, '#55555a')): fill(sn, ellipse(0, 0, lr*q, lr*q), col(c))

    def draw_list(s, sn, W, top, cx, cy, rx, ry, lr, by):
        a = s.app; p = a.player; items = a.items; lab = lr*ry/rx                                                  # the blue bar marks the chosen entry
        if not items: s.text(sn, 'No music in this folder' if a.path else 'Choose a folder with music', 0, by+18, 16, col('#fff'), width=W, center=True, shadow=col('#000', .8)); return
        sn.append_linear_gradient(rect(0, by-13, W, 26), pt(0, 0), pt(W, 0), stops((0, col('#2f78f0', .97)), (.45, col('#1d55bd', .90)), (1, col('#122c5c', .72))))
        for yy in (by-13, by+11.8): sn.append_color(col('#7db0ff', .95), rect(0, yy, W, 1.2))
        s.hits.append((a.sel, (0, by-13, W, 26)))
        for i in range(max(0, math.floor(s.view)-4), min(len(items), math.ceil(s.view)+6)):                       # entries sit along the rim
            ang = START + STEP*(i-s.view)
            if not -40 < ang < 68: continue
            r = math.radians(ang); y = cy + ry*math.sin(r); near = max(0, 1-abs(i-s.view)); x = max(6, cx-rx*math.cos(r)+10) + near*18; it = items[i]; al = min(1, (68-ang)/14); end = W-8
            if y < top-8: continue
            if near < .5 and abs(y-cy) < lab+7: end = cx-lr*math.sqrt(max(0, 1-(max(0, abs(y-cy)-7)/lab)**2))-6                             # not across the label
            if end-x < 40: continue
            here = p.item is not None and (it.path == p.item.path or it.dir and it.path in p.item.path.parents); c = col('#ffd54a' if here else '#ffffff', al)
            (folder if it.dir else note)(sn, x, y-6.5, 12, c); s.text(sn, it.title, x+18, y, 14.5, c, width=end-x-18, shadow=col('#000', .6*al))
            if near < .5: s.hits.append((i, (x-6, y-12, end-x+6, 24)))

    def draw_title(s, sn, W, h):                                                                                # running title, white like on the upper screen
        p = s.app.player; sn.append_color(col('#fff'), rect(0, 0, W, h)); sn.append_color(col('#000', .25), rect(0, h-.6, W, .6))
        if p.message: s.text(sn, p.message, 8, h/2, 12.5, col('#b3261e'), width=W-16); return
        l = s.pango(''.join(x+'    *    ' for x in (p.item.title, p.item.artist, p.item.album) if x), 12.5); tw, th = (v/Pango.SCALE for v in l.get_size()); x = -(s.marq % tw); n = max(1, math.ceil(W/tw)+1); sn.push_clip(rect(0, 0, W, h))
        def draw(q):
            for i in range(n): q.save(); q.translate(pt(i*tw, (h-th)/2)); q.append_layout(l, col('#222')); q.restore()
        sn.save(); sn.translate(pt(x, 0)); s.cached(sn, 'title', (s.rev, W), draw); sn.restore(); sn.pop()

    def draw_panel(s, sn, W, H, panel, f, t):
        a = s.app; p = a.player; items = a.items; y0 = H-panel; ink = col('#5b5550'); grey = col('#4a4440')
        sn.append_linear_gradient(rect(0, y0, W, panel), pt(0, y0), pt(0, H), stops((0, col('#4c8df6')), (.06, col('#2a70ea')), (1, col('#2464d6')))); sn.append_color(col('#12397f'), rect(0, y0, W, .8))
        tw = 96; x, y, w = 10, y0+8, W-20-tw; s.bar = (x+6, w-12)
        sn.push_rounded_clip(rrect(x, y, w, 12, 6)); sn.append_color(col('#f3eee8'), rect(x, y, w, 12)); sn.pop()
        sn.push_rounded_clip(rrect(x+3, y+3, w-6, 6, 3)); sn.append_color(col('#3a3733'), rect(x, y, w, 12)); sn.append_color(col('#5ea0ff'), rect(x, y, 6+(w-12)*f if p.item else 0, 12)); sn.pop()
        if p.item:
            kx = x+6+(w-12)*f; g = rrect(kx-4, y-2.5, 8, 17, 3); sn.append_outset_shadow(g, col('#000', .4), 0, .8, 0, 1.2); sn.push_rounded_clip(g); sn.append_linear_gradient(rect(kx-4, y-3, 8, 18), pt(0, y-3), pt(0, y+15), stops((0, col('#fff')), (1, col('#c9c2bb')))); sn.pop()
            sn.append_color(col('#6b655f'), rect(kx-.7, y+2, 1.4, 8)); s.hits.append(('seek', (x-4, y-6, w+8, 24)))
        s.text(sn, t, W-tw-6, y+6, 11, col('#fff'), width=tw, center=True)
        sw = 84; bw = min(170, W-2*sw-32); bx = (W-bw)/2; y1 = y0+28; lx = max(8, bx-sw-8); rx = W-lx-sw; sm = (bw-60)/2; none = not p.item
        e = s.button(sn, 'choose', lx, y1, sw, 24); s.text(sn, 'Folders…', lx, y1+12+e, 13, grey, width=sw, center=True)
        e = s.button(sn, 'back', lx, y1+29, sw, 24, dark=True, off=not a.path); s.text(sn, 'Back', lx, y1+41+e, 13, col('#fff'), width=sw, center=True)
        if not a.path: s.veil(sn, lx, y1+29, sw, 24)
        for n, X, d in (('prev', bx, -1), ('next', bx+sm+60, 1)):
            e = s.button(sn, n, X, y1, sm, 53, off=none); cx, cy = X+sm/2, y1+26.5+e; sn.append_color(ink, rect(cx+d*7.5-1.5, cy-9, 3, 18)); poly(sn, ink, (cx-d*7, cy-9), (cx+d*5, cy), (cx-d*7, cy+9))
            if none: s.veil(sn, X, y1, sm, 53)
        e = s.button(sn, 'toggle', bx+sm+2, y1, 56, 53, off=none and not items); cx, cy = bx+sm+30, y1+26.5+e
        if p.playing:
            for d in (-9, 3): sn.append_color(ink, rect(cx+d, cy-11, 6, 22))
        else: poly(sn, ink, (cx-8, cy-12), (cx+12, cy), (cx-8, cy+12))
        if none and not items: s.veil(sn, bx+sm+2, y1, 56, 53)
        e = s.button(sn, 'loop', rx, y1, sw, 24); s.draw_loop(sn, p.mode, rx+sw/2, y1+12+e, ink)
        e = s.button(sn, 'open', rx, y1+29, sw, 24, off=not items); s.text(sn, 'Play' if items and not items[a.sel].dir else 'Open', rx, y1+41+e, 13, grey, width=sw, center=True)
        if not items: s.veil(sn, rx, y1+29, sw, 24)

    def draw_loop(s, sn, m, x, y, c):
        def arrow(x0, x1): sn.append_color(c, rect(x0, y-1, x1-x0-4, 2)); poly(sn, c, (x1-6, y-4.5), (x1, y), (x1-6, y+4.5))
        if m == 'shuffle': arrow(x-26, x-9); s.text(sn, '?', x-1, y, 13, c, center=True, bold=True); arrow(x+6, x+23); return
        (note if m == 'one' else folder)(sn, x-25, y-6.5, 13, c)
        if m == 'off': arrow(x-7, x+17); sn.append_color(c, rect(x+18, y-6, 2.5, 12)); return
        sn.append_border(rrect(x-6, y-5, 29, 10, 5), [2]*4, [c]*4); sn.append_color(col('#f1ede8'), rect(x+3, y-6, 9, 4)); poly(sn, c, (x+4, y-8), (x+11, y-4), (x+4, y))


# ---------------------------------------------------------------- media keys and the player widget of the desktop
def props(t): return ''.join(f'<property name="{n}" type="{y}" access="read"/>' for n, y in (x.split(':') for x in t.split()))
XML = f"""<node><interface name="org.mpris.MediaPlayer2"><method name="Raise"/><method name="Quit"/>{props('CanQuit:b CanRaise:b HasTrackList:b Identity:s DesktopEntry:s SupportedUriSchemes:as SupportedMimeTypes:as')}</interface>
<interface name="org.mpris.MediaPlayer2.Player"><method name="Next"/><method name="Previous"/><method name="Pause"/><method name="PlayPause"/><method name="Stop"/><method name="Play"/><method name="Seek"><arg type="x" direction="in"/></method>
<method name="SetPosition"><arg type="o" direction="in"/><arg type="x" direction="in"/></method><signal name="Seeked"><arg type="x"/></signal>
{props('PlaybackStatus:s Metadata:a{sv} Position:x Rate:d MinimumRate:d MaximumRate:d Volume:d CanGoNext:b CanGoPrevious:b CanPlay:b CanPause:b CanSeek:b CanControl:b')}</interface></node>"""
class Mpris:
    PATH, IFACE = '/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player'
    def __init__(s, app):
        s.app = app; s.bus = None; s.seen = None; s.serial = 0; s.last = None
        Gio.bus_own_name(Gio.BusType.SESSION, 'org.mpris.MediaPlayer2.sound3ds', Gio.BusNameOwnerFlags.NONE, s.ready, None, None)
    def ready(s, bus, name):
        s.bus = bus
        for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces: bus.register_object(s.PATH, i, s.call, lambda c, a, b, d, n: s.get(n), None)
    def get(s, n):
        p = s.app.player; i = p.item; V = GLib.Variant
        if n == 'Metadata':
            if i is not s.last: s.last = i; s.serial += 1
            return V('a{sv}', {'mpris:trackid': V('o', f'/io/github/lunoriy/Sound3DS/{s.serial}'), 'mpris:length': V('x', int(p.duration()*1e6)), 'xesam:title': V('s', i.title), 'xesam:artist': V('as', [i.artist]), 'xesam:album': V('s', i.album)} if i else {})
        if n == 'Position': return V('x', int(p.position()*1e6) if i else 0)
        if n == 'PlaybackStatus': return V('s', 'Playing' if p.playing else 'Paused' if i else 'Stopped')
        if n in ('Rate', 'MinimumRate', 'MaximumRate', 'Volume'): return V('d', 1.0)
        if n in ('SupportedUriSchemes', 'SupportedMimeTypes'): return V('as', [])
        if n in ('Identity', 'DesktopEntry'): return V('s', '3DS Sound' if n == 'Identity' else ID)
        return V('b', n in ('CanQuit', 'CanRaise', 'CanControl') or n != 'HasTrackList' and i is not None)
    def call(s, bus, snd, path, iface, m, args, inv):
        a = s.app; p = a.player; inv.return_value(None)
        if m == 'Raise': a.win.present()
        elif m == 'Quit': a.quit()
        elif m == 'Next': p.step(1)
        elif m == 'Previous': p.step(-1)
        elif m == 'PlayPause' or m == 'Play' and not p.playing or m in ('Pause', 'Stop') and p.playing: p.toggle()
        elif m in ('Seek', 'SetPosition'): p.seek(p.position()+args.unpack()[0]/1e6 if m == 'Seek' else args.unpack()[1]/1e6); GLib.timeout_add(100, s.seeked)
    def seeked(s): s.bus.emit_signal(None, s.PATH, s.IFACE, 'Seeked', GLib.Variant('(x)', (int(s.app.player.position()*1e6),)))
    def changed(s):
        if not s.bus: return
        d = {n: s.get(n) for n in ('PlaybackStatus', 'Metadata', 'CanGoNext', 'CanGoPrevious', 'CanPlay', 'CanPause', 'CanSeek')}; k = str(d)
        if k != s.seen: s.seen = k; s.bus.emit_signal(None, s.PATH, 'org.freedesktop.DBus.Properties', 'PropertiesChanged', GLib.Variant('(sa{sv}as)', (s.IFACE, d, [])))


# ---------------------------------------------------------------- the app
CSS = """window.sound headerbar{background:linear-gradient(#4c8df6,#2a70ea 12%,#2464d6);color:#fff;box-shadow:none;border-bottom:1px solid #12397f;min-height:38px;}
window.sound headerbar .title{font-weight:700;} window.sound headerbar button{color:#fff;} window.sound headerbar:backdrop{filter:none;} window.sound headerbar:backdrop>*{opacity:.9;}"""
class App(Gtk.Application):
    def __init__(s): super().__init__(application_id=ID, flags=Gio.ApplicationFlags.HANDLES_OPEN); s.win = None
    def do_startup(s):
        Gtk.Application.do_startup(s); Gst.init(None); s.path = None; s.items = []; s.sel = 0; s.spot = {}; s.shown = None
        try: c = json.loads(CONF.read_text())
        except (OSError, ValueError): c = {}
        s.folders = [Path(p) for p in c.get('folders', [])]
        if 'folders' not in c:
            m = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC)
            if m and Path(m) != Path.home() and has_music(m): s.folders = [Path(m)]
        s.player = Player(s.refresh); s.player.mode = c.get('loop') if c.get('loop') in LOOPS else 'folder'; s.tags = Tags(s.tagged); s.mpris = Mpris(s)
    def do_activate(s):
        if s.win: s.win.present(); return
        css = Gtk.CssProvider(); css.load_from_string(CSS); Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        s.win = Gtk.ApplicationWindow(application=s, title='3DS Sound', default_width=720, default_height=640); s.win.add_css_class('sound'); s.win.set_titlebar(Gtk.HeaderBar()); s.plate = Plate(s); s.win.set_child(s.plate)
        k = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE); k.connect('key-pressed', s.key); s.win.add_controller(k)
        d = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY); d.connect('drop', lambda t, v, x, y: s.add([f.get_path() for f in v.get_files()])); s.win.add_controller(d)
        s.go(s.folders[0] if len(s.folders) == 1 else None); s.win.present(); s.plate.grab_focus()
    def do_open(s, files, n, hint): s.do_activate(); s.add([f.get_path() for f in files])
    def do_shutdown(s): s.player.stop(); Gtk.Application.do_shutdown(s)
    def save(s):
        CONF.parent.mkdir(parents=True, exist_ok=True); t = CONF.with_suffix('.tmp'); t.write_text(json.dumps({'folders': [str(f) for f in s.folders], 'loop': s.player.mode}, indent=1)); t.rename(CONF)
    def refresh(s):
        i = s.player.item
        if i is not s.shown:
            s.shown = i; s.plate.cover = None; s.plate.marq = 0
            if i:
                s.tags.first(i)
                if s.path == i.path.parent: s.select(next((n for n, x in enumerate(s.items) if x.path == i.path), s.sel))
        s.plate.wake(); s.mpris.changed()
    def tagged(s, i, img):
        if i is s.player.item:
            try: s.plate.cover = Gdk.Texture.new_from_bytes(GLib.Bytes.new(img)) if img else None
            except GLib.Error: s.plate.cover = None
            s.mpris.changed()
        s.plate.rev += 1; s.plate.queue_draw()

    # browsing
    def go(s, path, focus=None):
        s.spot[s.path] = s.sel; s.path = path; s.items = [Item(f, True) for f in s.folders] if path is None else listing(path)
        cur = s.player.item
        if cur and path == cur.path.parent: known = {i.path: i for i in s.player.queue}; s.items = [known.get(i.path, i) for i in s.items]
        s.sel = next((n for n, i in enumerate(s.items) if i.path == focus), min(s.spot.get(path, 0), max(0, len(s.items)-1))); s.tags.want([i for i in s.items if not i.dir])
        s.win.set_title(nfc(path.name or str(path)) if path else '3DS Sound'); s.plate.view = s.sel-3.; s.plate.wake()            # a new list turns in with the record
    def select(s, n):
        n = max(0, min(len(s.items)-1, n))
        if n != s.sel: s.sel = n; s.plate.wake()
    def enter(s):
        if not s.items: return s.choose()
        i = s.items[s.sel]
        if i.dir: s.go(i.path)
        elif s.player.item is i: s.player.toggle()
        else: q = [x for x in s.items if not x.dir]; s.player.play(q, q.index(i))
    def back(s):
        if s.path: s.go(None if s.path in s.folders else s.path.parent, s.path)
    def do(s, n):
        p = s.player
        if n == 'choose': s.choose()
        elif n == 'back': s.back()
        elif n == 'open': s.enter()
        elif n == 'prev': p.step(-1)
        elif n == 'next': p.step(1)
        elif n == 'toggle': p.toggle() if p.item else s.enter()
        elif n == 'loop': p.mode = LOOPS[(LOOPS.index(p.mode)+1) % 4]; p.past = []; s.save(); s.plate.queue_draw()
    def add(s, paths):
        new = [Path(p) for p in paths if p and os.path.isdir(p)]
        for p in new:
            if p not in s.folders: s.folders.append(p)
        if new: s.save(); s.go(new[0] if len(new) == 1 else None)
        return bool(new)
    def choose(s):
        def done(d, r):
            try: l = d.select_multiple_folders_finish(r)
            except GLib.Error: return
            s.add([l.get_item(i).get_path() for i in range(l.get_n_items())])
        d = Gtk.FileDialog(title='Choose folders with music')
        if s.folders and s.folders[-1].is_dir(): d.set_initial_folder(Gio.File.new_for_path(str(s.folders[-1])))
        d.select_multiple_folders(s.win, None, done)
    def key(s, c, v, code, mod):
        K = Gdk
        if mod & Gdk.ModifierType.CONTROL_MASK:
            if v in (K.KEY_q, K.KEY_w): s.win.close(); return True
            if v == K.KEY_o: s.choose(); return True
            return False
        if v in (K.KEY_Up, K.KEY_Down): s.select(s.sel + (1 if v == K.KEY_Down else -1))
        elif v in (K.KEY_Page_Up, K.KEY_Page_Down): s.select(s.sel + (5 if v == K.KEY_Page_Down else -5))
        elif v in (K.KEY_Home, K.KEY_End): s.select(0 if v == K.KEY_Home else len(s.items))
        elif v in (K.KEY_Return, K.KEY_KP_Enter): s.enter()
        elif v in (K.KEY_Escape, K.KEY_BackSpace): s.back()
        elif v == K.KEY_space: s.do('toggle')
        elif v in (K.KEY_Left, K.KEY_Right): s.player.step(1 if v == K.KEY_Right else -1)
        elif v == K.KEY_l: s.do('loop')
        elif v == K.KEY_Delete and s.path is None and s.items: s.folders.pop(s.sel); s.save(); s.go(None)                    # only leaves the list, nothing on the disk changes
        elif v == K.KEY_F11: s.win.unfullscreen() if s.win.is_fullscreen() else s.win.fullscreen()
        else: return False
        return True


if __name__ == '__main__': GLib.set_prgname(ID); GLib.set_application_name('3DS Sound'); sys.exit(App().run(sys.argv))
