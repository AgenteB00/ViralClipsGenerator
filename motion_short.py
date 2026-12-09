"""
Motion Short: genera videos verticales animados (1080x1920) estilo "explicativo
motivacional": fondo oscuro, foco de luz, figura de palitos brillante,
tipografía cinética blanca/roja con efecto neón, anillos de progreso y
cuadrículas de personas.

Uso por línea de comandos:
    python motion_short.py                       -> genera el video de ejemplo
    python motion_short.py guion.json -o out.mp4 -> genera desde un guion
    python motion_short.py guion.json --preview  -> solo imágenes de muestra

Formato del guion: ver ejemplos/guion_ejemplo.json. Marcado del texto:
    *palabra*  -> palabra en color de acento con brillo
    ~palabra~  -> palabra tachada (la tachadura aparece animada)
    \\n         -> salto de línea
"""
import os, sys, json, math, random, shutil, subprocess, tempfile, wave
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

W, H = 1080, 1920
FLOOR = 1500
WHITE = (255, 255, 255)

# ----------------------------------------------------------------- utilidades

def clamp(v, a=0.0, b=1.0): return a if v < a else b if v > b else v
def lerp(a, b, p): return a + (b - a) * p
def ease_out(p): p = clamp(p); return 1 - (1 - p) ** 3
def ease_in_out(p): p = clamp(p); return 3 * p * p - 2 * p * p * p
def ease_back(p):
    p = clamp(p); c = 1.70158
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2

def hex_rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def scale_rgb(c, k): return tuple(int(clamp(v * k, 0, 255)) for v in c[:3])

FONT_CANDIDATES = [
    "Montserrat-ExtraBold.ttf", "Montserrat-Black.ttf",
    r"C:\Windows\Fonts\Montserrat-ExtraBold.ttf",
    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Montserrat-ExtraBold.ttf"),
    r"C:\Windows\Fonts\seguibl.ttf",   # Segoe UI Black
    r"C:\Windows\Fonts\ariblk.ttf",    # Arial Black
    r"C:\Windows\Fonts\arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
]
_font_override = None

def set_font(path):
    global _font_override
    _font_override = path; font.cache_clear()

@lru_cache(maxsize=256)
def font(size):
    size = max(6, int(size))
    for p in ([_font_override] if _font_override else []) + FONT_CANDIDATES:
        try: return ImageFont.truetype(p, size)
        except Exception: pass
    return ImageFont.load_default(size)

def ffmpeg_path():
    p = shutil.which("ffmpeg")
    if p: return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

# ------------------------------------------------------------------- lienzo

class Frame:
    """Capa nítida (RGBA) + capa de brillo (RGB, se desenfoca al componer)."""
    def __init__(self, accent):
        self.accent = accent
        self.sharp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.glow = Image.new("RGB", (W, H), (0, 0, 0))
        self.ds = ImageDraw.Draw(self.sharp)
        self.dg = ImageDraw.Draw(self.glow)

    def line(self, pts, color=WHITE, width=12, alpha=1.0, glow=0.8):
        if alpha <= 0: return
        c = tuple(color[:3]) + (int(255 * alpha),)
        self.ds.line(pts, fill=c, width=width, joint="curve")
        r = width / 2
        for x, y in (pts[0], pts[-1]):
            self.ds.ellipse((x - r, y - r, x + r, y + r), fill=c)
        if glow: self.dg.line(pts, fill=scale_rgb(color, alpha * glow), width=width + 6)

    def circle(self, x, y, r, color=WHITE, alpha=1.0, glow=0.8, outline=None, width=0):
        if alpha <= 0: return
        c = tuple(color[:3]) + (int(255 * alpha),)
        box = (x - r, y - r, x + r, y + r)
        if outline: self.ds.ellipse(box, outline=c, width=width)
        else: self.ds.ellipse(box, fill=c)
        if glow:
            g = scale_rgb(color, alpha * glow)
            if outline: self.dg.ellipse(box, outline=g, width=width + 6)
            else: self.dg.ellipse(box, fill=g)

    def text(self, x, y, s, size, color=WHITE, alpha=1.0, glow=0.35, anchor="mm"):
        if alpha <= 0: return
        f = font(size)
        self.ds.text((x, y), s, font=f, fill=tuple(color[:3]) + (int(255 * alpha),), anchor=anchor)
        if glow: self.dg.text((x, y), s, font=f, fill=scale_rgb(color, alpha * glow), anchor=anchor)

    def compose(self, bg, bloom=1.45):
        small = self.glow.reduce(4)
        g1 = small.filter(ImageFilter.GaussianBlur(5))
        g2 = small.reduce(2).filter(ImageFilter.GaussianBlur(9)).resize(small.size, Image.BILINEAR)
        g = ImageChops.add(g1, g2)
        lut = [min(255, int(v * bloom)) for v in range(256)] * 3
        g = g.point(lut).resize((W, H), Image.BILINEAR)
        out = ImageChops.screen(bg, g).convert("RGBA")
        out.alpha_composite(self.sharp)
        return out.convert("RGB")

# ---------------------------------------------------------------- fondos

@lru_cache(maxsize=32)
def background(mood, spot, spot_x, accent):
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W].astype("float32")
    base = np.zeros((H, W, 3), "float32")
    base += np.array([10, 10, 13], "float32")
    if mood == "red":
        d = np.sqrt(((xx - W * .55) / (W * .9)) ** 2 + ((yy - H * .55) / (H * .55)) ** 2)
        k = np.clip(1 - d, 0, 1) ** 1.6
        base += k[..., None] * (np.array(accent, "float32") * 0.42)
    # viñeta
    d = np.sqrt(((xx - W / 2) / (W * .75)) ** 2 + ((yy - H / 2) / (H * .62)) ** 2)
    base *= np.clip(1.15 - d * 0.55, 0.35, 1)[..., None]
    img = Image.fromarray(np.clip(base, 0, 255).astype("uint8"), "RGB")
    if spot:
        layer = Image.new("L", (W, H), 0); d = ImageDraw.Draw(layer)
        d.polygon([(spot_x - 70, -20), (spot_x + 70, -20), (spot_x + 360, FLOOR), (spot_x - 360, FLOOR)], fill=34)
        d.ellipse((spot_x - 380, FLOOR - 50, spot_x + 380, FLOOR + 60), fill=40)
        layer = layer.filter(ImageFilter.GaussianBlur(30))
        img = ImageChops.add(img, Image.merge("RGB", (layer, layer, layer)))
    # línea de suelo con brillo
    fl = Image.new("L", (W, H), 0); ImageDraw.Draw(fl).line((0, FLOOR, W, FLOOR), fill=230, width=4)
    flb = fl.filter(ImageFilter.GaussianBlur(6))
    img = ImageChops.add(img, Image.merge("RGB", (flb, flb, flb)))
    img = ImageChops.lighter(img, Image.merge("RGB", (fl, fl, fl)))
    return img

def dust(fr, t, seed, n=38):
    rnd = random.Random(seed)
    for _ in range(n):
        x0, y0 = rnd.uniform(0, W), rnd.uniform(0, FLOOR)
        vx, vy, ph = rnd.uniform(-6, 6), rnd.uniform(-14, -4), rnd.uniform(0, 6.28)
        r = rnd.choice((1.5, 2, 2.5, 3))
        a = 0.25 + 0.25 * math.sin(t * 1.3 + ph)
        x, y = (x0 + vx * t) % W, (y0 + vy * t) % FLOOR
        fr.ds.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(255 * a)))

# ------------------------------------------------------------------- texto

def parse_markup(text):
    lines, acc, strike = [], False, False
    for raw in str(text).split("\n"):
        words = []
        for w in raw.split():
            core = w.lstrip("*~")
            if "*" in w[:len(w) - len(core)]: acc = True
            if "~" in w[:len(w) - len(core)]: strike = True
            tail = core[len(core.rstrip("*~")):]
            words.append({"text": w.replace("*", "").replace("~", ""), "acc": acc, "strike": strike})
            if "*" in tail: acc = False
            if "~" in tail: strike = False
        lines.append(words)
    return lines

def layout(text, size, x, y, width, align):
    f = font(size); sp = f.getlength(" "); lh = size * 1.12
    out, cy = [], y
    for words in parse_markup(text):
        rows, cur, cw = [], [], 0
        for w in words:
            wl = f.getlength(w["text"])
            if cur and cw + sp + wl > width: rows.append((cur, cw)); cur, cw = [], 0
            cw += (sp if cur else 0) + wl; cur.append((w, wl))
        if cur or not words: rows.append((cur, cw))
        for row, rw in rows:
            cx = x - rw / 2 if align == "center" else x
            for w, wl in row:
                out.append(dict(w, x=cx, y=cy, w=wl, h=lh)); cx += wl + sp
            cy += lh
    return out

def el_text(fr, e, t, sc):
    size = e.get("size", 96); align = e.get("align", "center")
    x = e.get("x", W / 2 if align == "center" else 90)
    width = e.get("width", W - 160)
    words = layout(e["text"], size, x, e.get("y", 260), width, align)
    style, stagger, at = e.get("style", "pop"), e.get("stagger", 0.12), e.get("at", 0)
    color = hex_rgb(e["color"]) if "color" in e else WHITE
    out_a = 1.0
    if "out" in e: out_a = 1 - clamp((t - e["out"]) / 0.25)
    for i, w in enumerate(words):
        wt = at + i * stagger; p = (t - wt) / (0.3 if style == "pop" else 0.12)
        if p <= 0: continue
        a = clamp(p * 2.2) * out_a; s = size; dy = 0
        if style == "pop": s = size * lerp(1.45, 1.0, ease_back(p))
        elif style == "slide": dy = 40 * (1 - ease_out(p))
        col = sc["accent"] if w["acc"] else color
        cx, cy = w["x"] + w["w"] / 2, w["y"] + w["h"] / 2 + dy
        fr.text(cx, cy, w["text"], s, col, a, glow=0.6 if w["acc"] else e.get("glow", 0.25))
        if w["strike"]:
            sp = clamp((t - (wt + e.get("strike_delay", 0.6))) / 0.25)
            if sp > 0:
                x0 = w["x"] - 8
                fr.line([(x0, cy), (x0 + (w["w"] + 16) * ease_out(sp), cy)], sc["accent"], max(6, size // 11), out_a, 0.9)

def text_events(e):
    words = layout(e["text"], e.get("size", 96), 0, 0, e.get("width", W - 160), "left")
    at, st = e.get("at", 0), e.get("stagger", 0.12)
    return [(at + i * st, "hit" if w["acc"] else "tick") for i, w in enumerate(words)
            if w["acc"] or i == 0]

# ----------------------------------------------------------- figura humana

def limb(p, length, ang, facing):
    return (p[0] + math.sin(ang) * length * facing, p[1] + math.cos(ang) * length)

def figure_pose(x, pose, ph, facing, s=1.0, floor=FLOOR):
    """Devuelve segmentos [(p1,p2),...] y cabeza (x,y,r)."""
    d = math.radians; lean = 0; head_drop = 0
    th = [d(0), d(0)]; sh = [d(0), d(0)]; ua = [d(8), d(-8)]; fa = [d(4), d(-4)]
    hip_y = floor - 156 * s
    if pose == "walk":
        sw = math.sin(ph)
        th = [d(28) * sw, -d(28) * sw]
        sh = [th[0] - d(30) * max(0, -sw), th[1] - d(30) * max(0, sw)]
        ua = [-d(24) * sw, d(24) * sw]; fa = [ua[0] + d(20), ua[1] + d(20)]
        hip_y -= abs(math.cos(ph)) * 6 * s
    elif pose == "point":
        ua = [d(84), d(-6)]; fa = [d(90), d(-2)]
    elif pose == "reach":
        ua = [d(70), d(10)]; fa = [d(95), d(20)]
    elif pose == "slump":
        lean = 26 * s; head_drop = 14 * s; ua = [d(14), d(4)]; fa = [d(10), d(2)]
        th = [d(4), d(-4)]
    elif pose == "cheer":
        ua = [d(160), d(-160)]; fa = [d(170), d(-170)]
    hip = (x, hip_y)
    neck = (x + lean * facing, hip_y - 118 * s)
    shoulder = (neck[0], neck[1] + 12 * s)
    head = (neck[0] + lean * 0.5 * facing, neck[1] - 38 * s + head_drop, 30 * s)
    segs = [(hip, neck)]
    hands = []
    for i in (0, 1):
        k = limb(hip, 80 * s, th[i], facing); f = limb(k, 78 * s, sh[i], facing)
        segs += [(hip, k), (k, f)]
        e = limb(shoulder, 62 * s, ua[i], facing); h = limb(e, 56 * s, fa[i], facing)
        segs += [(shoulder, e), (e, h)]; hands.append(h)
    return segs, head, hands

def el_figure(fr, e, t, sc):
    at = e.get("at", 0)
    if t < at: return
    lt = t - at; x = e.get("x", 540); facing = e.get("facing", 1)
    pose = e.get("pose", "stand"); s = e.get("scale", 1.0)
    alpha = clamp(lt / 0.25) if e.get("fade_in", True) else 1
    if "to" in e:
        dur = e.get("walk_dur", 2.0); p = clamp(lt / dur)
        x = lerp(x, e["to"], ease_in_out(p) if e.get("ease", True) else p)
        if p < 1: pose = "walk"
        else: pose = e.get("end_pose", "stand")
        facing = 1 if e["to"] >= e.get("x", 540) else -1
    elif "end_pose" in e and lt > e.get("pose_at", 1.0):
        pose = e["end_pose"]
    ph = lt * 7.5
    breathe = math.sin(lt * 2.2) * 2 * s if pose != "walk" else 0
    segs, (hx, hy, hr), hands = figure_pose(x, pose, ph, facing, s, e.get("floor", FLOOR))
    for a, b in segs:
        fr.line([(a[0], a[1] + breathe * 0.5), (b[0], b[1] + breathe * 0.5)], WHITE, int(15 * s), alpha, 0.55)
    fr.circle(hx, hy + breathe, hr, WHITE, alpha, 0.6)
    if e.get("orb"):
        hx2, hy2 = hands[0]
        el_orb(fr, {"x": hx2 + 14 * facing, "y": hy2, "r": e.get("orb_r", 16), "at": at + e.get("orb_at", 0.3)}, t, sc)

def el_orb(fr, e, t, sc):
    lt = t - e.get("at", 0)
    if lt < 0: return
    grow = ease_back(clamp(lt / 0.4)); r = e.get("r", 18) * grow * (1 + 0.12 * math.sin(lt * 9))
    x, y = e["x"], e["y"]; acc = sc["accent"]
    fr.dg.ellipse((x - r * 3.2, y - r * 3.2, x + r * 3.2, y + r * 3.2), fill=scale_rgb(acc, 0.3))
    fr.circle(x, y, r, acc, 1.0, 1.0)
    fr.circle(x, y, r * 0.45, (255, 220, 225), 1.0, 0)
    if e.get("rings", True):
        rr = 60 + (lt * 90) % 140
        fr.circle(x, y, rr, acc, clamp(1 - (rr - 60) / 140) * 0.7, 0.6, outline=True, width=3)

# ----------------------------------------------------------------- anillo

def el_ring(fr, e, t, sc):
    at = e.get("at", 0); lt = t - at
    if lt < 0: return
    cx, cy, r = e.get("cx", 700), e.get("cy", 1120), e.get("r", 230)
    acc = sc["accent"]; dur = e.get("dur", 1.2)
    p0, p1 = e.get("from", 0.0), e.get("to", 0.85)
    prog = lerp(p0, p1, ease_out(lt / dur))
    alpha = clamp(lt / 0.2)
    # disco interior rojizo
    fr.dg.ellipse((cx - r * .9, cy - r * .9, cx + r * .9, cy + r * .9), fill=scale_rgb(acc, 0.14 * alpha))
    start = -90 + e.get("rotate", 25) * lt
    box = (cx - r, cy - r, cx + r, cy + r); wdt = e.get("width", 18)
    if prog > 0.002:
        end = start + 360 * prog
        fr.ds.arc(box, start, end, fill=(255, 255, 255, int(255 * alpha)), width=wdt)
        fr.dg.arc(box, start, end, fill=scale_rgb(WHITE, 0.5 * alpha), width=wdt + 6)
        for ang in (start, end):
            a = math.radians(ang); rr = r - wdt / 2
            fr.circle(cx + math.cos(a) * rr, cy + math.sin(a) * rr, wdt / 2, WHITE, alpha, 0)
    for i in range(e.get("dots", 5)):
        a = math.radians(i * 360 / max(1, e.get("dots", 5)) + lt * e.get("dot_speed", 60))
        rr = r - wdt / 2
        fr.circle(cx + math.cos(a) * rr, cy + math.sin(a) * rr, 7, acc, alpha, 1.0)
    if e.get("stand", True):
        sx = cx + r * 0.55
        fr.line([(sx, cy + r * 0.83), (sx, FLOOR)], WHITE, 4, alpha * 0.8, 0.3)
        fr.line([(cx - r * 0.25, cy + r * 0.97), (cx - r * 0.25, FLOOR)], WHITE, 4, alpha * 0.8, 0.3)
    if "label" in e or "count_from" in e:
        if "count_from" in e:
            cp = ease_in_out((lt - e.get("count_at", 0.5)) / e.get("count_dur", 1.5))
            v = lerp(e["count_from"], e["count_to"], cp)
            num = f"{v:.{e.get('decimals', 0)}f}".replace(".", e.get("decimal_sep", ","))
            lab = e.get("prefix", "") + num + e.get("suffix", "")
        else: lab = e["label"]
        fr.text(cx, cy, lab, e.get("label_size", 104), WHITE, alpha, 0.4)

# ---------------------------------------------------------------- cuadrícula

def mini_figure(fr, x, y, s, color, alpha, glow):
    segs, (hx, hy, hr), _ = figure_pose(x, "stand", 0, 1, s, y)
    for a, b in segs: fr.line([a, b], color, max(4, int(15 * s)), alpha, glow)
    fr.circle(hx, hy, hr, color, alpha, glow)

def el_grid(fr, e, t, sc):
    at = e.get("at", 0); lt = t - at
    if lt < 0: return
    rows, cols = e.get("rows", 4), e.get("cols", 5)
    x0, y0, w, h = e.get("x", 170), e.get("y", 700), e.get("w", 740), e.get("h", 700)
    s = e.get("scale", 0.42); n = rows * cols
    mark = int(round(n * e.get("fraction", 0.5))); mark_at = e.get("mark_at", 1.5)
    mode = e.get("mode", "light")  # light: se encienden en acento | dim: se apagan
    order = list(range(n)); random.Random(e.get("seed", 3)).shuffle(order)
    marked = set(order[:mark])
    for i in range(n):
        r, c = divmod(i, cols)
        x = x0 + (c + 0.5) * w / cols; y = y0 + (r + 1) * h / rows
        p = clamp((lt - i * e.get("stagger", 0.03)) / 0.25)
        if p <= 0: continue
        color, alpha, glow = WHITE, ease_out(p), 0.5
        if i in marked:
            k = clamp((lt - mark_at - order.index(i) * 0.04) / 0.3)
            if mode == "light": color = tuple(int(lerp(255, v, k)) for v in sc["accent"]); glow = 0.5 + 0.5 * k
            else: alpha *= lerp(1, 0.15, k); glow *= 1 - k
        mini_figure(fr, x, y - 8 * (1 - ease_back(p)), s, color, alpha, glow)
        fr.ds.line((x - 30, y, x + 30, y), fill=(255, 255, 255, int(70 * alpha)), width=2)

# ----------------------------------------------------------------- objetos

def el_prop(fr, e, t, sc):
    at = e.get("at", 0); lt = t - at
    if lt < 0: return
    a = clamp(lt / 0.3); x = e.get("x", 760); kind = e.get("kind", "desk"); acc = sc["accent"]
    L = lambda pts, w=6, g=0.5, col=WHITE: fr.line(pts, col, w, a, g)
    if kind == "desk":
        L([(x - 110, FLOOR - 120), (x + 110, FLOOR - 120)], 7)
        L([(x - 95, FLOOR - 120), (x - 95, FLOOR)]); L([(x + 95, FLOOR - 120), (x + 95, FLOOR)])
        open_ = e.get("open", False) or lt > e.get("open_at", 99)
        if open_:
            fr.ds.polygon([(x - 62, FLOOR - 160), (x, FLOOR - 152), (x, FLOOR - 124), (x - 62, FLOOR - 128)], outline=(255, 255, 255, int(255 * a)), fill=(30, 30, 34, int(255 * a)), width=5)
            fr.ds.polygon([(x + 62, FLOOR - 160), (x, FLOOR - 152), (x, FLOOR - 124), (x + 62, FLOOR - 128)], outline=(255, 255, 255, int(255 * a)), fill=(30, 30, 34, int(255 * a)), width=5)
        else:
            fr.ds.rectangle((x - 55, FLOOR - 146, x + 55, FLOOR - 124), outline=(255, 255, 255, int(255 * a)), fill=(40, 40, 44, int(255 * a)), width=5)
    elif kind == "door":
        dw, dh = 150, 320; op = clamp((lt - e.get("open_at", 99)) / 0.4) if "open_at" in e else (1 if e.get("open") else 0)
        if op > 0:
            fr.ds.rectangle((x - dw / 2, FLOOR - dh, x + dw / 2, FLOOR), fill=(245, 240, 230, int(255 * a * op)))
            fr.dg.rectangle((x - dw / 2, FLOOR - dh, x + dw / 2, FLOOR), fill=scale_rgb(WHITE, 0.6 * op))
            fr.ds.polygon([(x - dw / 2, FLOOR), (x + dw / 2, FLOOR), (x + dw * 1.3, FLOOR + 120), (x - dw * 1.3, FLOOR + 120)], fill=(255, 255, 255, int(40 * op)))
        fr.ds.rectangle((x - dw / 2, FLOOR - dh, x + dw / 2, FLOOR), outline=(255, 255, 255, int(255 * a)), width=7)
        fr.circle(x + dw / 2 - 22, FLOOR - dh / 2, 6, WHITE, a, 0)
    elif kind == "sofa":
        L([(x - 140, FLOOR - 70), (x + 140, FLOOR - 70)]); L([(x - 140, FLOOR - 70), (x - 140, FLOOR - 170)])
        L([(x - 140, FLOOR - 170), (x + 140, FLOOR - 170)]); L([(x + 140, FLOOR - 170), (x + 140, FLOOR - 70)])
        L([(x - 170, FLOOR - 120), (x - 170, FLOOR - 20)]); L([(x + 170, FLOOR - 120), (x + 170, FLOOR - 20)])
        L([(x - 170, FLOOR - 20), (x + 170, FLOOR - 20)]); L([(x - 150, FLOOR - 20), (x - 150, FLOOR)]); L([(x + 150, FLOOR - 20), (x + 150, FLOOR)])
    elif kind == "calendar":
        y = e.get("y", 1080); bob = math.sin(lt * 3) * 6
        fr.ds.rounded_rectangle((x - 80, y - 80 + bob, x + 80, y + 80 + bob), 14, fill=(255, 255, 255, int(255 * a)))
        fr.ds.rounded_rectangle((x - 80, y - 80 + bob, x + 80, y - 30 + bob), 14, fill=acc + (int(255 * a),))
        fr.dg.rounded_rectangle((x - 80, y - 80 + bob, x + 80, y + 80 + bob), 14, fill=scale_rgb(acc, 0.5 * a))
        fr.ds.text((x, y + 25 + bob), e.get("label", "LUN"), font=font(58), fill=acc + (int(255 * a),), anchor="mm")
    elif kind == "finish":
        sq = 22
        for i in range(10):
            for j in range(2):
                if (i + j) % 2 == 0:
                    fr.ds.rectangle((x - 110 + i * sq, FLOOR + 6 + j * sq, x - 110 + (i + 1) * sq, FLOOR + 6 + (j + 1) * sq), fill=(255, 255, 255, int(255 * a)))
        fr.text(x, FLOOR - 30, e.get("label", "META"), 34, WHITE, a, 0.3)
    elif kind == "phone":
        y = e.get("y", FLOOR - 260)
        fr.ds.rounded_rectangle((x - 60, y - 110, x + 60, y + 110), 18, outline=(255, 255, 255, int(255 * a)), width=7)
        glow = 0.6 + 0.4 * math.sin(lt * 6)
        fr.dg.rounded_rectangle((x - 50, y - 98, x + 50, y + 98), 12, fill=scale_rgb(acc, glow * a))
        for k in range(4):
            yy = y - 70 + ((k * 45 + lt * 160) % 170)
            fr.ds.rectangle((x - 38, yy, x + 38, yy + 22), fill=acc + (int(170 * a),))

ELEMENTS = {"text": el_text, "figure": el_figure, "ring": el_ring, "grid": el_grid,
            "prop": el_prop, "orb": el_orb}

# ------------------------------------------------------------------- audio

SR = 44100

def read_wav(path):
    import numpy as np
    with wave.open(path, "rb") as w:
        ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    dt = {1: "u1", 2: "<i2", 4: "<i4"}[sw]
    a = np.frombuffer(raw, dt).astype("float32")
    if sw == 1: a = (a - 128) / 128
    else: a /= float(2 ** (8 * sw - 1))
    a = a.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * SR / sr)), np.arange(len(a)), a).astype("float32")
    return a

def tts(text, path, log=print):
    """Voz automática: Windows (System.Speech, sin instalar nada) o espeak-ng."""
    try:
        if os.name == "nt":
            ps = ("Add-Type -AssemblyName System.Speech;"
                  "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                  "foreach($v in $s.GetInstalledVoices()){if($v.VoiceInfo.Culture.Name -like $env:VCG_LANG+'*'){$s.SelectVoice($v.VoiceInfo.Name);break}};"
                  "$s.Rate=[int]$env:VCG_RATE;$s.SetOutputToWaveFile($env:VCG_OUT);$s.Speak($env:VCG_TEXT);$s.Dispose()")
            env = dict(os.environ, VCG_TEXT=text, VCG_OUT=path, VCG_LANG="es", VCG_RATE="1")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)
        else:
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            if not exe: return None
            subprocess.run([exe, "-v", "es", "-s", "165", "-w", path, text], check=True, timeout=120)
        return read_wav(path) if os.path.exists(path) else None
    except Exception as ex:
        log(f"Voz no disponible ({ex}); se continúa sin voz.")
        return None

def synth_music(total, events, voice_mask=None):
    """Pista ambiental original: pad oscuro + latido + golpes/whoosh en eventos."""
    import numpy as np
    n = int(total * SR) + 1; t = np.arange(n) / SR
    out = np.zeros(n, "float32")
    chords = [(110.0, 130.81, 164.81), (87.31, 130.81, 174.61), (98.0, 123.47, 146.83), (82.41, 123.47, 164.81)]
    seg = 4.0
    for k in range(int(total / seg) + 1):
        a, b = int(k * seg * SR), min(n, int((k + 1) * seg * SR) + SR)
        if a >= n: break
        tt = t[a:b] - k * seg
        env = np.clip(tt / 0.8, 0, 1) * np.clip((seg + 1 - tt) / 1.0, 0, 1)
        for f in chords[k % 4]:
            out[a:b] += (np.sin(2 * np.pi * f * tt) * 0.5 + np.sin(2 * np.pi * f * 2.003 * tt) * 0.12) * env * 0.06
    beat = 60 / 72
    for bt in np.arange(0, total, beat):
        for off, amp in ((0, 1.0), (0.18, 0.6)):
            s = int((bt + off) * SR); m = min(n - s, int(0.35 * SR))
            if m <= 0: continue
            tt = np.arange(m) / SR
            out[s:s + m] += np.sin(2 * np.pi * (48 + 30 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 11) * 0.28 * amp
    rng = np.random.default_rng(7)
    for et, kind in events:
        s = int(et * SR)
        if s >= n: continue
        if kind == "whoosh":
            m = min(n - s, int(0.45 * SR)); tt = np.arange(m) / SR
            noise = np.convolve(rng.standard_normal(m), np.ones(24) / 24, "same")
            out[s:s + m] += noise * np.sin(np.pi * tt / tt[-1]) ** 2 * 0.5
        elif kind == "hit":
            m = min(n - s, int(0.6 * SR)); tt = np.arange(m) / SR
            out[s:s + m] += (np.sin(2 * np.pi * 70 * tt) * np.exp(-tt * 7) * 0.45 +
                             rng.standard_normal(m) * np.exp(-tt * 40) * 0.12)
        else:
            m = min(n - s, int(0.08 * SR)); tt = np.arange(m) / SR
            out[s:s + m] += np.sin(2 * np.pi * 1800 * tt) * np.exp(-tt * 60) * 0.06
    if voice_mask is not None: out *= 1 - 0.55 * voice_mask[:n]
    fade = min(n, SR); out[-fade:] *= np.linspace(1, 0, fade)
    return out

def write_wav(path, a):
    import numpy as np
    a = np.clip(a, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((a * 32767).astype("<i2").tobytes())

# ----------------------------------------------------------------- render

def scene_events(sc, t0):
    ev = [(t0, "whoosh")]
    for e in sc.get("elements", []):
        if e.get("type") == "text": ev += [(t0 + a, k) for a, k in text_events(e)]
        elif e.get("type") in ("ring", "orb"): ev.append((t0 + e.get("at", 0), "hit"))
    return ev

def render_frame(sc, t, accent, idx):
    scd = {"accent": accent}
    bg = background(sc.get("mood", "dark"), bool(sc.get("spotlight", False)), sc.get("spot_x", 540), accent)
    fr = Frame(accent)
    dust(fr, t + idx * 10, idx)
    for e in sc.get("elements", []):
        fn = ELEMENTS.get(e.get("type"))
        if fn: fn(fr, e, t, scd)
    img = fr.compose(bg)
    z = 1 + sc.get("zoom", 0.035) * ease_in_out(t / max(sc["dur"], 0.1))
    if z > 1.001:
        cw, ch = W / z, H / z; ox, oy = (W - cw) / 2, (H - ch) * 0.45
        img = img.resize((W, H), Image.BILINEAR, box=(ox, oy, ox + cw, oy + ch))
    fade = clamp(t / 0.18)
    if fade < 1: img = Image.blend(Image.new("RGB", (W, H)), img, fade)
    return img

def build(script, output, log=print, preview=False, voice=None, progress=None):
    if isinstance(script, str):
        with open(script, encoding="utf-8") as f: script = json.load(f)
    fps = int(script.get("fps", 30)); accent = hex_rgb(script.get("accent", "#ff2d55"))
    if script.get("font"): set_font(script["font"])
    scenes = [dict(s) for s in script["scenes"]]
    use_voice = script.get("voice", False) if voice is None else voice
    tmp = tempfile.mkdtemp(prefix="motion_")
    voices = [None] * len(scenes)
    if use_voice and not preview:
        log("Generando voz...")
        for i, sc in enumerate(scenes):
            if sc.get("say"):
                v = tts(sc["say"], os.path.join(tmp, f"v{i}.wav"), log)
                if v is None: break
                voices[i] = v
                sc["dur"] = max(sc.get("dur", 3), len(v) / SR + 0.45)
    for sc in scenes: sc.setdefault("dur", 3.0)
    if preview:
        base = os.path.splitext(output)[0]; paths = []
        for i, sc in enumerate(scenes):
            p = f"{base}_escena{i + 1:02}.png"
            render_frame(sc, sc["dur"] * 0.8, accent, i).save(p); paths.append(p)
            log(f"Vista previa {i + 1}/{len(scenes)}: {p}")
        return paths
    total = sum(s["dur"] for s in scenes)
    # audio
    import numpy as np
    events, t0 = [], 0.0
    vtrack = np.zeros(int(total * SR) + 1, "float32"); vmask = np.zeros_like(vtrack)
    for i, sc in enumerate(scenes):
        events += scene_events(sc, t0)
        if voices[i] is not None:
            s = int((t0 + 0.15) * SR); v = voices[i][: len(vtrack) - s]
            vtrack[s:s + len(v)] += v * 0.95; vmask[s:s + len(v)] = 1
        t0 += sc["dur"]
    vmask = np.convolve(vmask, np.ones(SR // 5) / (SR // 5), "same")
    mix = synth_music(total, events, vmask) * script.get("music_volume", 1.0) + vtrack
    if script.get("audio"):
        ext = read_wav(script["audio"]) if script["audio"].lower().endswith(".wav") else None
        if ext is not None: mix[: len(ext)] += ext[: len(mix)]
    mix /= max(1.0, float(np.abs(mix).max()) / 0.95)
    wav = os.path.join(tmp, "audio.wav"); write_wav(wav, mix)
    audio_in = ["-i", wav]
    if script.get("audio") and not script["audio"].lower().endswith(".wav"):
        audio_in = ["-i", script["audio"]]  # pista externa tal cual
    cmd = [ffmpeg_path(), "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", *audio_in, "-map", "0:v", "-map", "1:a", "-shortest",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", output]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    frames = int(round(total * fps)); done = 0
    try:
        for i, sc in enumerate(scenes):
            for k in range(int(round(sc["dur"] * fps))):
                proc.stdin.write(render_frame(sc, k / fps, accent, i).tobytes()); done += 1
                if done % fps == 0:
                    msg = f"Renderizando animación... {100 * done // max(frames, 1)}%"
                    (progress or log)(msg)
        proc.stdin.close()
    except BrokenPipeError: pass
    err = proc.stderr.read().decode(errors="replace"); proc.wait()
    shutil.rmtree(tmp, ignore_errors=True)
    if proc.returncode: raise RuntimeError("FFmpeg falló:\n" + err[-1200:])
    log(f"Animación lista: {output} ({total:.1f}s)")
    return output

# --------------------------------------------------------------- ejemplo

EXAMPLE = {
    "title": "El 1% que nadie ve",
    "fps": 30, "accent": "#ff2d55", "voice": False,
    "scenes": [
        {"dur": 4.2, "zoom": 0.02, "say": "Lo difícil no es saber qué hacer. Lo difícil es hacerlo hoy.",
         "elements": [{"type": "text", "style": "type", "align": "left", "x": 90, "y": 300, "size": 104, "width": 900,
                       "stagger": 0.17, "text": "Lo difícil no es saber qué hacer.\nLo difícil es *hacerlo hoy.*"}]},
        {"dur": 3.8, "spotlight": True, "say": "Mañana empiezo. Dices. Otra vez.",
         "elements": [{"type": "prop", "kind": "desk", "x": 760, "at": 0.2, "open_at": 2.4},
                      {"type": "figure", "x": 200, "to": 560, "walk_dur": 2.0, "end_pose": "reach"},
                      {"type": "text", "y": 240, "size": 120, "text": "~MAÑANA.~", "strike_delay": 1.0},
                      {"type": "text", "y": 380, "size": 150, "at": 1.6, "text": "*HOY.*"}]},
        {"dur": 3.8, "spotlight": True, "spot_x": 460, "say": "Esperas a tener ganas. Pero las ganas llegan después de empezar.",
         "elements": [{"type": "prop", "kind": "phone", "x": 720, "y": 1180, "at": 0.3},
                      {"type": "figure", "x": 430, "pose": "slump"},
                      {"type": "text", "y": 240, "size": 92, "text": "Esperas *ganas.*"},
                      {"type": "text", "y": 360, "size": 52, "at": 1.4, "stagger": 0.08, "glow": 0.15,
                       "text": "pero llegan después de empezar..."}]},
        {"dur": 4.8, "mood": "red", "say": "Mejorar un uno por ciento cada día, durante un año, es casi treinta y ocho veces mejor.",
         "elements": [{"type": "text", "y": 220, "size": 70, "stagger": 0.08, "text": "1% MEJOR CADA DÍA"},
                      {"type": "text", "y": 320, "size": 70, "at": 0.6, "stagger": 0.08, "text": "DURANTE *UN AÑO*"},
                      {"type": "ring", "cx": 680, "cy": 1120, "r": 240, "at": 0.3, "dur": 3.5, "to": 1.0,
                       "count_from": 1.0, "count_to": 37.78, "decimals": 2, "suffix": "x", "count_at": 0.6, "count_dur": 3.2},
                      {"type": "figure", "x": 270, "pose": "point", "at": 0.0}]},
        {"dur": 4.2, "mood": "red", "say": "Y un uno por ciento peor... te deja casi en cero.",
         "elements": [{"type": "text", "y": 220, "size": 70, "stagger": 0.08, "text": "1% PEOR CADA DÍA"},
                      {"type": "ring", "cx": 680, "cy": 1120, "r": 240, "from": 1.0, "to": 0.03, "dur": 3.2,
                       "count_from": 1.0, "count_to": 0.03, "decimals": 2, "suffix": "x", "count_at": 0.3, "count_dur": 3.0, "dots": 3},
                      {"type": "figure", "x": 270, "pose": "stand", "end_pose": "slump", "pose_at": 2.2, "fade_in": False},
                      {"type": "text", "y": 340, "size": 56, "at": 2.6, "stagger": 0.06, "glow": 0.15, "text": "(1,01³⁶⁵ ≈ 37,8 · 0,99³⁶⁵ ≈ 0,03)"}]},
        {"dur": 4.4, "say": "Nadie aplaude los días pequeños. Pero son los que suman.",
         "elements": [{"type": "text", "y": 230, "size": 92, "text": "NADIE VE LOS"},
                      {"type": "text", "y": 330, "size": 84, "at": 0.4, "text": "*DÍAS PEQUEÑOS.*"},
                      {"type": "grid", "rows": 4, "cols": 6, "x": 140, "y": 640, "w": 800, "h": 760, "at": 0.3,
                       "fraction": 0.6, "mark_at": 1.6, "mode": "light", "scale": 0.36}]},
        {"dur": 4.6, "spotlight": True, "say": "No necesitas un gran salto. Solo un paso. Hoy.",
         "elements": [{"type": "text", "y": 230, "size": 56, "stagger": 0.08, "text": "NO NECESITAS UN GRAN SALTO..."},
                      {"type": "text", "y": 340, "size": 100, "at": 1.4, "text": "SOLO *UN PASO.*"},
                      {"type": "prop", "kind": "finish", "x": 860, "at": 0.4},
                      {"type": "figure", "x": 330, "to": 520, "walk_dur": 1.4, "at": 0.8, "end_pose": "point", "orb": True, "orb_at": 1.5}]},
        {"dur": 3.4, "mood": "red", "zoom": 0.05, "say": "Empieza con dos minutos.",
         "elements": [{"type": "text", "y": 760, "size": 96, "text": "Empieza con"},
                      {"type": "text", "y": 880, "size": 112, "at": 0.4, "text": "*2 MINUTOS.*"},
                      {"type": "text", "y": 1080, "size": 46, "at": 1.4, "stagger": 0.06, "glow": 0.1,
                       "text": "Guárdalo para cuando lo necesites."},
                      {"type": "orb", "x": 540, "y": 1340, "r": 22, "at": 1.0}]},
    ],
}

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Genera animaciones verticales estilo motion short.")
    ap.add_argument("guion", nargs="?", help="archivo .json (si se omite, usa el ejemplo)")
    ap.add_argument("-o", "--output", default="animacion.mp4")
    ap.add_argument("--preview", action="store_true", help="solo guarda una imagen por escena")
    ap.add_argument("--voz", action="store_true", help="narrar el campo 'say' de cada escena")
    a = ap.parse_args(argv)
    build(a.guion or EXAMPLE, a.output, preview=a.preview, voice=True if a.voz else None,
          progress=lambda m: print("\r" + m, end="", flush=True))

if __name__ == "__main__":
    main()
