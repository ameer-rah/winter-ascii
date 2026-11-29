#!/usr/bin/env python3
"""Winter night, drawn in coloured ASCII pixel art.

The scene develops piece by piece -- sky and stars, moon, snowy hills, the ice
rink, then the Christmas tree growing from the ground up -- before two skaters
glide in hand in hand while the stars twinkle and snow falls.

Close the window or press Esc to quit.  Needs: pip install pygame numpy
"""
import math

import numpy as np
import pygame

COLS, ROWS = 200, 84
FPS = 30

# glyphs from light to dense
RAMP = " .,:;-=+*oxX#%@"    

# flicker shown while a cell is developing
SCRAMBLE = "01<>/\\|?!$&"       
GLYPHS = RAMP + SCRAMBLE

# when each part of the scene starts developing + for how long in sec
TIMELINE = {
    "sky": (0.0, 2.0),
    "moon": (1.5, 1.2),
    "hills": (2.5, 1.5),
    "ice": (3.5, 1.5),
    "tree": (5.0, 3.5),
    "topstar": (9.3, 0.6),
}
GROUPS = list(TIMELINE)
STAR_START, SNOW_START, BLINK_START, SKATE_START, METEOR_START = 0.3, 6.0, 8.5, 10.0, 13.0

HORIZON = int(ROWS * 0.5)
ICE_TOP = int(ROWS * 0.6)
MOON = (ROWS * 0.17, COLS * 0.84, 10.0)          # row, col, radius (columns)
TREE_CX, TREE_TOP, TREE_HALFW = COLS * 0.2, ROWS * 0.11, 36
SK_CX, SK_A = COLS * 0.55, COLS * 0.3           # skating loop, in columns
SK_CY, SK_B = ICE_TOP + (ROWS - ICE_TOP) * 0.7, (ROWS - ICE_TOP) * 0.12

rng = np.random.default_rng(2026)


def rgb(*c):
    return np.array(c, np.float32)


# skaters
SKATER = [
    ".....PPP.....",
    "....HHHHH....",
    "...HHHHHHH...",
    "...WWWWWWW...",
    "...SSSSSSS...",
    "...SESSSES...",
    "...RSSSSSR...",
    "....SSMSS....",
    ".....SSS.....",
    "...FFFFFFF...",
    "..CCCFFCCCC..",
    "GCCCCFFCCCCCG",
    "..CCCFFCCCD..",
    "..CCCCCCCCD..",
    "..CCCCCCCCD..",
    "...CCCCCCD...",
    "...LLLLLLL...",
    "...LLL.LLL...",
    "...LLL.LLL...",
    "...BBB.BBB...",
    "..KKKK.KKKK..",
]
# one leg pushing out to the side
PUSH_LEGS = {  
    17: "...LLL..LLL..",
    18: "...LLL...LLL.",
    19: "...BBB....BBB",
    20: "..KKKK....KKK",
}

LONG_HAIR = {
    4: "..ASSSSSSSA..",
    5: "..ASESSSESA..",
    6: "..ARSSSSSRA..",
    7: "..AASSMSSAA..",
    8: "..AA.SSS.AA..",
}

SHARED = dict(P=rgb(1, 1, 1), W=rgb(0.95, 0.95, 0.95), S=rgb(0.98, 0.78, 0.62),
              E=rgb(0.08, 0.08, 0.12), R=rgb(0.95, 0.45, 0.45), M=rgb(0.75, 0.2, 0.2),
              L=rgb(0.32, 0.3, 0.5), B=rgb(0.96, 0.96, 0.96), K=rgb(0.7, 0.78, 0.85),
              A=rgb(0.45, 0.25, 0.1))

PALETTE_BOY = dict(SHARED, H=rgb(0.85, 0.1, 0.1), F=rgb(0.1, 0.7, 0.25),
                   C=rgb(0.15, 0.35, 0.85), D=rgb(0.08, 0.2, 0.55), G=rgb(0.85, 0.1, 0.1))

PALETTE_GIRL = dict(SHARED, H=rgb(0.95, 0.4, 0.65), F=rgb(1, 0.55, 0.75),
                    C=rgb(0.75, 0.12, 0.2), D=rgb(0.5, 0.06, 0.12), G=rgb(0.95, 0.4, 0.65))

def make_sprite(overrides, palette):
    rows = [overrides.get(i, line) for i, line in enumerate(SKATER)]
    col = np.zeros((len(rows), len(rows[0]), 3), np.float32)
    mask = np.zeros(col.shape[:2], bool)
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            if ch != ".":
                col[r, c], mask[r, c] = palette[ch], True
    # cells are about twice as tall as wide, so double each sprite pixel sideways
    return np.repeat(col, 2, axis=1), np.repeat(mask, 2, axis=1)

def blit(color, scol, smask, top, left, alpha=None, cover=None):
    # draw a sprite onto the color grid, clipping to the screen
    h, w = smask.shape
    r0, c0, r1, c1 = max(top, 0), max(left, 0), min(top + h, ROWS), min(left + w, COLS)
    
    if r0 >= r1 or c0 >= c1:
        return
    
    sc = scol[r0 - top:r1 - top, c0 - left:c1 - left]
    sm = smask[r0 - top:r1 - top, c0 - left:c1 - left]
    a = 1.0 if alpha is None else alpha[r0 - top:r1 - top, None, None]
    dst = color[r0:r1, c0:c1]
    dst[sm] = (dst * (1 - a) + sc * a)[sm]
    if cover is not None:
        cover[r0:r1, c0:c1] |= sm


# scene
class Scene:
    def __init__(self, aspect):

         # cell height / cell width
        self.aspect = aspect
        self.R, self.C = np.mgrid[0:ROWS, 0:COLS].astype(np.float32)
        self.noise = rng.random((ROWS, COLS), dtype=np.float32)
        self.color = np.zeros((ROWS, COLS, 3), np.float32)
        self.group = np.zeros((ROWS, COLS), np.int8)
        self.key = np.zeros((ROWS, COLS), np.float32)  # reveal order inside a group
        self.start = np.array([TIMELINE[g][0] for g in GROUPS], np.float32)
        self.dur = np.array([TIMELINE[g][1] for g in GROUPS], np.float32)
        self.build_sky()
        self.build_moon()
        self.build_hills()
        self.build_ice()
       
        # remember what is behind the tree so it shows until the tree grows
        self.under = (self.color.copy(), self.group.copy(), self.key.copy())
        self.build_tree()
        self.build_stars()
        self.build_snow()
        self.build_skaters()

    # helpers
    def dist(self, row, col):
        return np.hypot(self.C - col, (self.R - row) * self.aspect)

    def paint(self, mask, color, group, key):
        self.color[mask] = np.broadcast_to(np.asarray(color, np.float32), (ROWS, COLS, 3))[mask]
        self.group[mask] = GROUPS.index(group)
        self.key[mask] = np.broadcast_to(np.asarray(key, np.float32), (ROWS, COLS))[mask]

    def pine(self, cx, top, base, halfw, tiers):
        mask = np.zeros((ROWS, COLS), bool)

        # 0 at a tier's tip, 1 at its hem
        frac = np.zeros((ROWS, COLS), np.float32)
        h = base - top

        # upper tiers sit in front
        for i in range(tiers):
            t0 = top + h * i / (tiers + 0.5)
            t1 = top + h * (i + 1.5) / (tiers + 0.5)
            w = halfw * (i + 1.5) / (tiers + 0.5)
            f = (self.R - t0) / (t1 - t0)
            hem = 1 - 0.15 * np.abs(np.sin((self.C - cx) * 0.8))
            inside = (f >= 0) & (f <= hem) & (np.abs(self.C - cx) <= w * f + 0.5)
            frac = np.where(inside & ~mask, f, frac)
            mask |= inside
        shade = np.clip(0.65 + 0.35 * (self.C - cx) / halfw, 0, 1) * (0.6 + 0.4 * frac)
        return mask, frac, shade

    # static layers - painted back to front
    def build_sky(self):
        g = np.clip(self.R / HORIZON, 0, 1)[..., None]
        col = rgb(0.01, 0.01, 0.05) * (1 - g) + rgb(0.05, 0.07, 0.17) * g
        col = col + rgb(0.1, 0.1, 0.12) * np.exp(-self.dist(*MOON[:2]) / 14)[..., None]
        self.paint(self.R < ICE_TOP, col, "sky", self.noise)

    def build_moon(self):
        mr, mc, rad = MOON
        d = self.dist(mr, mc)
        shade = 1 - 0.3 * np.clip((mc - self.C) / rad, 0, 1)
        col = rgb(0.96, 0.94, 0.82) * shade[..., None]
        for dr, dc, cr in [(-3, -3, 2.5), (2, 4, 2.0), (4, -3, 1.6), (-4, 4, 1.2)]:
            col[self.dist(mr + dr / self.aspect, mc + dc) < cr] *= 0.8
        self.paint(d < rad, col, "moon", d / rad)

    def build_hills(self):
        c = self.C[0]
        far = HORIZON - 7 - 4 * np.sin(c * 0.035 + 1) - 2 * np.sin(c * 0.11)
        near = HORIZON + 1 - 3 * np.sin(c * 0.05 + 3) - 1.5 * np.sin(c * 0.17 + 2)
        key = self.C / COLS * 0.75 + self.noise * 0.25
        for line, dark, lit in [(far, rgb(0.08, 0.1, 0.2), rgb(0.12, 0.12, 0.16)),
                                (near, rgb(0.28, 0.33, 0.48), rgb(0.25, 0.25, 0.28))]:
            light = np.clip(1 - (self.R - line) / 8, 0, 1)[..., None]   # moonlit crests
            self.paint(self.R >= line, dark + lit * light, "hills", key)
        for cx, height in [(66, 12), (78, 16), (90, 10), (114, 13), (128, 10),
                           (146, 17), (160, 11), (178, 15), (193, 10)]:
            base = near[cx] + 2
            mask, frac, shade = self.pine(cx, base - height, base, height * self.aspect * 0.3, 3)
            col = rgb(0.03, 0.16, 0.1) + rgb(0.1, 0.25, 0.14) * shade[..., None]
            col = np.where((frac > 0.78)[..., None], rgb(0.8, 0.86, 0.96), col)  # snowy hems
            self.paint(mask, col, "hills", key)

    def build_ice(self):
        key = self.C / COLS * 0.8 + self.noise * 0.2
        bank_top = ICE_TOP - 1 - (np.sin(self.C[0] * 0.3) > 0.6)
        bank = (self.R >= bank_top) & (self.R <= ICE_TOP + 1)
        self.paint(bank, rgb(0.82, 0.87, 0.97) * (0.85 + 0.15 * self.noise)[..., None], "ice", key)
        g = ((self.R - ICE_TOP) / (ROWS - ICE_TOP))[..., None]
        col = rgb(0.25, 0.4, 0.6) * (1 - g) + rgb(0.4, 0.58, 0.8) * g
        sheen = np.clip(np.sin(self.C * 0.045 - self.R * 0.25), 0, 1) ** 4
        col = col + rgb(0.15, 0.15, 0.15) * sheen[..., None]
        for a, b in [(0.22, 0.3), (0.3, 0.45), (0.38, 0.6)]:   # old skate marks
            e = np.hypot((self.C - SK_CX) / (COLS * a), (self.R - SK_CY) / ((ROWS - ICE_TOP) * b))
            col[(np.abs(e - 1) < 0.025) & (self.noise > 0.35)] += 0.18
        self.paint(self.R >= ICE_TOP + 2, col, "ice", key)

    def build_tree(self):
        cx, top, base = TREE_CX, TREE_TOP, ICE_TOP - 4
        key = np.clip(1 - (self.R - top) / (ICE_TOP - top), 0, 1) * 0.85 + self.noise * 0.15
        mask, frac, shade = self.pine(cx, top, base, TREE_HALFW, 5)

        trunk = (np.abs(self.C - cx) <= 3) & (self.R >= base - 1) & (self.R < ICE_TOP)
        bark = 0.6 + 0.4 * np.clip((self.C - cx + 3) / 6, 0, 1) * (0.7 + 0.3 * self.noise)
        self.paint(trunk, rgb(0.45, 0.25, 0.1) * bark[..., None], "tree", key)

        shade = np.clip(shade + (self.noise - 0.5) * 0.3, 0, 1)[..., None]
        col = rgb(0.02, 0.22, 0.07) * (1 - shade) + rgb(0.25, 0.8, 0.3) * shade
        col = np.where(((frac > 0.88) & (self.noise > 0.45))[..., None], rgb(0.85, 0.9, 1), col)
        self.paint(mask, col, "tree", key)
        for k in range(1, 5):                                     # gold garland
            y = top + (base - top) * k / 5.2 + 0.12 * (self.C - cx) + 1.2 * np.sin(self.C * 0.3)
            gold = rgb(0.95, 0.78, 0.25) * (0.8 + 0.2 * self.noise)[..., None]
            self.paint(mask & (np.abs(self.R - y) < 0.5), gold, "tree", key)

        # ornaments: small round baubles spread over the branches
        centers = []
        for r, c in rng.permutation(np.argwhere(mask & (frac > 0.3))):
            if len(centers) == 26:
                break
            if not (mask[r, max(c - 3, 0)] and mask[r, min(c + 3, COLS - 1)] and mask[min(r + 1, ROWS - 1), c]):
                continue
            if all(math.hypot(c - c2, (r - r2) * self.aspect) >= 7 for r2, c2 in centers):
                centers.append((r, c))
        baubles = [rgb(0.95, 0.15, 0.15), rgb(1, 0.8, 0.2), rgb(0.3, 0.55, 1),
                   rgb(1, 0.45, 0.75), rgb(0.9, 0.9, 1), rgb(1, 0.5, 0.1)]
        self.orn_colors = np.array([baubles[i % len(baubles)] for i in range(len(centers))])
        self.orn_phase = rng.random(len(centers)) * 2 * np.pi
        self.orn_id = np.full((ROWS, COLS), -1, np.int16)
        for i, (r, c) in enumerate(centers):
            self.orn_id[self.dist(r, c) < 2.0] = i
        orn = self.orn_id >= 0
        self.paint(orn, self.orn_colors[np.maximum(self.orn_id, 0)], "tree", key)

        # five-pointed star on top
        sr, sc = top - 3, cx
        self.star_d = self.dist(sr, sc)
        ang = np.arctan2((self.R - sr) * self.aspect, self.C - sc) + np.pi / 2
        edge = 6.5 * (0.45 + 0.55 * ((np.cos(5 * ang) + 1) / 2) ** 2)
        core = np.clip(1 - self.star_d / 2.5, 0, 1)[..., None]
        self.paint(self.star_d < edge, rgb(1, 0.85, 0.2) + rgb(0, 0.15, 0.6) * core,
                   "topstar", self.star_d / 7)

    # animated things
    def build_stars(self):
        r = rng.integers(0, HORIZON - 6, 600)
        c = rng.integers(0, COLS, 600)
        keep = np.hypot(c - MOON[1], (r - MOON[0]) * self.aspect) > MOON[2] + 3
        self.star_r, self.star_c = r[keep][:170], c[keep][:170]
        n = len(self.star_r)
        self.star_phase = rng.random(n) * 2 * np.pi
        self.star_speed = rng.uniform(1, 4, n)
        self.star_bright = rng.uniform(0.5, 1, n)
        self.star_t = STAR_START + rng.random(n) * 2.5
        self.star_tint = np.where(rng.random(n)[:, None] < 0.3, rgb(1, 0.9, 0.6), rgb(0.85, 0.9, 1))

    def build_snow(self):
        n = 230
        self.snow_x = rng.random(n) * COLS
        self.snow_y0 = -rng.random(n) * ROWS
        self.snow_v = rng.uniform(2.5, 8, n)
        self.snow_sway = rng.uniform(0.5, 2.5, n)
        self.snow_phase = rng.random(n) * 2 * np.pi

    def build_skaters(self):
        self.skaters = []
        for overrides_hair, palette in [({}, PALETTE_BOY), (LONG_HAIR, PALETTE_GIRL)]:
            frames = []
            for legs in ({}, PUSH_LEGS):
                frames.append(make_sprite({**overrides_hair, **legs}, palette))
            self.skaters.append(frames)

    def draw_skaters(self, t, color, cover):
        tau = t - SKATE_START
        w = 0.33

        # glide in from the right
        entry = max(0.0, 2.5 - tau)
        x = SK_CX + SK_A * math.cos(w * tau) + entry * 50
        feet = int(round(SK_CY + SK_B * math.sin(w * tau)))
        moving_left = -SK_A * w * math.sin(w * tau) - (50 if entry > 0 else 0) < 0
        stride = int(t * 2.2) % 2
        for i, frames in enumerate(self.skaters):
            # the two push alternately
            scol, smask = frames[stride ^ i]
            if moving_left:
                scol, smask = scol[:, ::-1], smask[:, ::-1]
            h, sw = smask.shape

            # side by side, hands joined
            left = int(round(x)) - sw + i * sw
            blit(color, scol, smask, feet - h + 1, left, cover=cover)
            k = 8  # reflection in the ice
            fade = (0.35 * (1 - np.arange(k) / k)).astype(np.float32)
            blit(color, scol[::-1][:k], smask[::-1][:k], feet + 1, left, fade)

    def progress(self, t, group, key):
        return (t - self.start[group]) / self.dur[group] * 1.2 - key

    def frame(self, t):
        prog = self.progress(t, self.group, self.key)
        vis = prog > 0
        dev = vis & (prog < 0.15) # cells still "developing"
        color = np.where(vis[..., None], self.color, 0).astype(np.float32)
        ucolor, ugroup, ukey = self.under
        behind = ~vis & (self.progress(t, ugroup, ukey) > 0)
        color[behind] = ucolor[behind]
        
        # explicit glyph overrides
        force = np.full((ROWS, COLS), -1, np.int16)

        # blinking ornaments
        m = vis & ~dev & (self.orn_id >= 0) & (t > BLINK_START)
        blink = 0.5 + 0.5 * np.sin(t * 2.5 + self.orn_phase)
        oid = self.orn_id[m]
        color[m] = self.orn_colors[oid] * (0.35 + 0.65 * blink[oid])[:, None]

        # glowing star on the tree
        lit = TIMELINE["topstar"][0] + TIMELINE["topstar"][1]
        if t > lit:
            k = min(1.0, t - lit) * (0.75 + 0.25 * math.sin(t * 3))
            color += rgb(1, 0.8, 0.3) * (np.exp(-self.star_d / 4) * 0.5 * k)[..., None] * vis[..., None]

        sky = (vis & (self.group == GROUPS.index("sky"))) | (behind & (ugroup == GROUPS.index("sky")))

        # twinkling stars
        on = (t > self.star_t) & sky[self.star_r, self.star_c]
        b = self.star_bright * (0.55 + 0.45 * np.sin(t * self.star_speed + self.star_phase))
        r, c, b = self.star_r[on], self.star_c[on], b[on]
        color[r, c] = self.star_tint[on] * b[:, None]
        force[r, c] = np.where(b > 0.75, GLYPHS.index("*"), np.where(b > 0.5, GLYPHS.index("+"), GLYPHS.index(".")))

        # an occasional shooting star
        if t > METEOR_START:
            cycle, p = divmod(t - METEOR_START, 8.0)
            if p < 1.0:
                mr = np.random.default_rng(int(cycle))
                r0, c0 = mr.uniform(2, 14), mr.uniform(90, 170)
                for j in range(12):
                    rr, cc = int(r0 + (p * 14 - j * 0.35)), int(c0 - p * 45 + j)
                    if 0 <= rr < ROWS and 0 <= cc < COLS and sky[rr, cc]:
                        color[rr, cc] = rgb(1, 1, 0.9) * (1 - j / 12) * (1 - p * 0.5)
                        force[rr, cc] = GLYPHS.index("*" if j == 0 else "-")

        # the ice mirrors what stands behind it
        a, k = ICE_TOP + 2, min(14, ROWS - ICE_TOP - 2)
        src = color[ICE_TOP - 2 - np.arange(k)]
        alpha = (0.35 * (1 - np.arange(k) / k))[:, None, None]
        color[a:a + k] = np.where(vis[a:a + k, :, None], color[a:a + k] * (1 - alpha) + src * alpha, color[a:a + k])

        # developing cells flash with random glyphs before settling
        color[dev] = color[dev] * 0.4 + rgb(0.5, 0.7, 0.6)
        force[dev] = rng.integers(len(RAMP), len(GLYPHS), int(dev.sum()))

        skaters = np.zeros((ROWS, COLS), bool)
        if t > SKATE_START:
            self.draw_skaters(t, color, skaters)

        # falling snow, in front of everything
        if t > SNOW_START:
            tau = t - SNOW_START
            yy = self.snow_y0 + self.snow_v * tau
            ok = (np.arange(len(yy)) < len(yy) * min(1.0, tau / 4)) & (yy >= 0)
            sr = ((yy % (ROWS + 4)) - 2).astype(int)
            sc = ((self.snow_x + self.snow_sway * np.sin(tau * 0.8 + self.snow_phase)) % COLS).astype(int)
            ok &= (sr >= 0) & (sr < ROWS)
            big = self.snow_v[ok] > 6
            color[sr[ok], sc[ok]] = np.where(big[:, None], rgb(1, 1, 1), rgb(0.7, 0.75, 0.85))
            force[sr[ok], sc[ok]] = np.where(big, GLYPHS.index("*"), GLYPHS.index("."))

        # pick a glyph from brightness, then color it at full saturation
        color = np.clip(color, 0, 1)
        # solid objects use dense glyphs and let colour do the shading
        # the open sky picks sparser glyphs the darker it is.
        mx = color.max(axis=2)
        v = mx ** 1.2 * 1.15 + (self.noise - 0.5) * 0.15
        idx = np.clip(np.rint(v * (len(RAMP) - 1)), 0, len(RAMP) - 1).astype(np.int16)
        solid = ((vis & (self.group != GROUPS.index("sky")))
                 | (behind & (ugroup != GROUPS.index("sky"))))
        idx = np.where(solid, len(RAMP) - 1 - (self.noise * 4).astype(np.int16), idx)
        
        # the open ice is drawn with light horizontal strokes so skaters stand out
        rink = solid & ~skaters & (self.R >= ICE_TOP + 2)
        idx = np.where(rink, np.where(self.noise > 0.6, RAMP.index("="), RAMP.index("-")), idx)
        idx = np.where(force >= 0, force, idx)
        bright = np.where(rink, 1.6, 1.3)[..., None]
        disp = np.where(solid[..., None], np.clip(color * bright, 0, 1),
                        color / np.maximum(mx, 1e-4)[..., None] * np.clip(mx * 1.6, 0, 1)[..., None])
        return idx, disp


# rendering
def pick_font():
    # Largest monospace font that fits the whole grid on screen
    info = pygame.display.Info()
    max_w, max_h = info.current_w * 0.92, info.current_h * 0.85
    for size in range(18, 5, -1):
        font = pygame.font.SysFont("menlo,dejavusansmono,consolas,couriernew,monospace", size, bold=True)
        cw, ch = font.size("@")
        if COLS * cw <= max_w and ROWS * ch <= max_h:
            break
    return font, cw, ch


def make_atlas(font, cw, ch):
    atlas = np.zeros((len(GLYPHS), ch, cw), np.float32)
    for i, g in enumerate(GLYPHS):
        cell = pygame.Surface((cw, ch))
        cell.blit(font.render(g, True, (255, 255, 255)), (0, 0))
        atlas[i] = pygame.surfarray.array3d(cell)[:, :, 0].T / 255
    return atlas


def to_pixels(atlas, idx, disp):
    ch, cw = atlas.shape[1:]
    img = atlas[idx][..., None] * disp[:, :, None, None, :]        # (R, C, ch, cw, 3)
    img = img.transpose(0, 2, 1, 3, 4).reshape(ROWS * ch, COLS * cw, 3)
    return (img * 255).astype(np.uint8)


def main():
    pygame.init()
    font, cw, ch = pick_font()
    screen = pygame.display.set_mode((COLS * cw, ROWS * ch))
    pygame.display.set_caption("Winter Night")
    atlas = make_atlas(font, cw, ch)
    scene = Scene(aspect=ch / cw)
    clock = pygame.time.Clock()
    start = pygame.time.get_ticks()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                return
        t = (pygame.time.get_ticks() - start) / 1000
        idx, disp = scene.frame(t)
        pygame.surfarray.blit_array(screen, to_pixels(atlas, idx, disp).transpose(1, 0, 2))
        pygame.display.flip()
        clock.tick(FPS)


if __name__ == "__main__":
    main()
