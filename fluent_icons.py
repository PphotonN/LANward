"""Antialiased line icons in the Fluent style, drawn in code at the real pixel size.

Every icon is described on a 24x24 grid by a few primitives (rounded rectangles,
circles, strokes). They are rasterised with supersampling for any size, so they
stay crisp at 100%, 150% or 200% display scaling. Original drawings; no brand assets."""
import math, tkinter as tk

STROKE = 1.6  # line width on the 24-unit grid

def _seg(x0, y0, x1, y1, w):
    dx, dy = x1 - x0, y1 - y0; ll = dx * dx + dy * dy or 1e-9; r2 = (w / 2) ** 2
    def inside(x, y):
        t = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / ll)); px, py = x0 + t * dx - x, y0 + t * dy - y
        return px * px + py * py <= r2
    return inside

def _rr(x0, y0, x1, y1, r):
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    def inside(x, y):
        if x < x0 or x > x1 or y < y0 or y > y1: return False
        cx = min(max(x, x0 + r), x1 - r); cy = min(max(y, y0 + r), y1 - r)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    return inside

def _circle(cx, cy, r): return lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r

# primitives -------------------------------------------------------------------------------------
def box(x0, y0, x1, y1, r=2, w=STROKE):
    """Outlined rounded rectangle (the stroke is centred on the edge)."""
    outer = _rr(x0 - w / 2, y0 - w / 2, x1 + w / 2, y1 + w / 2, r + w / 2); inner = _rr(x0 + w / 2, y0 + w / 2, x1 - w / 2, y1 - w / 2, max(0, r - w / 2))
    return ('+', lambda x, y: outer(x, y) and not inner(x, y))
def fill(x0, y0, x1, y1, r=1): return ('+', _rr(x0, y0, x1, y1, r))
def ring(cx, cy, r, w=STROKE):
    a, b = _circle(cx, cy, r + w / 2), _circle(cx, cy, r - w / 2); return ('+', lambda x, y: a(x, y) and not b(x, y))
def dot(cx, cy, r): return ('+', _circle(cx, cy, r))
def line(*pts, w=STROKE):
    segs = [_seg(*pts[i], *pts[i + 1], w) for i in range(len(pts) - 1)]
    return ('+', lambda x, y: any(s(x, y) for s in segs))
def cut(shape): return ('-', shape[1])

# drawings ---------------------------------------------------------------------------------------
DEVICES = {
    'Computer': [box(3, 4.5, 21, 15.5, 2), line((12, 15.5), (12, 19.5)), line((8, 19.8), (16, 19.8))],
    'PS1': [box(3.5, 6, 20.5, 18, 2), ring(10, 12, 3), line((15.5, 9.5), (17.5, 9.5)), line((15.5, 14.5), (17.5, 14.5))],
    'PS2': [box(7.5, 3, 16.5, 21, 1.5), line((10, 7), (14, 7)), line((10, 10), (14, 10)), dot(12, 17.5, 1)],
    'PS3': [box(3, 7.5, 21, 16.5, 4.5), line((6.5, 12), (17.5, 12)), dot(17.5, 14.4, .8)],
    'PS4': [box(3, 7, 21, 16, 1.2), line((3.5, 11.5), (20.5, 11.5)), line((16, 13.8), (18.5, 13.8))],
    'PS5': [box(9, 3, 15, 21, 2), line((6, 4.5), (8, 6), (8, 18), (6, 19.5)), line((18, 4.5), (16, 6), (16, 18), (18, 19.5))],
    'PS Vita': [box(2, 7, 22, 17, 5), fill(7.5, 9.3, 16.5, 14.7, 1), dot(4.6, 11.2, 1), dot(19.4, 12.8, 1)],
    'PSP': [box(2, 8, 22, 16, 4), fill(7, 9.8, 17, 14.2, .8), dot(4.5, 12, .9), dot(19.5, 12, .9)],
    'Xbox': [ring(12, 12, 8.5), line((8, 8), (16, 16)), line((16, 8), (8, 16))],
    'Xbox 360': [box(5, 3.5, 19, 20.5, 3), ring(12, 9, 2.3), line((8.5, 16), (15.5, 16))],
    'Switch': [fill(2, 6, 6.6, 18, 2.4), fill(17.4, 6, 22, 18, 2.4), box(8, 6, 16, 18, 1), cut(dot(4.3, 9.3, .9)), cut(dot(19.7, 14.7, .9))],
    'Wii': [box(9, 2.5, 15, 21.5, 2), line((12, 6), (12, 13)), dot(12, 18, .9)],
    'Wii U': [box(1.8, 7, 22.2, 17.5, 4), box(7, 8.7, 17, 15.8, 1), dot(4.5, 10.5, .9), dot(19.5, 10.5, .9)],
    '3DS': [box(5, 2.5, 19, 10.5, 1.5), box(5, 13, 19, 21.5, 1.5), fill(8, 14.8, 16, 19.5, .6), line((7, 11.75), (17, 11.75), w=1.2)],
    'DS': [box(5, 2.5, 19, 10.5, 1.5), box(5, 13, 19, 21.5, 1.5), fill(8.5, 4.5, 15.5, 8.6, .6), line((7, 11.75), (17, 11.75), w=1.2)],
    'NAS': [box(5, 3, 19, 21, 2), line((8, 8), (16, 8)), line((8, 12), (16, 12)), line((8, 16), (13, 16)), dot(15.5, 16, .9)],
    'Steam Deck': [box(1, 7, 23, 17, 4), box(7, 8.5, 17, 15.5, 1), ring(4.2, 10.3, 1.3, 1.1), ring(19.8, 10.3, 1.3, 1.1), dot(4.2, 14.4, .8), dot(19.8, 14.4, .8)],
    'Linux': [box(3, 4.5, 21, 19.5, 2), line((7, 9.5), (10, 12), (7, 14.5)), line((12, 14.8), (17, 14.8))],
    'Other': [box(4.5, 3.5, 19.5, 20.5, 2.5), ring(12, 10.5, 2.6), line((9, 16.5), (15, 16.5))],
}
COLORS = {'Xbox': '#7fd8a8', 'Xbox 360': '#7fd8a8', 'Switch': '#ff9aa2', 'Wii': '#d9d9d9', 'Wii U': '#8fd3ff', '3DS': '#ff9aa2', 'DS': '#d9d9d9',
          'NAS': '#f3c46b', 'Steam Deck': '#a9b8ff', 'Linux': '#f3c46b', 'Computer': '#8fd3ff', 'Other': '#c9c9c9'}
PS = '#9fb7ff'

def _hex(c): return '#%02x%02x%02x' % tuple(max(0, min(255, round(v))) for v in c)
def _rgb(c): c = c.lstrip('#'); return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))

def raster(root, parts, size, color, bg='#202020', ss=3, gap=0):
    """parts: list of ('+'|'-', inside(x, y)) on the 24 grid, or (op, inside, rgb) for a second colour.
    Tk 8.6 photos have no per-pixel alpha, so edges are blended with the surface colour bg."""
    k = 24 / size; base = _rgb(color); back = _rgb(bg or '#202020'); n = ss * ss; rows = []; empty = []
    def at(x, y):
        c = None
        for part in parts:
            if part[1](x, y): c = None if part[0] == '-' else (part[2] if len(part) > 2 else base)
        return c
    for py in range(size):
        row = []
        for px in range(size):
            x0, y0 = px * k, py * k; c = at(x0 + k * .5, y0 + k * .5)
            if all(at(x0 + k * fx, y0 + k * fy) == c for fx, fy in ((.02, .02), (.98, .02), (.02, .98), (.98, .98))):
                if c is None: empty.append((px, py))
                row.append(_hex(c if c is not None else back)); continue
            acc = [0., 0., 0.]
            for sy in range(ss):
                for sx in range(ss):
                    h = at(x0 + k * (sx + .5) / ss, y0 + k * (sy + .5) / ss) or back
                    acc[0] += h[0]; acc[1] += h[1]; acc[2] += h[2]
            row.append(_hex([v / n for v in acc]))
        rows.append('{' + ' '.join(row) + '}')
    img = tk.PhotoImage(master=root, width=size + gap, height=size); img.put(' '.join(rows), to=(0, 0))
    for x, y in empty: img.transparency_set(x, y, True)  # the surface shows through (hover, selection)
    return img

def cached(root, key, make):
    """Images belong to one Tk interpreter, so the cache lives on its root window."""
    top = root.winfo_toplevel() if hasattr(root, 'winfo_toplevel') else root
    while getattr(top, 'master', None) is not None: top = top.master
    store = top.__dict__.setdefault('_fluent_icon_cache', {})
    if key not in store: store[key] = make()
    return store[key]

def device_icon(root, name, size, bg):
    return cached(root, ('device', name, size, bg), lambda: _device_icon(root, name, size, bg))
def _device_icon(root, name, size, bg):
    parts = DEVICES.get(name, DEVICES['Other']); color = PS if name.startswith('PS') else COLORS.get(name, '#c9c9c9')
    return raster(root, parts, size, color, bg)

FOLDER = [fill(2.5, 4.5, 10.5, 9, 1.4), fill(2.5, 6.5, 21.5, 19.5, 1.8), ('+', _rr(2.5, 8.6, 21.5, 19.5, 1.8), (243, 200, 92))]
def folder_icon(root, size, bg, gap=0): return raster(root, FOLDER, size, '#e0a93a', bg, gap=gap)
def file_icon(root, size, bg, gap=0):
    parts = [box(5.5, 2.8, 18.5, 21.2, 1.6), fill(13.2, 2, 19.3, 8.6, 0), cut(fill(14.2, 1.5, 20, 7.6, 0)), line((13.2, 2.8), (13.2, 8), (18.5, 8), w=1.4)]
    return raster(root, parts, size, '#c9c9c9', bg, gap=gap)

def brand_icon(root, size, bg=None):
    """LANward mark: an accent tile with two arrows passing each other."""
    tile = ('+', _rr(1, 1, 23, 23, 5.5), (96, 205, 255))
    arrows = [line((6.5, 9), (16.5, 9), w=2.1), line((13.5, 6), (17, 9), (13.5, 12), w=2.1), line((17.5, 15), (7.5, 15), w=2.1), line((10.5, 12), (7, 15), (10.5, 18), w=2.1)]
    parts = [tile] + [(op, f, (0, 0, 0)) for op, f in arrows]
    return raster(root, parts, size, '#60cdff', bg)
