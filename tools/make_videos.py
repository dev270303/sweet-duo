"""Render the CrazyGames preview videos for Ludo.

    py tools/make_videos.py        (needs Pillow and imageio-ffmpeg: py -m pip install pillow imageio-ffmpeg)

Writes dist/videos/ludo-landscape-1920x1080.mp4 and ludo-portrait-1080x1620.mp4:
silent, 30 fps, about 16 seconds. Each opens on the matching cover image (tools/make_covers.py),
then plays real Ludo turns on that board under the game's rules: a 6 brings a token out and
gives another roll, tokens move square by square, a capture sends the other token home
and gives another roll.
"""
import math
import random
import subprocess

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

from make_covers import (BASE0, LANE, OUT as COVERS_OUT, ROOT, SLOT, START, TOKENS0, TRACK,
                         background, board, dice, params, title, token)

FPS = 30
OUT = ROOT / 'dist' / 'videos'
SS = 2      # sprites are drawn at 2x and scaled down for smooth edges


def sprite(img, scale=1 / SS):
    return img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)


def point(col, p, k):
    """Centre of a token in board cells (x, y). p: -1 base, 0..50 track, 51..55 lane, 56 home."""
    if p == -1:
        r0, c0 = BASE0[col]
        sx, sy = SLOT[k]
        return c0 + sx, r0 + sy
    if p <= 50:
        r, c = TRACK[(START[col] + p) % 52]
        return c + .5, r + .5
    if p <= 55:
        r, c = LANE[col][p - 51]
        return c + .5, r + .5
    return 7.5, 7.5


# ---------------------------------------------------------------- the game being shown
def initial_tokens():
    toks = {}
    on_track = {}
    for col, abs_i in TOKENS0:
        on_track.setdefault(col, []).append((abs_i - START[col]) % 52)
    for col in range(4):
        a, b = on_track[col]
        toks[(col, 0)] = a
        toks[(col, 3)] = b
        toks[(col, 1)] = -1
        toks[(col, 2)] = -1
    return toks


# (colour, dice value, token k). Captures are found automatically.
TURNS = [
    (0, 6, 1),   # red rolls 6: token out of base, roll again
    (0, 5, 3),   # red lands on green and captures it, roll again
    (0, 2, 0),
    (1, 4, 3),   # green to the yellow start square (safe)
    (2, 3, 3),
    (3, 6, 3),   # blue rolls 6, roll again
    (3, 1, 0),
    (0, 4, 0),
]
SAFE_ABS = {0, 8, 13, 21, 26, 34, 39, 47}


def timeline():
    """Yield one frame state per frame."""
    toks = initial_tokens()

    def frame(**kw):
        st = dict(toks=dict(toks), moving=None, lift=0.0, face=6, spin=0.0, hl=None, tag=1.0, flying=None)
        st.update(kw)
        return st

    n = lambda sec: max(1, round(sec * FPS))
    # opening: the cover itself, then the tagline fades out
    for _ in range(n(0.7)):
        yield frame()
    for i in range(n(0.5)):
        yield frame(tag=1 - (i + 1) / n(0.5))

    rnd = random.Random(3)
    for col, val, k in TURNS:
        # dice tumble
        T = n(0.7)
        face = rnd.randint(1, 6)
        for i in range(T):
            u = (i + 1) / T
            if i % 3 == 0:
                face = rnd.choice([f for f in range(1, 7) if f != face])
            yield frame(hl=col, face=face if u < 0.85 else val, spin=(1 - u) ** 2 * 540, tag=0)
        for _ in range(n(0.22)):
            yield frame(hl=col, face=val, tag=0)

        # move square by square
        p = toks[(col, k)]
        path = [0] if p == -1 else list(range(p + 1, p + val + 1))
        for target in path:
            a = point(col, toks[(col, k)], k)
            b = point(col, target, k)
            H = n(0.3 if toks[(col, k)] == -1 else 0.17)
            for i in range(H):
                u = (i + 1) / H
                pos = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
                yield frame(hl=col, face=val, tag=0, moving=((col, k), pos), lift=math.sin(math.pi * u))
            toks[(col, k)] = target

        # capture: an opponent alone on a non-safe track square goes back to base
        if 0 <= toks[(col, k)] <= 50:
            abs_i = (START[col] + toks[(col, k)]) % 52
            if abs_i not in SAFE_ABS:
                for (oc, ok), op in list(toks.items()):
                    if oc != col and 0 <= op <= 50 and (START[oc] + op) % 52 == abs_i:
                        a = point(oc, op, ok)
                        b = point(oc, -1, ok)
                        F = n(0.45)
                        for i in range(F):
                            u = (i + 1) / F
                            e = 1 - (1 - u) ** 3
                            pos = (a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e)
                            yield frame(hl=col, face=val, tag=0, flying=((oc, ok), pos, math.sin(math.pi * u)))
                        toks[(oc, ok)] = -1
        for _ in range(n(0.25)):
            yield frame(hl=col, face=val, tag=0)
    for _ in range(n(0.6)):
        yield frame(face=TURNS[-1][1], tag=0)


# ---------------------------------------------------------------- drawing
class Renderer:
    def __init__(self, W, H, layout):
        self.W, self.H = W, H
        P = params(W, H, layout)
        self.P = P
        self.bg = sprite(background(W * SS, H * SS))     # same look as the cover (drawn at 2x)
        self.bsize = P['bsize']
        self.c = self.bsize / 15.0
        self.board = sprite(board(self.bsize * SS))
        # board shadow (same every frame)
        rot = self.board.rotate(P['ang'], resample=Image.BICUBIC, expand=True)
        sh = rot.split()[3].point(lambda v: v * 0.55).filter(ImageFilter.GaussianBlur(int(self.bsize * 0.035)))
        self.shadow_off = (int(self.bsize * 0.035 * 0.4), int(self.bsize * 0.035 * 0.9))
        self.shadow = sh
        self.tok = [sprite(token(self.c * 0.42 * SS, col)) for col in range(4)]
        self.tok_big = [sprite(token(self.c * 0.42 * SS * 1.25, col)) for col in range(4)]
        self.big = sprite(token(self.bsize * 0.075 * SS, 0))
        self.dice = {v: sprite(dice(P['dsz'] * SS, v)) for v in range(1, 7)}
        t = title(P['tsize'] * SS, P['tag'])
        tag_y = t.info.get('tag_y')
        self.title = sprite(t)
        if tag_y is not None:
            logo = t.copy()
            ImageDraw.Draw(logo).rectangle([0, tag_y, logo.width, logo.height], fill=(0, 0, 0, 0))
            self.logo = sprite(logo)
        else:
            self.logo = self.title
        # static layer: background + shadow
        self.base = self.bg.copy()
        rx = P['bc'][0] - rot.width // 2 + self.shadow_off[0]
        ry = P['bc'][1] - rot.height // 2 + self.shadow_off[1]
        self.base.paste((0, 0, 0, 255), (rx, ry), self.shadow)

    def put(self, dst, img, cx, cy):
        x, y = int(round(cx - img.width / 2)), int(round(cy - img.height / 2))
        sx, sy = max(0, -x), max(0, -y)
        dst.alpha_composite(img.crop((sx, sy, img.width, img.height)), (max(0, x), max(0, y)))

    def frame(self, st):
        P, c = self.P, self.c
        b = self.board.copy()
        if st['hl'] is not None:
            r0, c0 = BASE0[st['hl']]
            d = ImageDraw.Draw(b)
            pad = c * 0.05
            d.rounded_rectangle([c0 * c + pad, r0 * c + pad, (c0 + 6) * c - pad, (r0 + 6) * c - pad],
                                radius=int(c * 0.6), outline=(27, 35, 64, 230), width=max(3, int(c * 0.14)))
        moving = st['moving'][0] if st['moving'] else None
        flying = st['flying'][0] if st['flying'] else None
        for (col, k), p in sorted(st['toks'].items()):
            if (col, k) in (moving, flying):
                continue
            x, y = point(col, p, k)
            self.put(b, self.tok[col], x * c, y * c)
        for item, lift in ((st['flying'], None), (st['moving'], st['lift'])):
            if not item:
                continue
            (col, k), (x, y) = item[0], item[1]
            l = lift if lift is not None else item[2]
            spr = self.tok_big[col] if l > 0.35 else self.tok[col]
            self.put(b, spr, x * c, y * c - l * c * 0.55)
        rot = b.rotate(P['ang'], resample=Image.BICUBIC, expand=True)
        im = self.base.copy()
        self.put(im, rot, *P['bc'])
        self.put(im, self.big, P['bc'][0] + self.bsize * 0.44, P['bc'][1] + self.bsize * 0.36)
        dimg = self.dice[st['face']].rotate(P['dang'] + st['spin'], resample=Image.BICUBIC, expand=True)
        self.put(im, dimg, *P['dc'])
        if st['tag'] >= 1:
            self.put(im, self.title, *P['tc'])
        else:
            self.put(im, self.logo, *P['tc'])
            if st['tag'] > 0:
                fade = Image.blend(Image.new('RGBA', self.title.size, (0, 0, 0, 0)), self.title, st['tag'])
                # only the tagline part fades; the logo is already drawn
                self.put(im, fade, *P['tc'])
        return im.convert('RGB')


def render(W, H, layout, name):
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f'ludo-{name}.mp4'
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
           '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-preset', 'medium',
           '-movflags', '+faststart', str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    r = Renderer(W, H, layout)
    n = 0
    for st in timeline():
        proc.stdin.write(r.frame(st).tobytes())
        n += 1
    proc.stdin.close()
    proc.wait()
    print(f'wrote {out.relative_to(ROOT)}: {n / FPS:.1f}s, {out.stat().st_size / 1e6:.1f} MB')
    return out


if __name__ == '__main__':
    render(1920, 1080, 'landscape', 'landscape-1920x1080')
    render(1080, 1620, 'portrait', 'portrait-1080x1620')
