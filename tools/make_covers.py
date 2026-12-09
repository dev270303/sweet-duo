"""Draw the CrazyGames cover images for Ludo.

    py tools/make_covers.py        (needs Pillow: py -m pip install pillow)

Writes dist/covers/ludo-landscape-1920x1080.png, ludo-portrait-800x1200.png and
ludo-square-800x800.png. Board geometry and colours match ludo.html. The top-left
corner is kept free of the title, because CrazyGames puts its labels there.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'dist' / 'covers'

HEX = ['#e5484d', '#2ba56a', '#f2b52e', '#3d63dd']     # red, green, yellow, blue (as in ludo.html)
DARK = ['#a3242a', '#17703f', '#b97c07', '#22409e']
LIGHT = ['#fbd3d4', '#cdeedc', '#fde9bb', '#d3defa']
BG = '#0b1020'
PAPER = '#f4f1ea'
INK = '#1b2340'

TRACK = [
    [6, 1], [6, 2], [6, 3], [6, 4], [6, 5], [5, 6], [4, 6], [3, 6], [2, 6], [1, 6], [0, 6], [0, 7], [0, 8],
    [1, 8], [2, 8], [3, 8], [4, 8], [5, 8], [6, 9], [6, 10], [6, 11], [6, 12], [6, 13], [6, 14], [7, 14], [8, 14],
    [8, 13], [8, 12], [8, 11], [8, 10], [8, 9], [9, 8], [10, 8], [11, 8], [12, 8], [13, 8], [14, 8], [14, 7], [14, 6],
    [13, 6], [12, 6], [11, 6], [10, 6], [9, 6], [8, 5], [8, 4], [8, 3], [8, 2], [8, 1], [8, 0], [7, 0], [6, 0]
]
START = [0, 13, 26, 39]
SAFE = {0, 8, 13, 21, 26, 34, 39, 47}
LANE = [
    [[7, 1], [7, 2], [7, 3], [7, 4], [7, 5]],
    [[1, 7], [2, 7], [3, 7], [4, 7], [5, 7]],
    [[7, 13], [7, 12], [7, 11], [7, 10], [7, 9]],
    [[13, 7], [12, 7], [11, 7], [10, 7], [9, 7]],
]
BASE0 = [[0, 0], [0, 9], [9, 9], [9, 0]]
SLOT = [[2.1, 2.1], [3.9, 2.1], [2.1, 3.9], [3.9, 3.9]]

FONT_DIR = Path('C:/Windows/Fonts')


def font(size):
    for name in ('seguibl.ttf', 'ariblk.ttf', 'impact.ttf'):
        p = FONT_DIR / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


def rgb(h, a=255):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def mix(a, b, t):
    a, b = rgb(a), rgb(b)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)) + (255,)


def star(cx, cy, r):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
    return pts


# ---------------------------------------------------------------- pieces
def board(size):
    """The Ludo board as an RGBA image, size x size."""
    S = size
    c = S / 15.0
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = int(c * 0.6)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=rad, fill=rgb(PAPER))

    # bases
    for col, (r0, c0) in enumerate(BASE0):
        x0, y0 = c0 * c, r0 * c
        box = [x0 + c * 0.12, y0 + c * 0.12, x0 + 6 * c - c * 0.12, y0 + 6 * c - c * 0.12]
        # vertical gradient from colour to dark
        g = Image.new('RGBA', (int(box[2] - box[0]), int(box[3] - box[1])))
        gd = ImageDraw.Draw(g)
        for yy in range(g.height):
            gd.line([(0, yy), (g.width, yy)], fill=mix(HEX[col], DARK[col], yy / max(1, g.height - 1) * 0.8))
        m = Image.new('L', g.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, g.width - 1, g.height - 1], radius=int(c * 0.55), fill=255)
        im.paste(g, (int(box[0]), int(box[1])), m)
        # inner yard
        ib = [x0 + c * 1.0, y0 + c * 1.0, x0 + 5 * c, y0 + 5 * c]
        d.rounded_rectangle(ib, radius=int(c * 0.5), fill=rgb(PAPER))
        for sx, sy in SLOT:
            cx, cy = x0 + sx * c, y0 + sy * c
            rr = c * 0.55
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=rgb(LIGHT[col]), outline=rgb(HEX[col]), width=max(2, int(c * 0.08)))

    # track cells
    def cell(rc, fill, outline='#d8d2c4'):
        r, cc = rc
        x, y = cc * c, r * c
        d.rectangle([x, y, x + c, y + c], fill=rgb(fill), outline=rgb(outline), width=max(1, int(c * 0.04)))

    for i, rc in enumerate(TRACK):
        col = START.index(i) if i in START else None
        cell(rc, HEX[col] if col is not None else '#ffffff')
        if i in SAFE and col is None:
            r, cc = rc
            d.polygon(star((cc + .5) * c, (r + .5) * c, c * 0.36), fill=rgb('#c9c2b2'))
    for col, lane in enumerate(LANE):
        for rc in lane:
            cell(rc, HEX[col])
    # the three stub cells next to each lane entrance that are not in TRACK
    for rc in ([7, 0], [0, 7], [7, 14], [14, 7]):
        pass

    # centre triangles
    cx0, cy0, cx1, cy1 = 6 * c, 6 * c, 9 * c, 9 * c
    mid = (7.5 * c, 7.5 * c)
    tris = [  # red left, green top, yellow right, blue bottom
        [(cx0, cy0), (cx0, cy1), mid],
        [(cx0, cy0), (cx1, cy0), mid],
        [(cx1, cy0), (cx1, cy1), mid],
        [(cx0, cy1), (cx1, cy1), mid],
    ]
    for col, t in enumerate(tris):
        d.polygon(t, fill=rgb(HEX[col]))
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=rad, outline=rgb('#e2dccf'), width=max(2, int(c * 0.1)))
    return im


def token(r, col):
    """A glossy pawn seen from above, diameter 2r (+ shadow room)."""
    pad = int(r * 0.6)
    W = int(2 * r + 2 * pad)
    im = Image.new('RGBA', (W, W), (0, 0, 0, 0))
    sh = Image.new('L', (W, W), 0)
    ImageDraw.Draw(sh).ellipse([pad + r * 0.15, pad + r * 0.35, pad + 2 * r + r * 0.15, pad + 2 * r + r * 0.35], fill=150)
    sh = sh.filter(ImageFilter.GaussianBlur(r * 0.25))
    im.paste((0, 0, 0, 255), (0, 0), sh)
    d = ImageDraw.Draw(im)
    o = pad
    d.ellipse([o, o, o + 2 * r, o + 2 * r], fill=rgb(DARK[col]))
    d.ellipse([o + r * 0.12, o + r * 0.06, o + 2 * r - r * 0.12, o + 2 * r - r * 0.22], fill=rgb(HEX[col]))
    d.ellipse([o + r * 0.52, o + r * 0.46, o + r * 1.48, o + r * 1.42], fill=rgb('#ffffff', 235))
    d.ellipse([o + r * 0.68, o + r * 0.62, o + r * 1.32, o + r * 1.26], fill=rgb(HEX[col]))
    d.ellipse([o + r * 0.40, o + r * 0.22, o + r * 0.85, o + r * 0.52], fill=(255, 255, 255, 110))
    return im


def dice(s, pips=6):
    pad = int(s * 0.35)
    W = s + 2 * pad
    im = Image.new('RGBA', (W, W), (0, 0, 0, 0))
    sh = Image.new('L', (W, W), 0)
    ImageDraw.Draw(sh).rounded_rectangle([pad + s * .06, pad + s * .14, pad + s * 1.06, pad + s * 1.14], radius=int(s * .2), fill=170)
    im.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(s * .08)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([pad, pad + s * .06, pad + s, pad + s * 1.06], radius=int(s * .2), fill=rgb('#c9c3b6'))
    d.rounded_rectangle([pad, pad, pad + s, pad + s], radius=int(s * .2), fill=rgb('#ffffff'))
    spots = {1: [(.5, .5)], 2: [(.28, .28), (.72, .72)], 3: [(.27, .27), (.5, .5), (.73, .73)],
             4: [(.28, .28), (.72, .28), (.28, .72), (.72, .72)], 5: [(.27, .27), (.73, .27), (.5, .5), (.27, .73), (.73, .73)],
             6: [(.28, .24), (.72, .24), (.28, .5), (.72, .5), (.28, .76), (.72, .76)]}[pips]
    pr = s * .085
    for fx, fy in spots:
        x, y = pad + fx * s, pad + fy * s
        d.ellipse([x - pr, y - pr, x + pr, y + pr], fill=rgb(INK))
    return im


def paste_rot(dst, src, center, angle, shadow=0):
    r = src.rotate(angle, resample=Image.BICUBIC, expand=True)
    x, y = int(center[0] - r.width / 2), int(center[1] - r.height / 2)
    if shadow:
        a = r.split()[3].point(lambda v: v * 0.55)
        blur = a.filter(ImageFilter.GaussianBlur(shadow))
        dst.paste((0, 0, 0, 255), (x + int(shadow * 0.4), y + int(shadow * 0.9)), blur)
    _composite_clip(dst, r, x, y)


def _composite_clip(dst, src, x, y):
    sx, sy = max(0, -x), max(0, -y)
    crop = src.crop((sx, sy, src.width, src.height))
    dst.alpha_composite(crop, (max(0, x), max(0, y)))


def background(W, H):
    im = Image.new('RGBA', (W, H), rgb(BG))
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    spots = [(0.18, 0.2, HEX[0]), (0.85, 0.15, HEX[1]), (0.88, 0.9, HEX[2]), (0.1, 0.92, HEX[3]), (0.5, 0.5, '#5b4bd6')]
    R = max(W, H) * 0.42
    for fx, fy, colr in spots:
        x, y = fx * W, fy * H
        gd.ellipse([x - R, y - R, x + R, y + R], fill=rgb(colr, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(max(W, H) * 0.12))
    im.alpha_composite(glow)
    dots = ImageDraw.Draw(im)
    step = max(18, W // 60)
    for yy in range(step // 2, H, step):
        for xx in range(step // 2, W, step):
            dots.ellipse([xx - 1.2, yy - 1.2, xx + 1.2, yy + 1.2], fill=(255, 255, 255, 18))
    return im


def title(text_size, tagline=None):
    """Coloured LUDO wordmark (+ optional tagline) as RGBA."""
    f = font(text_size)
    letters = ['L', 'U', 'D', 'O']
    widths = [f.getbbox(ch)[2] - f.getbbox(ch)[0] for ch in letters]
    gap = int(text_size * 0.04)
    tw = sum(widths) + gap * 3
    asc = f.getbbox('LUDO')
    th = asc[3] - asc[1]
    tf = font(int(text_size * 0.22)) if tagline else None
    tag_h = (tf.getbbox(tagline)[3] - tf.getbbox(tagline)[1] + int(text_size * 0.18)) if tagline else 0
    tag_w = (tf.getbbox(tagline)[2] - tf.getbbox(tagline)[0]) if tagline else 0
    W = max(tw, tag_w) + int(text_size * 0.3)
    H = th + tag_h + int(text_size * 0.35)
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = (W - tw) // 2
    y = int(text_size * 0.08) - asc[1]
    depth = max(3, int(text_size * 0.06))
    for i, ch in enumerate(letters):
        bx = x - f.getbbox(ch)[0]
        for k in range(depth, 0, -1):
            d.text((bx, y + k), ch, font=f, fill=rgb(DARK[i]))
        d.text((bx, y), ch, font=f, fill=rgb(HEX[i]), stroke_width=max(2, int(text_size * 0.025)), stroke_fill=rgb('#ffffff'))
        x += widths[i] + gap
    if tagline:
        tb = tf.getbbox(tagline)
        ty = int(text_size * 0.08) + th + depth + int(text_size * 0.16)
        d.text(((W - (tb[2] - tb[0])) // 2 - tb[0], ty - tb[1]), tagline, font=tf, fill=rgb('#f4f1ea'))
        im.info['tag_y'] = ty - int(text_size * 0.06)
    return im


# tokens on the track in the cover: (colour, absolute TRACK index). Two more per colour wait in base slots 1 and 2.
TOKENS0 = [(0, 4), (0, 10), (1, 15), (1, 22), (2, 30), (2, 33), (3, 43), (3, 48)]


def params(w, h, layout):
    """Positions and sizes for one layout at pixel size w x h."""
    if layout == 'landscape':
        bsize, bc, ang = int(h * 0.76), (int(w * 0.275), int(h * 0.52)), -9
        tsize, tc, tag = int(h * 0.25), (int(w * 0.745), int(h * 0.58)), 'Play online with friends'
        dsz, dc, dang = int(h * 0.17), (int(w * 0.70), int(h * 0.19)), 18
    elif layout == 'portrait':
        bsize, bc, ang = int(w * 0.84), (int(w * 0.5), int(h * 0.42)), -8
        tsize, tc, tag = int(w * 0.29), (int(w * 0.5), int(h * 0.84)), 'Play online with friends'
        dsz, dc, dang = int(w * 0.22), (int(w * 0.8), int(h * 0.14)), 18
    else:
        bsize, bc, ang = int(w * 0.6), (int(w * 0.46), int(h * 0.385)), -8
        tsize, tc, tag = int(w * 0.215), (int(w * 0.5), int(h * 0.855)), None
        dsz, dc, dang = int(w * 0.17), (int(w * 0.84), int(h * 0.17)), 18
    return dict(bsize=bsize, bc=bc, ang=ang, tsize=tsize, tc=tc, tag=tag, dsz=dsz, dc=dc, dang=dang)


def scene(W, H, layout):
    SS = 2                                   # supersample for smooth edges
    w, h = W * SS, H * SS
    im = background(w, h)
    P = params(w, h, layout)
    bsize, bc, ang, tsize, tc, tag, dsz, dc, dang = (P[k] for k in ('bsize', 'bc', 'ang', 'tsize', 'tc', 'tag', 'dsz', 'dc', 'dang'))

    b = board(bsize)
    # tokens on the board, positioned in board coordinates before rotating
    c = bsize / 15.0
    for col, ti in TOKENS0:
        r, cc = TRACK[ti]
        t = token(c * 0.42, col)
        b.alpha_composite(t, (int((cc + .5) * c - t.width / 2), int((r + .5) * c - t.height / 2)))
    for col in range(4):                      # two tokens still waiting in each base
        r0, c0 = BASE0[col]
        for k in (1, 2):
            sx, sy = SLOT[k]
            t = token(c * 0.42, col)
            b.alpha_composite(t, (int((c0 + sx) * c - t.width / 2), int((r0 + sy) * c - t.height / 2)))
    paste_rot(im, b, bc, ang, shadow=int(bsize * 0.035))

    # a big token jumping off the board, and the dice
    big = token(bsize * 0.075, 0)
    paste_rot(im, big, (bc[0] + int(bsize * 0.44), bc[1] + int(bsize * 0.36)), 0)
    paste_rot(im, dice(dsz, 6), dc, dang)

    t = title(tsize, tag)
    im.alpha_composite(t, (int(tc[0] - t.width / 2), int(tc[1] - t.height / 2)))
    return im.resize((W, H), Image.LANCZOS).convert('RGB')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (W, H), layout in [('landscape-1920x1080', (1920, 1080), 'landscape'),
                                 ('portrait-800x1200', (800, 1200), 'portrait'),
                                 ('square-800x800', (800, 800), 'square')]:
        p = OUT / f'ludo-{name}.png'
        scene(W, H, layout).save(p, optimize=True)
        print('wrote', p.relative_to(ROOT), f'{p.stat().st_size // 1024} KB')


if __name__ == '__main__':
    main()
