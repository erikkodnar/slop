#!/usr/bin/env python3
"""Turn a long xkcd comic into a GNOME wallpaper that pages through it.

The comic is cut into horizontal bands (rows of panels), and each monitor gets
a page of consecutive bands laid out in newspaper columns. Monitors are read
left to right: the rightmost shows the current page and each monitor to its
left shows the page just before. Every few minutes the pages advance.

    xkcd_wallpaper.py run        # daemon: advance every --interval, follow monitor changes
    xkcd_wallpaper.py next|prev  # step one page and redraw
    xkcd_wallpaper.py show       # redraw the current page
    xkcd_wallpaper.py restore    # put the wallpaper you had before back
    xkcd_wallpaper.py preview out.png --monitors 1920x1080+0+205,2560x1440+1920+0
"""

import argparse
import json
import os
import signal
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

APP = "xkcd-wallpaper"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / APP
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / APP
STATE_FILE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / APP / "state.json"
BG_SCHEMA = "org.gnome.desktop.background"
EXTENSION_UUID = "xkcd-wallpaper@slop.local"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

NATIVE_WIDTH = 740      # the comic's width on xkcd.com, in CSS px
MAX_BAND = 1200         # bands taller than this (in 2x comic px) are split
MIN_BAND = 600          # ...into pieces no shorter than this


# ---------------------------------------------------------------- comic

def fetch_comic(num):
    """Download (once) the comic's metadata and its highest-res image."""
    CACHE.mkdir(parents=True, exist_ok=True)
    meta_path = CACHE / f"{num}.json"
    if not meta_path.exists():
        with urllib.request.urlopen(f"https://xkcd.com/{num}/info.0.json", timeout=30) as r:
            meta_path.write_bytes(r.read())
    meta = json.loads(meta_path.read_text())
    img_path = CACHE / f"{num}.png"
    if not img_path.exists():
        url = meta["img"]
        for candidate in (url.replace(".png", "_2x.png"), url):
            try:
                with urllib.request.urlopen(candidate, timeout=60) as r:
                    img_path.write_bytes(r.read())
                break
            except OSError:
                continue
        else:
            raise SystemExit(f"could not download {url}")
    return meta, Image.open(img_path).convert("L")


def find_bands(img):
    """Split the comic into rows of panels: (top, bottom) pixel ranges."""
    a = np.asarray(img)
    ink = (a < 200).sum(axis=1)
    scale = img.width / NATIVE_WIDTH / 2      # 1.0 for the 2x image
    max_band, min_band = MAX_BAND * scale, MIN_BAND * scale
    edges = np.flatnonzero(np.diff(np.r_[0, (ink > 0).astype(np.int8), 0]))
    raw = list(zip(edges[0::2], edges[1::2]))

    # Rows separated by only a sliver of white belong together.
    bands = []
    for top, bot in raw:
        if bands and top - bands[-1][1] < 6 * scale:
            bands[-1] = (bands[-1][0], bot)
        else:
            bands.append((top, bot))

    # Cut very tall stretches (art with no gutter) at their emptiest lines.
    out = []
    for top, bot in bands:
        while bot - top > max_band:
            lo, hi = int(top + min_band), int(min(top + max_band, bot - min_band))
            if hi <= lo:
                break
            window = ink[lo:hi]
            cut = lo + int(np.argmin(window + np.abs(np.arange(hi - lo) - (hi - lo) / 2) * 1e-3))
            out.append((top, cut))
            top = cut
        out.append((top, bot))
    return [(int(t), int(b)) for t, b in out]


# ---------------------------------------------------------------- layout

def layout(bands, sizes, start, w, h, zoom, backward=False):
    """Fill a w x h screen with consecutive bands in columns.

    Forward: starts at band `start`. Backward: ends just before band `start`
    (wrapping to the comic's end from 0). Returns (first, last_exclusive, placements)
    where placements are (band index, x, y, scale).
    """
    n = len(bands)
    comic_w = sizes[0]
    margin = round(0.035 * h)
    gap = round(0.03 * h)
    target = NATIVE_WIDTH * zoom
    cols = max(1, round((w - 2 * margin + gap) / (target + gap)))
    col_w = (w - 2 * margin - gap * (cols - 1)) / cols
    s = col_w / comic_w
    avail = h - 2 * margin
    row_gap = round(gap * 0.6)

    def height(i):
        return (bands[i][1] - bands[i][0]) * s

    # Choose which bands fit, greedily filling columns in reading order.
    if backward:
        end = start if start > 0 else n
        first, i = end, end - 1
        for _ in range(cols):
            used = 0
            while i >= 0 and (used == 0 or used + row_gap + height(i) <= avail):
                used += (row_gap if used else 0) + min(height(i), avail)
                first = i
                i -= 1
        chosen = list(range(first, end))
    else:
        i = start
        chosen = []
        for _ in range(cols):
            used = 0
            while i < n and (used == 0 or used + row_gap + height(i) <= avail):
                used += (row_gap if used else 0) + min(height(i), avail)
                chosen.append(i)
                i += 1

    # Place them forward (greedy forward never needs more columns than backward).
    columns, col, used = [], [], 0
    for b in chosen:
        bh = min(height(b), avail)
        if col and used + row_gap + bh > avail:
            columns.append((col, used))
            col, used = [], 0
        used += (row_gap if col else 0) + bh
        col.append(b)
    if col:
        columns.append((col, used))

    block_w = len(columns) * col_w + (len(columns) - 1) * gap
    x0 = (w - block_w) / 2
    top = (h - max(u for _, u in columns)) / 2
    placements = []
    for c, (col, _) in enumerate(columns):
        x, y = x0 + c * (col_w + gap), top
        for b in col:
            bs = min(s, avail / (bands[b][1] - bands[b][0]))
            bw = comic_w * bs
            placements.append((b, round(x + (col_w - bw) / 2), round(y), bs))
            y += (bands[b][1] - bands[b][0]) * bs + row_gap
    return chosen[0], chosen[-1] + 1, placements


def page_starts(bands, size, monitors, zoom):
    """First band of every page on the current (rightmost) monitor, from the top."""
    k = max(m["scale"] for m in monitors)
    m = max(monitors, key=lambda m: (m["x"], m["y"]))
    starts = [0]
    while True:
        _, end, _ = layout(bands, size, starts[-1], round(m["w"] * k), round(m["h"] * k), zoom * k)
        if end >= len(bands):
            return starts
        starts.append(end)


def render(comic, meta, bands, monitors, start, zoom):
    """Compose one image covering all monitors. Returns (image, next start)."""
    k = max(m["scale"] for m in monitors)
    min_x = min(m["x"] for m in monitors)
    min_y = min(m["y"] for m in monitors)
    W = round((max(m["x"] + m["w"] for m in monitors) - min_x) * k)
    H = round((max(m["y"] + m["h"] for m in monitors) - min_y) * k)
    canvas = Image.new("L", (W, H), 255)
    draw = ImageDraw.Draw(canvas)
    n = len(bands)

    order = sorted(monitors, key=lambda m: (m["x"], m["y"]))
    pages = {}
    pos = start
    for idx in range(len(order) - 1, -1, -1):
        m = order[idx]
        w, h = round(m["w"] * k), round(m["h"] * k)
        if idx == len(order) - 1:
            first, end, placed = layout(bands, comic.size, pos, w, h, zoom * k)
            next_start = end % n
        else:
            first, end, placed = layout(bands, comic.size, pos, w, h, zoom * k, backward=True)
        pages[idx] = (first, end, placed)
        pos = first

    for idx, m in enumerate(order):
        first, end, placed = pages[idx]
        ox, oy = round((m["x"] - min_x) * k), round((m["y"] - min_y) * k)
        for b, x, y, bs in placed:
            top, bot = bands[b]
            piece = comic.crop((0, top, comic.width, bot))
            piece = piece.resize((round(comic.width * bs), round((bot - top) * bs)), Image.LANCZOS)
            canvas.paste(piece, (ox + x, oy + y))
        h = round(m["h"] * k)
        size = max(11, round(h * 0.011))
        try:
            font = ImageFont.truetype(FONT, size)
        except OSError:
            font = ImageFont.load_default(size)
        label = f"xkcd.com/{meta['num']}  ·  {meta['title']}  ·  rows {first + 1}–{end} of {n}"
        tw = draw.textlength(label, font=font)
        draw.text((ox + round(m["w"] * k) - tw - size * 1.5, oy + h - size * 2.2), label, fill=170, font=font)
    return canvas, next_start


# ---------------------------------------------------------------- GNOME

def gnome_monitors():
    """Active logical monitors from Mutter: x, y, w, h (logical px) and scale."""
    from gi.repository import Gio
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    _, phys, logical, _ = bus.call_sync(
        "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
        "org.gnome.Mutter.DisplayConfig", "GetCurrentState", None, None, 0, -1, None).unpack()
    modes = {}
    for (connector, *_), mode_list, _ in phys:
        for mode in mode_list:
            if mode[6].get("is-current"):
                modes[connector] = (mode[1], mode[2])
    out = []
    for x, y, scale, transform, _primary, mons, _ in logical:
        pw, ph = modes.get(mons[0][0], (0, 0))
        if transform % 2:
            pw, ph = ph, pw
        out.append({"x": x, "y": y, "w": round(pw / scale), "h": round(ph / scale), "scale": scale})
    return [m for m in out if m["w"] and m["h"]]


def parse_monitors(spec):
    out = []
    for part in spec.split(","):
        size, x, y = part.split("+")
        w, h = size.split("x")
        out.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h), "scale": 1.0})
    return out


def set_wallpaper(path, state):
    from gi.repository import Gio
    settings = Gio.Settings.new(BG_SCHEMA)
    if "previous" not in state:
        state["previous"] = {key: settings.get_string(key)
                             for key in ("picture-uri", "picture-uri-dark", "picture-options")}
    uri = path.as_uri()
    settings.set_string("picture-options", "spanned")
    settings.set_string("picture-uri", uri)
    settings.set_string("picture-uri-dark", uri)
    Gio.Settings.sync()


# ---------------------------------------------------------------- state and commands

def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE_FILE)


def draw_page(args, step=0):
    """Advance `step` pages (forward or back) and set the wallpaper."""
    meta, comic = fetch_comic(args.comic)
    bands = find_bands(comic)
    state = load_state()
    if state.get("comic") != args.comic:
        state.update(comic=args.comic, start=0, history=[])
    start = state.get("start", 0) % len(bands)
    history = state.setdefault("history", [])
    monitors = gnome_monitors()

    if step > 0:
        _, start = render(comic, meta, bands, monitors, start, args.zoom)
        history.append(state.get("start", 0))
        del history[:-200]
    elif step < 0:
        start = history.pop() if history else 0
    image, _ = render(comic, meta, bands, monitors, start, args.zoom)

    DATA.mkdir(parents=True, exist_ok=True)
    serial = state.get("serial", 0) + 1     # a new filename makes GNOME reload it
    path = DATA / f"page-{serial}.png"
    image.save(path, optimize=False)
    starts = page_starts(bands, comic.size, monitors, args.zoom)
    page = max(i for i, b in enumerate(starts) if b <= start) + 1
    state.update(start=start, serial=serial, page=page, pages=len(starts))
    set_wallpaper(path, state)
    save_state(state)
    for old in DATA.glob("page-*.png"):
        if old != path:
            old.unlink(missing_ok=True)


def run(args):
    from gi.repository import Gio, GLib
    draw_page(args)
    pending = {"id": 0}
    timer = {"id": 0, "serial": load_state().get("serial")}
    period = max(10, int(args.interval * 60))

    def advance():
        draw_page(args, step=1)
        timer["serial"] = load_state().get("serial")
        return True

    def restart_timer():
        if timer["id"]:
            GLib.source_remove(timer["id"])
        timer["id"] = GLib.timeout_add_seconds(period, advance)

    def on_state_changed(*_):
        # A manual step (`next`, `prev`, the top bar stepper) gets a full period on screen.
        serial = load_state().get("serial")
        if serial != timer["serial"]:
            timer["serial"] = serial
            restart_timer()

    def redraw():
        pending["id"] = 0
        draw_page(args)
        timer["serial"] = load_state().get("serial")
        return False

    def on_monitors_changed(*_):
        if pending["id"]:
            GLib.source_remove(pending["id"])
        pending["id"] = GLib.timeout_add_seconds(2, redraw)   # wait for the layout to settle

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    bus.signal_subscribe("org.gnome.Mutter.DisplayConfig", "org.gnome.Mutter.DisplayConfig",
                         "MonitorsChanged", "/org/gnome/Mutter/DisplayConfig", None,
                         Gio.DBusSignalFlags.NONE, on_monitors_changed)
    restart_timer()
    monitor = Gio.File.new_for_path(str(STATE_FILE)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    monitor.connect("changed", on_state_changed)
    loop = GLib.MainLoop()
    try:
        from gi.repository import GLibUnix
        signal_add = GLibUnix.signal_add
    except ImportError:
        signal_add = GLib.unix_signal_add
    signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, loop.quit)
    signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, loop.quit)
    loop.run()


def restore(_args):
    from gi.repository import Gio
    state = load_state()
    prev = state.pop("previous", None)
    if not prev:
        print("nothing to restore")
        return
    settings = Gio.Settings.new(BG_SCHEMA)
    for key, value in prev.items():
        settings.set_string(key, value)
    Gio.Settings.sync()
    save_state(state)


def enable_extension(_args):
    """Add the top bar stepper to GNOME's enabled extensions (loads at next login)."""
    from gi.repository import Gio
    settings = Gio.Settings.new("org.gnome.shell")
    enabled = settings.get_strv("enabled-extensions")
    if EXTENSION_UUID not in enabled:
        settings.set_strv("enabled-extensions", enabled + [EXTENSION_UUID])
        Gio.Settings.sync()


def preview(args):
    meta, comic = fetch_comic(args.comic)
    bands = find_bands(comic)
    monitors = parse_monitors(args.monitors) if args.monitors else gnome_monitors()
    image, nxt = render(comic, meta, bands, monitors, args.start, args.zoom)
    image.save(args.out)
    print(f"{len(bands)} bands; wrote {args.out}; next page starts at band {nxt}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["run", "next", "prev", "show", "restore", "preview", "enable-extension"])
    p.add_argument("out", nargs="?", default="preview.png", help="preview: output file")
    p.add_argument("--comic", type=int, default=3338, help="xkcd number (default 3338)")
    p.add_argument("--interval", type=float, default=3, help="run: minutes per page (default 3)")
    p.add_argument("--zoom", type=float, default=1.2,
                   help="panel size relative to xkcd.com (default 1.2; bigger = fewer panels)")
    p.add_argument("--monitors", help="preview: WxH+X+Y,... instead of the real layout")
    p.add_argument("--start", type=int, default=0, help="preview: first band of the current page")
    args = p.parse_args()
    {"run": run, "next": lambda a: draw_page(a, 1), "prev": lambda a: draw_page(a, -1),
     "show": draw_page, "restore": restore, "preview": preview, "enable-extension": enable_extension}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
