"""
"CUESTA ARRIBA" - animacion en estilo liso (vectorial) con sonido.

Cuatro emociones empujan camiones que bajan por una cuesta:
  PEREZA     - "cinco minutitos mas"... se duerme (y el camion tambien).
  ORGULLO    - empuja con una mano; se rompe el brazo (rayos X), sigue
               sin brazos, se rompe la pierna... y cae.
  ANSIEDAD   - tiembla, se lastima la rodilla, respira... y se transforma
               en CALMA.
  ESPERANZA  - la mas pequena; nadie apuesta por ella... y crece.
Final abierto: CALMA vs ESPERANZA. "¿QUIEN GANA? COMENTA 1 o 2".

Las lesiones son de dibujos animados (rayos X, "CRACK!", estrellitas,
vendas), sin sangre, para que las redes no limiten el video.

Uso:
    python cuesta_arriba.py                     # video completo
    python cuesta_arriba.py --fotograma 300     # guarda solo ese fotograma
Requiere: pycairo, numpy, ffmpeg.
"""

import argparse
import math
import os
import random
import subprocess
import tempfile
import wave

import cairo
import numpy as np

from carrera_8bits import bombo, caja, hihat, hz, onda, ruido

W, H, FPS, SR = 1080, 1920, 30, 44100
HEAD, PIE = 190, 110                    # cabecera y subtitulos
PW, PHH = 540, 810                      # panel
PANEL = {"PEREZA": (0, HEAD), "ORGULLO": (540, HEAD),
         "ANSIEDAD": (0, HEAD + PHH), "ESPERANZA": (540, HEAD + PHH)}
ORDEN = ["PEREZA", "ORGULLO", "ANSIEDAD", "ESPERANZA"]
PEND = 0.22
ANG = math.atan2(-PEND, 1)


def suelo(x):
    return 640 - PEND * x


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def mezcla(a, b, t):
    a, b = hexrgb(a) if isinstance(a, str) else a, hexrgb(b) if isinstance(b, str) else b
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def suave(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# --------------------------------------------------------------- personajes
TIPO = {
    "PEREZA": {"color": "#8FA6C4", "oscuro": "#56698A", "cielo": ("#141B3A", "#3B4C7A")},
    "ORGULLO": {"color": "#F2B134", "oscuro": "#A86F0E", "cielo": ("#3A1A2E", "#E07A3C")},
    "ANSIEDAD": {"color": "#9B6BD3", "oscuro": "#5E3A92", "cielo": ("#1E1430", "#5B3F7A")},
    "CALMA": {"color": "#3CC7B4", "oscuro": "#1E8073", "cielo": ("#13303A", "#3E8C93")},
    "ESPERANZA": {"color": "#7ED957", "oscuro": "#3F8F2A", "cielo": ("#102A2A", "#E0B860")},
}
CARGA = {"PEREZA": "LUNES", "ORGULLO": "CRÍTICAS", "ANSIEDAD": "¿Y SI...?",
         "ESPERANZA": "PROBLEMAS"}
COLOR_CAMION = {"PEREZA": "#4A5F8C", "ORGULLO": "#B23A2E", "ANSIEDAD": "#3E3550",
                "ESPERANZA": "#2E6E8E"}

# ------------------------------------------------------------- guion / tiempos
T_IMP = 20
FUERA = {"PEREZA": 95, "ORGULLO": 640}
RAYOS_X = [(300, "ANSIEDAD", "rodilla"), (375, "ORGULLO", "brazo"),
           (615, "ORGULLO", "pierna")]
DUR_RX = 16
TRANSF_ANS = (515, 535)                 # ANSIEDAD -> CALMA
CRECE = (720, 750)                      # ESPERANZA crece
F_NEGRO = 830
F_FIN = 935
PLANOS = [(30, 110, "PEREZA"), (150, 225, "ORGULLO"), (255, 330, "ANSIEDAD"),
          (360, 440, "ORGULLO"), (470, 560, "ANSIEDAD"), (590, 660, "ORGULLO"),
          (690, 770, "ESPERANZA")]
# Montaje final alternando cada vez mas rapido
_t, _k, _d = 770, 0, 14
while _t < F_NEGRO:
    PLANOS.append((_t, min(_t + _d, F_NEGRO), ("ANSIEDAD", "ESPERANZA")[_k % 2]))
    _t += _d
    _k += 1
    _d = max(5, _d - 2)

DIALOGOS = [
    (36, "PEREZA", "Cinco minutitos más..."),
    (82, "PEREZA", "Zzz..."),
    (155, "ORGULLO", "Con una mano me basta."),
    (200, "ESPERANZA", "Yo también puedo."),
    (205, "ORGULLO", "Tú no, pequeña."),
    (260, "ANSIEDAD", "¿Y si no puedo? ¿Y si...?"),
    (318, "ANSIEDAD", "¡¡MI RODILLA!!"),
    (393, "ORGULLO", "No necesito brazos."),
    (476, "ANSIEDAD", "Respira... uno... dos..."),
    (540, "CALMA", "Paso a paso."),
    (592, "ORGULLO", "¡Yo nunca pierdo!"),
    (631, "ORGULLO", "...auch."),
    (696, "ESPERANZA", "Todavía no termina."),
    (752, "ESPERANZA", "Ahora sí."),
    (790, "CALMA", "Uno... más..."),
    (806, "ESPERANZA", "¡No me rindo!"),
]
DUR_DIA = 40


def kf(puntos, n=F_FIN):
    xs, ys = zip(*puntos)
    return np.interp(np.arange(n), xs, ys)


ENERGIA = {
    "PEREZA": kf([(0, 40), (60, 30), (95, 0)]),
    "ORGULLO": kf([(0, 95), (200, 90), (375, 70), (391, 45), (600, 30),
                   (615, 15), (640, 0)]),
    "ANSIEDAD": kf([(0, 70), (300, 40), (316, 20), (500, 15), (535, 30),
                    (690, 70), (F_NEGRO, 99)]),
    "ESPERANZA": kf([(0, 15), (300, 20), (560, 30), (690, 40), (750, 80),
                     (F_NEGRO, 99)]),
}
_rng = np.random.default_rng(3)
_ruido = np.convolve(_rng.uniform(-1, 1, F_FIN), np.ones(5) / 5, mode="same")
ENERGIA["ANSIEDAD"][:TRANSF_ANS[0]] += 28 * _ruido[:TRANSF_ANS[0]] * \
    np.linspace(0.3, 1, TRANSF_ANS[0])
for k in ENERGIA:
    ENERGIA[k] = np.clip(ENERGIA[k], 0, 99)

POS = {
    "PEREZA": kf([(0, .9), (T_IMP, 0), (60, -.2), (90, -.45), (F_FIN, -.45)]),
    "ORGULLO": kf([(0, .9), (T_IMP, .25), (300, .15), (391, -.1), (600, -.35),
                   (640, -.6), (F_FIN, -.6)]),
    "ANSIEDAD": kf([(0, .9), (T_IMP, 0), (300, -.2), (316, -.4), (515, -.5),
                    (600, -.3), (690, 0), (F_NEGRO, .45)]),
    "ESPERANZA": kf([(0, .9), (T_IMP, -.2), (300, -.35), (560, -.45),
                     (690, -.3), (750, .1), (F_NEGRO, .45)]),
}
# Antes del impacto los camiones bajan solos: el personaje se prepara
for k in POS:
    s = np.clip(np.arange(T_IMP) / T_IMP, 0, 1)
    POS[k][:T_IMP] = POS[k][T_IMP] + (1.6 - POS[k][T_IMP]) * (1 - s) ** 2


def plano_en(f):
    for a, b, n in PLANOS:
        if a <= f < b:
            return n
    return None


def dialogo_en(f):
    act = None
    for t, n, txt in DIALOGOS:
        if t <= f < t + DUR_DIA:
            act = (t, n, txt)
    return act


def nombre_actual(panel, f):
    if panel == "ANSIEDAD" and f >= (TRANSF_ANS[0] + TRANSF_ANS[1]) // 2:
        return "CALMA"
    return panel


# ======================================================================
class Escena:
    def __init__(self):
        self.rnd = random.Random(5)
        self.part = {n: [] for n in ORDEN}
        self.f = 0

    # ---------------------------------------------------------- utilidades
    @staticmethod
    def texto(ctx, s, x, y, tam, color, borde=(0.07, 0.06, 0.1), ancho_b=None,
              centro=True, alfa=1.0):
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL,
                             cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(tam)
        ext = ctx.text_extents(s)
        x0 = x - ext.x_advance / 2 if centro else x
        ctx.move_to(x0, y)
        ctx.text_path(s)
        if borde is not None:
            ctx.set_source_rgba(*borde, alfa)
            ctx.set_line_width(ancho_b or tam * 0.16)
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.stroke_preserve()
        ctx.set_source_rgba(*(hexrgb(color) if isinstance(color, str) else color), alfa)
        ctx.fill()
        ctx.new_path()
        return ext.x_advance

    @staticmethod
    def capsula(ctx, cx, cy, w, h):
        r = w / 2
        ctx.new_path()
        ctx.arc(cx, cy - h / 2 + r, r, math.pi, 2 * math.pi)
        ctx.arc(cx, cy + h / 2 - r, r, 0, math.pi)
        ctx.close_path()

    @staticmethod
    def linea(ctx, pts, ancho, color, alfa=1.0):
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_line_width(ancho)
        ctx.set_source_rgba(*hexrgb(color), alfa) if isinstance(color, str) \
            else ctx.set_source_rgba(*color, alfa)
        ctx.move_to(*pts[0])
        for p in pts[1:]:
            ctx.line_to(*p)
        ctx.stroke()

    # --------------------------------------------------------------- fondo
    def fondo(self, ctx, panel, f):
        tipo = TIPO[nombre_actual(panel, f)]
        c1, c2 = tipo["cielo"]
        if panel == "ANSIEDAD" and TRANSF_ANS[0] <= f < TRANSF_ANS[1]:
            k = suave((f - TRANSF_ANS[0]) / (TRANSF_ANS[1] - TRANSF_ANS[0]))
            c1 = mezcla(TIPO["ANSIEDAD"]["cielo"][0], TIPO["CALMA"]["cielo"][0], k)
            c2 = mezcla(TIPO["ANSIEDAD"]["cielo"][1], TIPO["CALMA"]["cielo"][1], k)
        g = cairo.LinearGradient(0, 0, 0, 650)
        g.add_color_stop_rgb(0, *(hexrgb(c1) if isinstance(c1, str) else c1))
        g.add_color_stop_rgb(1, *(hexrgb(c2) if isinstance(c2, str) else c2))
        ctx.set_source(g)
        ctx.rectangle(0, 0, PW, PHH)
        ctx.fill()
        # estrellas / sol segun el panel
        r = random.Random(ORDEN.index(panel))
        for _ in range(25):
            x, y = r.uniform(0, PW), r.uniform(0, 380)
            a = 0.3 + 0.5 * abs(math.sin(f / 15 + x))
            ctx.set_source_rgba(1, 1, 1, a * (0.9 if panel != "ORGULLO" else 0.3))
            ctx.arc(x, y, r.uniform(1, 2.5), 0, 2 * math.pi)
            ctx.fill()
        if panel == "ORGULLO" or (panel == "ESPERANZA" and f >= CRECE[0]):
            k = 1 if panel == "ORGULLO" else suave((f - CRECE[0]) / 40)
            sy = 470 - 60 * k if panel == "ESPERANZA" else 430
            rg = cairo.RadialGradient(130, sy, 10, 130, sy, 220)
            rg.add_color_stop_rgba(0, 1, .9, .55, .9 * k)
            rg.add_color_stop_rgba(1, 1, .8, .4, 0)
            ctx.set_source(rg)
            ctx.arc(130, sy, 220, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_source_rgba(1, .93, .7, k)
            ctx.arc(130, sy, 55, 0, 2 * math.pi)
            ctx.fill()
        # colinas lejanas
        for capa, (alt, a) in enumerate(((470, .35), (520, .55))):
            ctx.set_source_rgba(0.05, 0.04, 0.1, a)
            ctx.move_to(0, PHH)
            for x in range(0, PW + 20, 20):
                y = alt - 40 * math.sin(x / 90 + capa * 2 + ORDEN.index(panel)) \
                    - 20 * math.sin(x / 37 + capa)
                ctx.line_to(x, y)
            ctx.line_to(PW, PHH)
            ctx.close_path()
            ctx.fill()
        # carretera en cuesta
        ctx.move_to(0, suelo(0))
        ctx.line_to(PW, suelo(PW))
        ctx.line_to(PW, PHH)
        ctx.line_to(0, PHH)
        ctx.close_path()
        g = cairo.LinearGradient(0, 500, 0, PHH)
        g.add_color_stop_rgb(0, .2, .19, .24)
        g.add_color_stop_rgb(1, .09, .08, .11)
        ctx.set_source(g)
        ctx.fill()
        ctx.set_source_rgb(.35, .33, .4)
        ctx.set_line_width(6)
        ctx.move_to(0, suelo(0))
        ctx.line_to(PW, suelo(PW))
        ctx.stroke()
        ctx.set_source_rgba(.95, .85, .4, .7)
        ctx.set_line_width(5)
        for x in range(-40, PW, 70):
            ctx.move_to(x, suelo(x) + 60)
            ctx.line_to(x + 35, suelo(x + 35) + 60)
        ctx.stroke()

    # -------------------------------------------------------------- camion
    def camion(self, ctx, panel, xc, f, temblor=0.0, rueda=0.0):
        col = COLOR_CAMION[panel]
        gy = suelo(xc)
        ctx.save()
        ctx.translate(xc, gy + temblor)
        ctx.rotate(ANG)
        # sombra
        ctx.set_source_rgba(0, 0, 0, .35)
        ctx.save()
        ctx.scale(1, .18)
        ctx.arc(190, 0, 200, 0, 2 * math.pi)
        ctx.fill()
        ctx.restore()
        # caja de carga
        ctx.set_source_rgb(*mezcla(col, "#FFFFFF", .12))
        self._rrect(ctx, 138, -238, 230, 205, 14)
        ctx.fill_preserve()
        ctx.set_source_rgb(*mezcla(col, "#000000", .4))
        ctx.set_line_width(5)
        ctx.stroke()
        ctx.set_source_rgba(1, 1, 1, .12)
        ctx.rectangle(146, -230, 214, 26)
        ctx.fill()
        ctx.save()
        ctx.translate(253, -125)
        etiqueta = CARGA[panel]
        tam = 40 if len(etiqueta) <= 7 else 32
        self.texto(ctx, etiqueta, 0, 14, tam, "#FFFFFF", borde=hexrgb(col),
                   ancho_b=6)
        ctx.restore()
        # chasis
        ctx.set_source_rgb(.13, .13, .16)
        ctx.rectangle(4, -48, 366, 22)
        ctx.fill()
        # cabina
        ctx.move_to(8, -36)
        ctx.line_to(8, -128)
        ctx.line_to(34, -138)
        ctx.line_to(58, -206)
        ctx.line_to(134, -206)
        ctx.line_to(134, -36)
        ctx.close_path()
        g = cairo.LinearGradient(0, -206, 0, -36)
        g.add_color_stop_rgb(0, *mezcla(col, "#FFFFFF", .25))
        g.add_color_stop_rgb(1, *mezcla(col, "#000000", .15))
        ctx.set_source(g)
        ctx.fill_preserve()
        ctx.set_source_rgb(*mezcla(col, "#000000", .45))
        ctx.set_line_width(5)
        ctx.stroke()
        # ventana
        ctx.move_to(44, -136)
        ctx.line_to(64, -192)
        ctx.line_to(122, -192)
        ctx.line_to(122, -136)
        ctx.close_path()
        ctx.set_source_rgb(.55, .8, .95)
        ctx.fill()
        ctx.set_source_rgba(1, 1, 1, .5)
        ctx.move_to(70, -188)
        ctx.line_to(84, -188)
        ctx.line_to(66, -140)
        ctx.line_to(52, -140)
        ctx.close_path()
        ctx.fill()
        # rejilla, faro y parachoques
        ctx.set_source_rgb(.2, .2, .24)
        self._rrect(ctx, 8, -118, 22, 66, 4)
        ctx.fill()
        ctx.set_source_rgb(.55, .55, .6)
        for y in range(-112, -56, 9):
            ctx.rectangle(11, y, 16, 3)
        ctx.fill()
        dormido = panel == "PEREZA" and f >= FUERA["PEREZA"]
        if not dormido:
            rg = cairo.RadialGradient(14, -132, 2, 14, -132, 60)
            rg.add_color_stop_rgba(0, 1, .95, .6, .9)
            rg.add_color_stop_rgba(1, 1, .9, .5, 0)
            ctx.set_source(rg)
            ctx.arc(14, -132, 60, 0, 2 * math.pi)
            ctx.fill()
        ctx.set_source_rgb(*((1, .95, .65) if not dormido else (.4, .4, .45)))
        ctx.arc(16, -132, 9, 0, 2 * math.pi)
        ctx.fill()
        ctx.set_source_rgb(.5, .5, .56)
        self._rrect(ctx, -4, -62, 22, 30, 5)
        ctx.fill()
        # tubo de escape
        ctx.set_source_rgb(.45, .45, .5)
        ctx.rectangle(126, -268, 9, 64)
        ctx.fill()
        # ruedas
        for wx in (66, 238, 314):
            ctx.set_source_rgb(.08, .08, .1)
            ctx.arc(wx, -32, 32, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_source_rgb(.6, .6, .66)
            ctx.arc(wx, -32, 15, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_source_rgb(.3, .3, .35)
            ctx.set_line_width(4)
            for k in range(4):
                a = rueda + k * math.pi / 2
                ctx.move_to(wx, -32)
                ctx.line_to(wx + 14 * math.cos(a), -32 + 14 * math.sin(a))
            ctx.stroke()
        ctx.restore()

        def mundo(lx, ly):
            return (xc + lx * math.cos(ANG) - ly * math.sin(ANG),
                    gy + temblor + lx * math.sin(ANG) + ly * math.cos(ANG))
        return mundo(-4, -88), mundo(130, -272), mundo(70, -200)

    @staticmethod
    def _rrect(ctx, x, y, w, h, r):
        ctx.new_path()
        ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        ctx.close_path()

    # ------------------------------------------------------------ personaje
    def pose(self, xf, s, lean, fase, contacto, contacto2=None):
        gy = suelo(xf)
        th = math.radians(lean)
        c, sn = math.cos(th), math.sin(th)

        def R(x, y):
            return (xf + s * (x * c - y * sn), gy + s * (x * sn + y * c))

        def L(x, y):
            return (xf + s * x, gy + s * y)

        st = 14 * math.sin(fase)
        xb, xd = -36 - st, 24 + st
        j = {"hip": R(0, -72), "pie_t": L(xb, PEND * -xb), "pie_d": L(xd, -PEND * xd),
             "hombro1": R(32, -130), "hombro2": R(12, -126), "s": s, "th": th,
             "xf": xf, "gy": gy}
        for lado in ("t", "d"):
            hx, hy = j["hip"]
            px, py = j["pie_" + lado]
            vx, vy = px - hx, py - hy
            n = math.hypot(vx, vy) or 1
            nx, ny = vy / n, -vx / n
            if nx < 0:
                nx, ny = -nx, -ny
            j["rodilla_" + lado] = ((hx + px) / 2 + nx * 14 * s, (hy + py) / 2 + ny * 14 * s)
        for k, (hombro, mano) in enumerate(((j["hombro1"], contacto),
                                            (j["hombro2"], contacto2))):
            if mano is None:
                mano = (hombro[0] + 8 * s, hombro[1] + 70 * s)
            hx, hy = hombro
            vx, vy = mano[0] - hx, mano[1] - hy
            n = math.hypot(vx, vy) or 1
            nx, ny = -vy / n, vx / n
            if ny < 0:
                nx, ny = -nx, -ny
            j[f"mano{k + 1}"] = mano
            j[f"codo{k + 1}"] = ((hx + mano[0]) / 2 + nx * 10 * s,
                                 (hy + mano[1]) / 2 + ny * 10 * s)
        return j

    def personaje(self, ctx, tipo, j, expr="esfuerzo", extra=None, alfa=1.0,
                  color=None, oscuro=None):
        extra = extra or {}
        s = j["s"]
        col = color or hexrgb(TIPO[tipo]["color"])
        osc = oscuro or hexrgb(TIPO[tipo]["oscuro"])
        zap = (.16, .15, .22)
        ctx.push_group()
        # piernas
        for lado in ("t", "d"):
            rod = j["rodilla_" + lado]
            pie = j["pie_" + lado]
            if extra.get("pierna_rota") and lado == "d":
                rod = (rod[0] + 16 * s, rod[1] + 6 * s)
                pie = (pie[0] - 10 * s, pie[1])
            self.linea(ctx, [j["hip"], rod, pie], 22 * s, osc)
            ctx.set_source_rgb(*zap)
            ctx.save()
            ctx.translate(pie[0] + 8 * s, pie[1] - 5 * s)
            ctx.rotate(ANG)
            ctx.scale(1, .55)
            ctx.arc(0, 0, 19 * s, 0, 2 * math.pi)
            ctx.restore()
            ctx.fill()
            if extra.get("venda") and lado == "d":
                vx, vy = rod
                ctx.set_source_rgb(.96, .95, .9)
                ctx.arc(vx, vy, 15 * s, 0, 2 * math.pi)
                ctx.fill()
                ctx.set_source_rgb(.85, .3, .3)
                ctx.rectangle(vx - 2 * s, vy - 8 * s, 4 * s, 16 * s)
                ctx.rectangle(vx - 8 * s, vy - 2 * s, 16 * s, 4 * s)
                ctx.fill()
        # brazo trasero
        if extra.get("mano_cadera"):
            hx, hy = j["hombro2"]
            self.linea(ctx, [j["hombro2"], (hx - 34 * s, hy + 30 * s),
                             (hx - 8 * s, hy + 58 * s)], 19 * s, osc)
        else:
            self.linea(ctx, [j["hombro2"], j["codo2"], j["mano2"]], 19 * s, osc)
            ctx.set_source_rgb(*col)
            ctx.arc(*j["mano2"], 13 * s, 0, 2 * math.pi)
            ctx.fill()
        # cuerpo
        ctx.save()
        ctx.translate(j["xf"], j["gy"])
        ctx.scale(s, s)
        ctx.rotate(j["th"])
        self.capsula(ctx, 0, -140, 110, 158)
        g = cairo.LinearGradient(-55, -219, 55, -61)
        g.add_color_stop_rgb(0, *mezcla(col, (1, 1, 1), .3))
        g.add_color_stop_rgb(1, *mezcla(col, (0, 0, 0), .12))
        ctx.set_source(g)
        ctx.fill_preserve()
        ctx.set_source_rgb(*osc)
        ctx.set_line_width(5)
        ctx.stroke()
        ctx.set_source_rgba(1, 1, 1, .35)                  # brillo
        ctx.save()
        ctx.translate(-26, -190)
        ctx.rotate(-.4)
        ctx.scale(.5, 1)
        ctx.arc(0, 0, 16, 0, 2 * math.pi)
        ctx.restore()
        ctx.fill()
        self.cara(ctx, tipo, expr, extra)
        self.accesorio(ctx, tipo, extra)
        ctx.restore()
        # brazo delantero
        if extra.get("brazo_roto"):
            hx, hy = j["hombro1"]
            self.linea(ctx, [j["hombro1"], (hx + 10 * s, hy + 38 * s),
                             (hx + 30 * s, hy + 52 * s)], 19 * s, osc)
            ctx.set_source_rgb(.96, .95, .9)                # cabestrillo
            ctx.arc(hx + 12 * s, hy + 40 * s, 13 * s, 0, 2 * math.pi)
            ctx.fill()
        else:
            self.linea(ctx, [j["hombro1"], j["codo1"], j["mano1"]], 19 * s, osc)
            ctx.set_source_rgb(*col)
            ctx.arc(*j["mano1"], 14 * s, 0, 2 * math.pi)
            ctx.fill_preserve()
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(3 * s)
            ctx.stroke()
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(alfa)

    def cara(self, ctx, tipo, expr, extra):
        ex = [(14, -176), (42, -174)]
        osc = (.1, .08, .14)

        def ojo_abierto(x, y, r=12, pup=6, dx=4, dy=0):
            ctx.set_source_rgb(1, 1, 1)
            ctx.arc(x, y, r, 0, 2 * math.pi)
            ctx.fill_preserve()
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(2.5)
            ctx.stroke()
            ctx.set_source_rgb(*osc)
            ctx.arc(x + dx, y + dy, pup, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_source_rgb(1, 1, 1)
            ctx.arc(x + dx + 2, y + dy - 2, pup * .35, 0, 2 * math.pi)
            ctx.fill()

        def ceja(x, y, a, largo=22):
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(5)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.move_to(x - largo / 2 * math.cos(a), y - largo / 2 * math.sin(a))
            ctx.line_to(x + largo / 2 * math.cos(a), y + largo / 2 * math.sin(a))
            ctx.stroke()

        def boca(pts, ancho=4):
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(ancho)
            ctx.move_to(*pts[0])
            for p in pts[1:]:
                ctx.line_to(*p)
            ctx.stroke()

        if expr == "esfuerzo":
            for x, y in ex:
                boca([(x - 9, y - 4), (x + 8, y + 1), (x - 9, y + 6)], 4.5)
            ceja(14, -194, .35)
            ceja(42, -192, -.35)
            ctx.set_source_rgb(1, 1, 1)
            self._rrect(ctx, 18, -152, 34, 14, 5)
            ctx.fill_preserve()
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(3)
            ctx.stroke()
            for x in (27, 35, 43):
                ctx.move_to(x, -152)
                ctx.line_to(x, -138)
            ctx.stroke()
        elif expr in ("sueno", "bostezo"):
            for x, y in ex:
                ojo_abierto(x, y, 11, 5, 3, 3)
                ctx.set_source_rgb(*hexrgb(TIPO[tipo]["color"]))
                ctx.rectangle(x - 13, y - 13, 26, 13)
                ctx.fill()
                boca([(x - 11, y), (x + 11, y)], 3)
            if expr == "bostezo":
                ctx.set_source_rgb(.35, .1, .15)
                ctx.save()
                ctx.translate(34, -145)
                ctx.scale(1, 1.3)
                ctx.arc(0, 0, 12, 0, 2 * math.pi)
                ctx.restore()
                ctx.fill()
            else:
                boca([(26, -146), (42, -148)], 3.5)
        elif expr == "dormido":
            for x, y in ex:
                ctx.set_source_rgb(*osc)
                ctx.set_line_width(4)
                ctx.arc(x, y - 2, 9, .2, math.pi - .2)
                ctx.stroke()
            ctx.arc(34, -148, 5, 0, 2 * math.pi)
            ctx.fill()
        elif expr == "presumido":
            for x, y in ex:
                ojo_abierto(x, y, 11, 5, 4, 2)
                ctx.set_source_rgb(*hexrgb(TIPO[tipo]["color"]))
                ctx.rectangle(x - 13, y - 13, 26, 11)
                ctx.fill()
                boca([(x - 11, y - 2), (x + 11, y - 2)], 3)
            ceja(42, -196, -.2)
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(4)
            ctx.move_to(20, -148)
            ctx.curve_to(30, -144, 40, -146, 50, -156)
            ctx.stroke()
        elif expr == "panico":
            for x, y in ex:
                ojo_abierto(x, y, 14, 3.5, 2, 0)
            ceja(14, -197, -.45)
            ceja(44, -195, .45)
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(4)
            ctx.move_to(18, -145)
            for k in range(6):
                ctx.line_to(22 + k * 6, -145 + (4 if k % 2 else -4))
            ctx.stroke()
        elif expr == "dolor":
            for x, y in ex:
                boca([(x - 8, y - 8), (x + 8, y + 8)], 4.5)
                boca([(x - 8, y + 8), (x + 8, y - 8)], 4.5)
            ctx.set_source_rgb(.35, .1, .15)
            ctx.save()
            ctx.translate(32, -145)
            ctx.scale(1.3, 1)
            ctx.arc(0, 0, 11, 0, 2 * math.pi)
            ctx.restore()
            ctx.fill()
        elif expr == "calma":
            for x, y in ex:
                ctx.set_source_rgb(*osc)
                ctx.set_line_width(4.5)
                ctx.arc(x, y + 4, 9, math.pi + .25, 2 * math.pi - .25)
                ctx.stroke()
            ctx.arc(32, -154, 12, .3, math.pi - .3)
            ctx.stroke()
        elif expr == "esperanza":
            for x, y in ex:
                ojo_abierto(x, y, 13, 7, 4, -1)
                ctx.set_source_rgb(1, 1, 1)
                ctx.arc(x + 1, y + 4, 2, 0, 2 * math.pi)
                ctx.fill()
            ceja(14, -196, .2, 18)
            ceja(42, -194, -.2, 18)
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(4)
            ctx.arc(32, -154, 11, .2, math.pi - .2)
            ctx.stroke()
        else:
            for x, y in ex:
                ojo_abierto(x, y)
            boca([(24, -150), (42, -150)])

    def accesorio(self, ctx, tipo, extra):
        if tipo == "PEREZA":                               # gorro de dormir
            ctx.move_to(-48, -196)
            ctx.curve_to(-30, -232, 20, -238, 44, -206)
            ctx.curve_to(10, -228, -40, -250, -82, -246)
            ctx.close_path()
            ctx.set_source_rgb(.3, .42, .78)
            ctx.fill_preserve()
            ctx.save()
            ctx.clip()
            ctx.set_source_rgba(.75, .82, 1, .8)
            ctx.set_line_width(6)
            for x in range(-90, 50, 18):
                ctx.move_to(x, -260)
                ctx.line_to(x + 24, -196)
            ctx.stroke()
            ctx.restore()
            ctx.set_source_rgb(1, .93, .55)
            ctx.arc(-84, -244, 11, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_source_rgb(.85, .88, .98)
            ctx.set_line_width(9)
            ctx.move_to(-50, -200)
            ctx.curve_to(-20, -222, 20, -226, 46, -206)
            ctx.stroke()
        elif tipo == "ORGULLO":                            # tupe + medalla
            ctx.move_to(-46, -200)
            ctx.curve_to(-40, -250, 40, -262, 60, -214)
            ctx.curve_to(30, -226, -10, -222, -46, -200)
            ctx.set_source_rgb(.45, .25, .08)
            ctx.fill()
            ctx.set_source_rgba(1, 1, 1, .3)
            ctx.set_line_width(4)
            ctx.move_to(-20, -226)
            ctx.curve_to(0, -240, 30, -240, 44, -226)
            ctx.stroke()
            self._estrella(ctx, -8, -112, 15, (1, .87, .3), (.6, .4, .05))
        elif tipo == "ANSIEDAD":                           # pelo erizado
            ctx.set_source_rgb(.3, .18, .45)
            for k in range(6):
                x = -40 + k * 16
                ctx.move_to(x - 8, -212)
                ctx.line_to(x + 2, -236 - (k % 2) * 8)
                ctx.line_to(x + 10, -212)
            ctx.fill()
        elif tipo == "CALMA":                              # pelo liso + hoja
            ctx.set_source_rgb(.12, .4, .38)
            ctx.move_to(-50, -196)
            ctx.curve_to(-40, -236, 40, -240, 54, -200)
            ctx.curve_to(20, -214, -20, -214, -50, -196)
            ctx.fill()
        elif tipo == "ESPERANZA":                          # brote / flor
            k = extra.get("flor", 0)
            ctx.set_source_rgb(.25, .55, .2)
            ctx.set_line_width(5)
            ctx.move_to(4, -216)
            ctx.curve_to(0, -236, 10, -246, 8, -258 - 14 * k)
            ctx.stroke()
            for lado in (-1, 1):
                ctx.save()
                ctx.translate(6, -240)
                ctx.rotate(lado * .9)
                ctx.scale(1, .45)
                ctx.arc(lado * 14, 0, 13 + 4 * k, 0, 2 * math.pi)
                ctx.restore()
                ctx.set_source_rgb(.4, .78, .3)
                ctx.fill()
            if k > 0:
                for p in range(6):
                    a = p * math.pi / 3
                    ctx.set_source_rgb(1, .75, .85)
                    ctx.arc(8 + 13 * k * math.cos(a), -262 - 14 * k + 13 * k * math.sin(a),
                            9 * k, 0, 2 * math.pi)
                    ctx.fill()
                ctx.set_source_rgb(1, .85, .3)
                ctx.arc(8, -262 - 14 * k, 8 * k, 0, 2 * math.pi)
                ctx.fill()

    @staticmethod
    def _estrella(ctx, x, y, r, col, borde):
        ctx.new_path()
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * .45
            ctx.line_to(x + rr * math.cos(a), y + rr * math.sin(a))
        ctx.close_path()
        ctx.set_source_rgb(*col)
        ctx.fill_preserve()
        ctx.set_source_rgb(*borde)
        ctx.set_line_width(2.5)
        ctx.stroke()

    def tumbado(self, ctx, tipo, x, f, expr="dormido", estrellas=False):
        """Personaje tirado en el suelo."""
        gy = suelo(x)
        col = hexrgb(TIPO[tipo]["color"])
        osc = hexrgb(TIPO[tipo]["oscuro"])
        ctx.save()
        ctx.translate(x, gy - 50)
        ctx.rotate(ANG - math.pi / 2)
        ctx.translate(0, 140)
        self.linea(ctx, [(-10, -72), (-30, -20), (-50, 0)], 22, osc)
        self.linea(ctx, [(10, -72), (30, -30), (60, -10)], 22, osc)
        self.capsula(ctx, 0, -140, 110, 158)
        ctx.set_source_rgb(*col)
        ctx.fill_preserve()
        ctx.set_source_rgb(*osc)
        ctx.set_line_width(5)
        ctx.stroke()
        self.cara(ctx, tipo, expr, {})
        self.accesorio(ctx, tipo, {})
        ctx.restore()
        if estrellas:
            for k in range(4):
                a = f / 6 + k * math.pi / 2
                self._estrella(ctx, x - 120 + 55 * math.cos(a),
                               gy - 120 + 18 * math.sin(a), 11, (1, .9, .3),
                               (.6, .45, .05))

    # --------------------------------------------------------------- rayos X
    def rayos_x(self, ctx, j, k, hueso):
        s = j["s"]
        ctx.set_source_rgba(.02, .08, .2, .88)
        ctx.rectangle(0, 0, PW, PHH)
        ctx.fill()
        blanco = (.85, .97, 1)
        ctx.save()                                          # silueta
        ctx.translate(j["xf"], j["gy"])
        ctx.scale(s, s)
        ctx.rotate(j["th"])
        self.capsula(ctx, 0, -140, 110, 158)
        ctx.set_source_rgba(.4, .8, 1, .25)
        ctx.fill_preserve()
        ctx.set_source_rgba(.5, .9, 1, .6)
        ctx.set_line_width(3)
        ctx.stroke()
        ctx.set_source_rgb(*blanco)                         # craneo y columna
        ctx.arc(28, -178, 24, 0, 2 * math.pi)
        ctx.fill()
        ctx.set_source_rgb(.02, .08, .2)
        for x in (18, 38):
            ctx.arc(x, -180, 6, 0, 2 * math.pi)
            ctx.fill()
        ctx.set_source_rgb(*blanco)
        for y in range(-150, -74, 13):
            self._rrect(ctx, -6, y, 14, 9, 3)
            ctx.fill()
        ctx.set_line_width(5)
        for y in (-140, -124, -108):
            ctx.arc(2, y, 26, -1.2, 1.2)
            ctx.stroke()
        ctx.restore()

        def hueso_seg(a, b, roto):
            ax, ay = a
            bx, by = b
            if not roto or k < 4:
                self.linea(ctx, [a, b], 9 * s, blanco)
                for p in (a, b):
                    ctx.arc(*p, 7 * s, 0, 2 * math.pi)
                    ctx.fill()
                return
            sep = min(1, (k - 4) / 4) * 8 * s
            mx, my = (ax + bx) / 2, (ay + by) / 2
            dx, dy = bx - ax, by - ay
            n = math.hypot(dx, dy) or 1
            ux, uy = dx / n, dy / n
            self.linea(ctx, [a, (mx - ux * sep, my - uy * sep)], 9 * s, blanco)
            self.linea(ctx, [(mx + ux * sep, my + uy * sep + sep * .6), b], 9 * s, blanco)
            for p in (a, b):
                ctx.arc(*p, 7 * s, 0, 2 * math.pi)
                ctx.fill()
            if k < 9:
                rg = cairo.RadialGradient(mx, my, 1, mx, my, 40 * s)
                rg.add_color_stop_rgba(0, 1, .3, .2, .8)
                rg.add_color_stop_rgba(1, 1, .3, .2, 0)
                ctx.set_source(rg)
                ctx.arc(mx, my, 40 * s, 0, 2 * math.pi)
                ctx.fill()
            for q in range(4):
                ang = q * 1.7 + 0.5
                ctx.set_source_rgb(*blanco)
                ctx.arc(mx + math.cos(ang) * sep * 2.2, my + math.sin(ang) * sep * 2.2,
                        2.5 * s, 0, 2 * math.pi)
                ctx.fill()
            return (mx, my)

        punto = None
        p = hueso_seg(j["hombro1"], j["codo1"], False)
        p = hueso_seg(j["codo1"], j["mano1"], hueso == "brazo") or None
        punto = punto or p
        hueso_seg(j["hombro2"], j["codo2"], False)
        hueso_seg(j["codo2"], j["mano2"], False)
        p = hueso_seg(j["hip"], j["rodilla_d"], hueso == "rodilla")
        punto = punto or p
        p = hueso_seg(j["rodilla_d"], j["pie_d"], hueso == "pierna")
        punto = punto or p
        hueso_seg(j["hip"], j["rodilla_t"], False)
        hueso_seg(j["rodilla_t"], j["pie_t"], False)
        if k >= 4:
            px, py = punto if punto else j["hip"]
            tam = 44 + 20 * suave((k - 4) / 3)
            ctx.save()
            ctx.translate(min(320, max(185, px)), max(200, py - 110))
            ctx.rotate(-.15)
            self.texto(ctx, "¡CRACK!", 0, 0, tam, "#FFE14A", borde=(.6, .05, .05),
                       ancho_b=tam * .2)
            ctx.restore()

    # ---------------------------------------------------------- particulas
    def emitir(self, panel, x, y, n, colores, vx=(-2, 2), vy=(-4, -1), g=.25,
               vida=(15, 30), tam=(3, 7), tipo="c"):
        for _ in range(n):
            self.part[panel].append([x, y, self.rnd.uniform(*vx), self.rnd.uniform(*vy),
                                     self.rnd.choice(colores), self.rnd.randint(*vida),
                                     g, self.rnd.uniform(*tam), tipo, 0])

    def mover_particulas(self):
        for n in ORDEN:
            vivas = []
            for p in self.part[n]:
                p[0] += p[2]
                p[1] += p[3]
                p[3] += p[6]
                p[5] -= 1
                p[9] += 1
                if p[5] > 0:
                    vivas.append(p)
            self.part[n] = vivas

    def dibujar_particulas(self, ctx, panel):
        for x, y, _, _, col, vida, _, tam, tipo, edad in self.part[panel]:
            a = min(1, vida / 10)
            if tipo == "z":
                self.texto(ctx, "z", x, y, tam * 6, (.9, .95, 1), alfa=a)
            elif tipo == "gota":
                ctx.set_source_rgba(.6, .85, 1, a)
                ctx.move_to(x, y - tam * 2)
                ctx.curve_to(x + tam, y, x + tam, y + tam, x, y + tam)
                ctx.curve_to(x - tam, y + tam, x - tam, y, x, y - tam * 2)
                ctx.fill()
            elif tipo == "humo":
                ctx.set_source_rgba(*col, a * .5)
                ctx.arc(x, y, tam + edad * .8, 0, 2 * math.pi)
                ctx.fill()
            elif tipo == "brillo":
                self._estrella(ctx, x, y, tam, col, col)
            else:
                ctx.set_source_rgba(*col, a)
                ctx.arc(x, y, tam, 0, 2 * math.pi)
                ctx.fill()

    # ---------------------------------------------------------------- panel
    def simular(self, f):
        """Particulas que nacen en cada panel (se ejecuta 1 vez por fotograma)."""
        for n in ORDEN:
            xc = 300 + POS[n][f] * 100
            gy = suelo(xc)
            if f % 5 == 0:                                   # humo del motor
                escape = (xc + 130 * math.cos(ANG) + 272 * math.sin(ANG),
                          gy + 130 * math.sin(ANG) - 272 * math.cos(ANG))
                self.emitir(n, *escape, 1, [(.5, .5, .55)], vx=(-.3, .5),
                            vy=(-2, -1), g=-.01, vida=(25, 40), tam=(8, 12),
                            tipo="humo")
            if f == T_IMP:
                self.emitir(n, xc - 10, gy - 90, 18, [(1, .95, .6), (1, 1, 1)],
                            vx=(-6, 2), vy=(-6, 4), g=.1, vida=(8, 16))
            xf = xc - 120
            if T_IMP <= f and f % 9 == 0 and n not in FUERA or (n in FUERA and f < FUERA[n] and f % 9 == 0):
                self.emitir(n, xf - 20, suelo(xf - 20) - 4, 2, [(.45, .4, .38)],
                            vx=(-2, -.3), vy=(-2, -.5), g=.12, vida=(12, 20))
        # personalidades
        if 40 <= f < FUERA["PEREZA"] and f % 25 == 0:
            pass
        if f >= FUERA["PEREZA"] and f % 18 == 0:
            self.emitir("PEREZA", 140, suelo(140) - 170, 1, [(1, 1, 1)], vx=(.3, .8),
                        vy=(-1.4, -.8), g=0, vida=(40, 60), tam=(5, 8), tipo="z")
            self.emitir("PEREZA", 330, suelo(330) - 250, 1, [(1, 1, 1)], vx=(.3, .8),
                        vy=(-1.2, -.7), g=0, vida=(30, 45), tam=(3, 5), tipo="z")
        if T_IMP < f < TRANSF_ANS[0] and f % 7 == 0:
            xc = 300 + POS["ANSIEDAD"][f] * 100
            self.emitir("ANSIEDAD", xc - 70, suelo(xc - 120) - 200, 1, [(0, 0, 0)],
                        vx=(-1.5, 1.5), vy=(-2, 0), g=.3, vida=(18, 26), tam=(5, 7),
                        tipo="gota")
        if TRANSF_ANS[0] <= f < TRANSF_ANS[1]:
            xc = 300 + POS["ANSIEDAD"][f] * 100
            for k in range(3):
                a = self.rnd.uniform(0, 6.28)
                self.emitir("ANSIEDAD", xc - 120 + 140 * math.cos(a),
                            suelo(xc - 120) - 130 + 140 * math.sin(a), 1,
                            [(.6, 1, .9), (1, 1, 1)], vx=(-math.cos(a) * 6,) * 2,
                            vy=(-math.sin(a) * 6,) * 2, g=0, vida=(18, 22),
                            tam=(5, 9), tipo="brillo")
        if CRECE[0] <= f < CRECE[1] + 30 and f % 2 == 0:
            xc = 300 + POS["ESPERANZA"][f] * 100
            self.emitir("ESPERANZA", xc - 120 + self.rnd.uniform(-90, 90),
                        suelo(xc - 120) - self.rnd.uniform(40, 300), 1,
                        [(1, .95, .5), (.8, 1, .6)], vx=(-.5, .5), vy=(-2, -.5),
                        g=0, vida=(15, 25), tam=(6, 11), tipo="brillo")
        for t0, panel, _ in RAYOS_X:
            if f == t0 + 4:
                xc = 300 + POS[panel][f] * 100
                self.emitir(panel, xc - 100, suelo(xc) - 120, 14, [(1, 1, 1), (1, .9, .4)],
                            vx=(-7, 7), vy=(-7, 3), g=.2, vida=(10, 18))
        if f == FUERA["ORGULLO"]:
            self.emitir("ORGULLO", 180, suelo(180) - 40, 30, [(.5, .45, .4)],
                        vx=(-5, 5), vy=(-5, -1), g=.2, vida=(18, 30), tam=(5, 10))
        self.mover_particulas()

    def panel(self, ctx, n, f):
        ctx.save()
        ctx.translate(-60, -140)            # camara: escena 1.3x mas cerca
        ctx.scale(1.3, 1.3)
        self.escena(ctx, n, f)
        ctx.restore()
        self.letreros(ctx, n, f)

    def escena(self, ctx, n, f):
        self.fondo(ctx, n, f)
        xc = 300 + POS[n][f] * 100
        fuera = n in FUERA and f >= FUERA[n]
        empuje = f >= T_IMP - 6 and not fuera
        trem = 0
        if n == "ANSIEDAD" and f < TRANSF_ANS[0]:
            trem = 3 * math.sin(f * 2.3)
        if f >= T_IMP and not fuera and n != "PEREZA":
            trem += self.rnd.uniform(-1, 1) * (2 if f > 700 else 1)
        rueda = -xc / 32
        contacto, _, cabina = self.camion(ctx, n, xc, f, temblor=trem * .5, rueda=rueda)
        nombre = nombre_actual(n, f)
        rx = next(((t0, h) for t0, p, h in RAYOS_X if p == n and t0 <= f < t0 + DUR_RX),
                  None)

        if n == "PEREZA" and fuera:
            self.tumbado(ctx, "PEREZA", xc - 80, f)
        elif n == "ORGULLO" and fuera:
            self.tumbado(ctx, "ORGULLO", xc - 90, f, expr="dolor", estrellas=True)
        else:
            s = 1.0
            if n == "ESPERANZA":
                s = .72 + .4 * suave((f - CRECE[0]) / (CRECE[1] - CRECE[0]))
            lean = 24
            extra = {}
            expr = "esfuerzo"
            fase = (f / 5) if (POS[n][f] - POS[n][max(0, f - 1)]) > .001 else 0
            if n == "DISCIPLINA":
                pass
            if n == "PEREZA":
                lean = 14
                expr = "bostezo" if 36 <= f < 70 else ("sueno" if f < 85 else "dormido")
            if n == "ORGULLO":
                expr = "presumido" if f < 300 else "esfuerzo"
                extra["mano_cadera"] = True
                if f >= RAYOS_X[1][0] + 8:
                    extra["brazo_roto"] = True
                    lean = 34
                if f >= RAYOS_X[2][0] + 8:
                    extra["pierna_rota"] = True
                if any(t0 + 8 <= f < t0 + 40 for t0, p, _ in RAYOS_X if p == n):
                    expr = "dolor"
            if n == "ANSIEDAD":
                expr = "panico"
                if any(t0 + 8 <= f < t0 + 40 for t0, p, _ in RAYOS_X if p == n):
                    expr = "dolor"
                if f >= 476:
                    expr = "calma" if nombre == "CALMA" else "esfuerzo"
                if f >= RAYOS_X[0][0] + 8 and nombre == "CALMA":
                    extra["venda"] = True
                if f > 770:
                    expr = "esfuerzo"
            if n == "ESPERANZA":
                expr = "esperanza" if f < 780 else "esfuerzo"
                extra["flor"] = suave((f - CRECE[0]) / (CRECE[1] - CRECE[0]))
            if not empuje:
                lean = 8
            if extra.get("brazo_roto"):
                xf = xc - 92
            else:
                xf = xc - 120 * s
            c1 = contacto if empuje else None
            c2 = (contacto[0] + 2, contacto[1] + 18) if empuje else None
            j = self.pose(xf + trem, s, lean, fase, c1, c2)
            col = osc = None
            if n == "ANSIEDAD" and TRANSF_ANS[0] <= f < TRANSF_ANS[1]:
                k = suave((f - TRANSF_ANS[0]) / (TRANSF_ANS[1] - TRANSF_ANS[0]))
                col = mezcla(TIPO["ANSIEDAD"]["color"], TIPO["CALMA"]["color"], k)
                osc = mezcla(TIPO["ANSIEDAD"]["oscuro"], TIPO["CALMA"]["oscuro"], k)
            # aura
            if nombre == "CALMA" or (n == "ESPERANZA" and f >= CRECE[0]):
                cx, cy = j["xf"] + 30 * s, j["gy"] - 140 * s
                rg = cairo.RadialGradient(cx, cy, 20, cx, cy, 190 * s)
                c = (.5, 1, .9) if nombre == "CALMA" else (1, .95, .55)
                a = .35 + .1 * math.sin(f / 6)
                rg.add_color_stop_rgba(0, *c, a)
                rg.add_color_stop_rgba(1, *c, 0)
                ctx.set_source(rg)
                ctx.arc(cx, cy, 190 * s, 0, 2 * math.pi)
                ctx.fill()
            self.personaje(ctx, nombre if nombre != "CALMA" or col is None else "ANSIEDAD",
                           j, expr, extra, color=col, oscuro=osc)
            if n == "ORGULLO" and extra.get("brazo_roto") and f < FUERA["ORGULLO"]:
                for k in range(3):                         # estrellitas
                    a = f / 5 + k * 2.1
                    self._estrella(ctx, j["hombro1"][0] + 40 * math.cos(a),
                                   j["hombro1"][1] - 90 + 12 * math.sin(a), 8,
                                   (1, .9, .3), (.6, .45, .05))
            if rx:
                self.rayos_x(ctx, j, f - rx[0], rx[1])
        self.dibujar_particulas(ctx, n)

    def letreros(self, ctx, n, f):
        fuera = n in FUERA and f >= FUERA[n]
        # flash de transformacion
        if n == "ANSIEDAD" and abs(f - (TRANSF_ANS[0] + TRANSF_ANS[1]) // 2) < 3:
            ctx.set_source_rgba(1, 1, 1, .8)
            ctx.rectangle(0, 0, PW, PHH)
            ctx.fill()
        if fuera:
            k = min(1, (f - FUERA[n]) / 20)
            ctx.set_source_rgba(.02, .02, .05, .45 * k)
            ctx.rectangle(0, 0, PW, PHH)
            ctx.fill()
            sello = "SE DURMIÓ" if n == "PEREZA" else "SE QUEBRÓ"
            esc = 1 + max(0, 6 - (f - FUERA[n])) * .15
            ctx.save()
            ctx.translate(PW / 2, 330)
            ctx.rotate(-.12)
            ctx.scale(esc, esc)
            self._rrect(ctx, -190, -55, 380, 92, 14)
            ctx.set_source_rgb(.75, .12, .15)
            ctx.fill_preserve()
            ctx.set_source_rgb(1, .85, .85)
            ctx.set_line_width(6)
            ctx.stroke()
            self.texto(ctx, sello, 0, 16, 54, "#FFFFFF", borde=(.45, .05, .08))
            ctx.restore()
        if n == "ANSIEDAD" and TRANSF_ANS[1] <= f < TRANSF_ANS[1] + 40:
            self.banner(ctx, "ANSIEDAD → CALMA", "#3CC7B4", f - TRANSF_ANS[1])
        if n == "ESPERANZA" and CRECE[1] <= f < CRECE[1] + 40:
            self.banner(ctx, "¡ESPERANZA CRECE!", "#7ED957", f - CRECE[1])
        self.medidor(ctx, n, f)

    def banner(self, ctx, txt, color, k):
        esc = 1 + max(0, 5 - k) * .12
        ctx.save()
        ctx.translate(PW / 2, 250)
        ctx.scale(esc, esc)
        self._rrect(ctx, -235, -46, 470, 70, 35)
        ctx.set_source_rgba(.05, .05, .1, .85)
        ctx.fill()
        self.texto(ctx, txt, 0, 4, 40, color)
        ctx.restore()

    def medidor(self, ctx, n, f):
        nombre = nombre_actual(n, f)
        e = float(ENERGIA[n][f])
        if n in FUERA and f >= FUERA[n]:
            e = 0
        col = hexrgb(TIPO[nombre]["color"])
        cx, cy, r = 74, 78, 48
        self._rrect(ctx, 14, 18, 360, 120, 60)
        ctx.set_source_rgba(.04, .04, .08, .72)
        ctx.fill()
        ctx.set_line_width(13)
        ctx.set_source_rgba(1, 1, 1, .15)
        ctx.arc(cx, cy, r, 0, 2 * math.pi)
        ctx.stroke()
        cola = (.45, .95, .45) if e > 50 else ((1, .8, .25) if e > 25 else (1, .3, .3))
        ctx.set_source_rgb(*cola)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        if e > 0.5:
            ctx.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * e / 100)
            ctx.stroke()
        self.texto(ctx, f"{e:.0f}%", cx, cy + 12, 32, "#FFFFFF")
        self.texto(ctx, nombre, 140, 92, 42 if len(nombre) < 9 else 36, col,
                   centro=False)

    # ---------------------------------------------------------- cabecera
    def cabecera(self, ctx, f):
        g = cairo.LinearGradient(0, 0, 0, HEAD)
        g.add_color_stop_rgb(0, .05, .04, .09)
        g.add_color_stop_rgb(1, .1, .08, .16)
        ctx.set_source(g)
        ctx.rectangle(0, 0, W, HEAD)
        ctx.fill()
        esc = 1 + max(0, 12 - f) * .04
        ctx.save()
        ctx.translate(W / 2, 96)
        ctx.scale(esc, esc)
        self.texto(ctx, "¿QUIÉN AGUANTA MÁS?", 0, 0, 78, "#FFD447",
                   borde=(.35, .1, .05), ancho_b=14)
        ctx.restore()
        en_pie = 4 - sum(1 for t in FUERA.values() if f >= t)
        txt = f"EN PIE: {en_pie}/4" if en_pie > 2 else "QUEDAN 2"
        reciente = any(0 <= f - t < 20 for t in FUERA.values())
        col = "#FF5A5A" if reciente and (f // 4) % 2 else "#FFFFFF"
        self._rrect(ctx, W / 2 - 150, 118, 300, 56, 28)
        ctx.set_source_rgba(1, 1, 1, .1)
        ctx.fill()
        self.texto(ctx, txt, W / 2, 160, 38, col)

    def subtitulo(self, ctx, f):
        ctx.set_source_rgb(.05, .04, .09)
        ctx.rectangle(0, H - PIE, W, PIE)
        ctx.fill()
        d = dialogo_en(f)
        if not d:
            return
        t0, quien, txt = d
        vis = txt[:max(1, int((f - t0 + 1) * 1.6))]
        col = TIPO[quien]["color"]
        self.texto(ctx, quien, W / 2, H - PIE + 32, 28, col, borde=None)
        tam = 52 if len(txt) < 22 else 44
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL,
                             cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(tam)
        ancho = ctx.text_extents(txt).x_advance
        self.texto(ctx, vis, W / 2 - ancho / 2, H - 20, tam, "#FFFFFF", centro=False)

    # ------------------------------------------------------------- final
    def tarjeta_final(self, ctx, f):
        k = f - F_NEGRO
        ctx.set_source_rgb(.03, .03, .06)
        ctx.paint()
        if k < 8:
            return
        g = cairo.RadialGradient(W / 2, 900, 50, W / 2, 900, 900)
        g.add_color_stop_rgba(0, .2, .15, .35, min(1, (k - 8) / 15))
        g.add_color_stop_rgba(1, .03, .03, .06, 0)
        ctx.set_source(g)
        ctx.paint()
        esc = 1 + max(0, 18 - k) * .03
        ctx.save()
        ctx.translate(W / 2, 330)
        ctx.scale(esc, esc)
        self.texto(ctx, "¿QUIÉN GANA?", 0, 0, 130, "#FFD447", borde=(.35, .1, .05),
                   ancho_b=20)
        ctx.restore()
        for i, (tipo, x, num) in enumerate((("CALMA", 300, "1"), ("ESPERANZA", 780, "2"))):
            if k < 16 + i * 8:
                continue
            rebote = abs(math.sin((f + i * 9) / 7)) * 12
            ctx.save()
            ctx.translate(x - 30, 1150 - rebote)
            ctx.scale(1.7, 1.7)
            ctx.translate(-0, -suelo(0))
            j = self.pose(0, 1.0, 0, 0, None, None)
            if tipo == "ESPERANZA":
                j = self.pose(0, 1.1, 0, 0, None, None)
            self.personaje(ctx, tipo, j, "calma" if tipo == "CALMA" else "esperanza",
                           {"venda": tipo == "CALMA", "flor": 1})
            ctx.restore()
            col = TIPO[tipo]["color"]
            self.texto(ctx, f"{num} · {tipo}", x, 1290, 58, col)
        if k >= 34:
            self.texto(ctx, "COMENTA 1 o 2", W / 2, 1500, 80, "#FFFFFF",
                       alfa=1 if (f // 10) % 2 else .75)
        if k >= 48:
            self.texto(ctx, "¿Quieres la PARTE 2?", W / 2, 1640, 54, "#9BE7FF")
        if k >= 58:
            self.texto(ctx, "Sígueme para no perdértela", W / 2, 1730, 40, "#BBBBCC",
                       borde=None)

    # --------------------------------------------------------------- frame
    def fotograma(self, ctx, f):
        if f >= F_NEGRO:
            self.tarjeta_final(ctx, f)
            return
        ctx.set_source_rgb(.04, .03, .07)
        ctx.paint()
        n = plano_en(f)
        if n:
            ctx.save()
            ctx.translate(0, HEAD)
            ctx.rectangle(0, 0, W, H - HEAD - PIE)
            ctx.clip()
            ctx.scale(2, 2)
            ctx.translate(0, -5)
            self.panel(ctx, n, f)
            ctx.restore()
        else:
            for p in ORDEN:
                x, y = PANEL[p]
                ctx.save()
                ctx.translate(x, y)
                ctx.rectangle(0, 0, PW, PHH - PIE / 2 if y > HEAD else PHH)
                ctx.clip()
                ctx.scale(1, 1)
                self.panel(ctx, p, f)
                ctx.restore()
            ctx.set_source_rgb(.04, .03, .07)
            ctx.set_line_width(8)
            ctx.move_to(W / 2, HEAD)
            ctx.line_to(W / 2, H - PIE)
            ctx.move_to(0, HEAD + PHH)
            ctx.line_to(W, HEAD + PHH)
            ctx.stroke()
        self.cabecera(ctx, f)
        self.subtitulo(ctx, f)
        if f >= F_NEGRO - 3:
            ctx.set_source_rgba(1, 1, 1, .9)
            ctx.paint()


# ================================================================== audio
def lp(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same")


def generar_audio(ruta):
    n = int(F_FIN / FPS * SR) + SR
    L, Rr = np.zeros(n), np.zeros(n)
    PAN = {"PEREZA": -.6, "ANSIEDAD": -.6, "CALMA": -.6, "ORGULLO": .6, "ESPERANZA": .6}
    rng = np.random.default_rng(9)

    def poner(f, sig, p=0.0, seg=None):
        i = int((seg if seg is not None else f / FPS) * SR)
        if i >= n or i < 0:
            return
        s = sig[:n - i]
        L[i:i + len(s)] += s * (1 - p) * .7
        Rr[i:i + len(s)] += s * (1 + p) * .7

    def env(sig, a=.01, r=.1):
        m = len(sig)
        e = np.ones(m)
        na, nr = min(m, int(a * SR)), min(m, int(r * SR))
        e[:na] = np.linspace(0, 1, na)
        e[m - nr:] *= np.linspace(1, 0, nr)
        return sig * e

    def pad(notas, dur, vol=.05):
        s = np.zeros(int(dur * SR))
        for m in notas:
            for det in (-0.12, 0.12):
                s += onda(hz(m + det), dur, "tri", vol)
        return env(lp(s, 6), .25, .4)

    def crack():
        s = ruido(.12, .9, .015, agudo=True, rnd=rng)
        for k in range(5):
            c = ruido(.03, .5, .006, agudo=True, rnd=rng)
            i = int((.02 + k * .018) * SR)
            s[i:i + len(c)] += c[:len(s) - i]
        return s

    def voz(quien, txt, t0):
        base = {"PEREZA": 150, "ORGULLO": 210, "ANSIEDAD": 380, "CALMA": 240,
                "ESPERANZA": 460}[quien]
        for i, ch in enumerate(txt):
            if ch.isalpha() and i % 2 == 0:
                fr = base * (1 + .15 * math.sin(i * 1.7))
                s = onda(fr, .06, "sin", .09, decay=.04) + onda(fr * 2, .06, "tri", .03, decay=.03)
                poner(t0 + i / 1.6, s, PAN[quien])

    # --- claxon (gancho) + camiones bajando + impacto
    for d, notas in ((0, (330, 415)), (8, (330, 415))):
        cl = sum(onda(fr, .35 if d == 0 else .6, "sq", .07, .5) for fr in notas)
        poner(d, env(lp(cl, 8), .01, .05))
    m = int(T_IMP / FPS * SR) + SR
    motor = lp(rng.uniform(-1, 1, m), 120) * 3 * np.linspace(.3, 1, m)
    poner(0, motor * .6)
    poner(T_IMP, bombo(1.0))
    poner(T_IMP, ruido(.7, .5, .2, rnd=rng))
    poner(T_IMP, onda(50, 1.2, "sin", .7, decay=.5))
    poner(T_IMP, onda(1200, .25, "sq", .1, .3, decay=.05) + onda(1750, .25, "sq", .07, .3, decay=.05))

    # --- ritmo constante (La menor) hasta el negro
    acordes = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
    for c in range(0, (F_NEGRO - T_IMP) // 60 + 1):
        f = T_IMP + c * 60
        poner(f, pad([x + 12 for x in acordes[c % 4]], 2.05, .03))
    for f in range(T_IMP, F_NEGRO, 15):
        k = (f - T_IMP) // 15
        raiz = acordes[(k // 4) % 4][0] - 24
        poner(f, onda(hz(raiz), .4, "sin", .35, decay=.3))
        if k % 2 == 0:
            poner(f, bombo(.5))
        else:
            poner(f, caja(.22))
        poner(f, hihat(.05))
        poner(f + 7, hihat(.035))
        if f > 690:
            poner(f + 4, hihat(.04))
            poner(f + 11, hihat(.04))
    # motores de fondo
    m = int((F_NEGRO - T_IMP) / FPS * SR)
    rum = lp(rng.uniform(-1, 1, m), 90) * 2.2
    rum *= 1 + .3 * np.sin(np.arange(m) / SR * 2 * np.pi * 7)
    poner(T_IMP, rum * .5)

    # --- dialogos
    for t0, quien, txt in DIALOGOS:
        voz(quien, txt, t0)

    # --- PEREZA: bostezo + ronquidos
    bost = onda(380, .9, "sin", .12, hasta=180) * (1 + .3 * np.sin(np.arange(int(.9 * SR)) / SR * 40))
    poner(38, env(bost, .05, .3), PAN["PEREZA"])
    for f in range(FUERA["PEREZA"], F_NEGRO, 40):
        ron = lp(rng.uniform(-1, 1, int(.5 * SR)), 30) * 1.5
        ron *= np.sin(np.linspace(0, np.pi, len(ron)))
        poner(f, ron * .25, PAN["PEREZA"])
        poner(f + 18, onda(900, .2, "sin", .03, hasta=1300), PAN["PEREZA"])
    poner(FUERA["PEREZA"], bombo(.6), PAN["PEREZA"])
    poner(FUERA["PEREZA"] + 6, onda(hz(64), .25, "sin", .1, hasta=hz(52)), PAN["PEREZA"])

    # --- ANSIEDAD: latido rapido + temblor
    for f in range(T_IMP + 40, TRANSF_ANS[0], 12):
        poner(f, onda(60, .1, "sin", .3, hasta=40, decay=.05), PAN["ANSIEDAD"])
        poner(f + 3, onda(55, .08, "sin", .22, hasta=40, decay=.04), PAN["ANSIEDAD"])
    # respiracion
    for f in (478, 496):
        r = lp(rng.uniform(-1, 1, int(.7 * SR)), 12)
        r *= np.sin(np.linspace(0, np.pi, len(r))) * .25
        poner(f, r, PAN["ANSIEDAD"])
    # transformacion: subida + destello
    m = int((TRANSF_ANS[1] - TRANSF_ANS[0]) / FPS * SR)
    sub = ruido(m / SR, .3, 99, agudo=True, rnd=rng) * np.linspace(0, 1, m) ** 2
    poner(TRANSF_ANS[0], sub, PAN["ANSIEDAD"])
    for i, nota in enumerate((69, 72, 76, 81, 84, 88)):
        poner(TRANSF_ANS[0] + i * 3, onda(hz(nota), .4, "sin", .08, decay=.3), PAN["ANSIEDAD"])
    poner(TRANSF_ANS[1] - 10, pad([69, 73, 76, 81], 2.5, .05), PAN["ANSIEDAD"])
    poner((TRANSF_ANS[0] + TRANSF_ANS[1]) // 2, bombo(.6))

    # --- rayos X y huesos
    for t0, quien, _ in RAYOS_X:
        p = PAN[quien]
        zap = onda(2200, .5, "sq", .05, .5) * (1 + np.sign(np.sin(np.arange(int(.5 * SR)) / SR * 2 * np.pi * 60)))
        poner(t0, env(zap, .005, .05) * .5, p)
        poner(t0 + 4, crack() * .8, p)
        poner(t0 + 4, onda(90, .3, "sin", .5, hasta=45, decay=.1), p)
        ay = onda(700, .35, "sq", .07, .5, hasta=300)
        poner(t0 + 10, env(lp(ay, 4), .01, .1), p)
        for k in range(3):                                 # estrellitas
            poner(t0 + 14 + k * 4, onda(hz(96 + k * 3), .2, "sin", .05, decay=.12), p)

    # --- ORGULLO cae
    f = FUERA["ORGULLO"]
    poner(f, bombo(.9), PAN["ORGULLO"])
    poner(f, ruido(.6, .4, .2, rnd=rng), PAN["ORGULLO"])
    for i, nota in enumerate((67, 66, 65, 62)):
        poner(f + 8 + i * 6, onda(hz(nota) / 2, .22 if i < 3 else .6, "sq", .05, .4),
              PAN["ORGULLO"])

    # --- ESPERANZA crece
    m = int((CRECE[1] - CRECE[0]) / FPS * SR)
    sw = onda(200, m / SR, "sin", .2, hasta=900) * np.linspace(0, 1, m)
    poner(CRECE[0], sw, PAN["ESPERANZA"])
    poner(CRECE[1], pad([64, 68, 71, 76], 3.0, .06), PAN["ESPERANZA"])
    poner(CRECE[1], bombo(.7))
    for i, nota in enumerate((76, 80, 83, 88)):
        poner(CRECE[1] + i * 3, onda(hz(nota), .5, "sin", .07, decay=.35), PAN["ESPERANZA"])

    # --- tension final
    m = int((F_NEGRO - 770) / FPS * SR)
    sub = ruido(m / SR, .25, 99, agudo=True, rnd=rng) * np.linspace(0, 1, m) ** 2
    poner(770, sub)
    t = 770 / FPS
    while t < F_NEGRO / FPS:
        poner(0, caja(.1 + .25 * (t - 770 / FPS) / 2), seg=t)
        t += 1 / (10 + 14 * (t - 770 / FPS) / 2)
    for a, b, quien in PLANOS:
        if a >= 690:
            poner(a, env(ruido(.15, .12, 9, agudo=True, rnd=rng), .02, .1),
                  PAN["CALMA" if quien == "ANSIEDAD" else quien])
    # corte a negro: silencio + golpe grave
    i0 = int(F_NEGRO / FPS * SR)
    L[i0:] *= 0
    Rr[i0:] *= 0
    poner(F_NEGRO, onda(42, 2.5, "sin", .9, decay=1.0))
    poner(F_NEGRO, bombo(1.0))
    poner(F_NEGRO + 16, pad([57, 60, 64], 3.0, .05))
    for k, x in enumerate((0, 8)):
        poner(F_NEGRO + 16 + x, onda(hz(76 + 7 * k), .15, "sin", .1, decay=.1),
              -.5 if k == 0 else .5)
    poner(F_NEGRO + 34, onda(hz(72), .15, "sq", .08, .25))
    poner(F_NEGRO + 39, onda(hz(79), .35, "sq", .08, .25, decay=.3))

    est = np.stack([L, Rr], axis=1)
    est = np.tanh(est * 1.1)
    est = est / np.max(np.abs(est)) * .8
    est = est[:int(F_FIN / FPS * SR)]
    with wave.open(ruta, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((est * 32767).astype(np.int16).tobytes())


# ================================================================== main
def main():
    p = argparse.ArgumentParser(description="Cuesta arriba (estilo liso)")
    p.add_argument("--salida", default="cuesta_arriba")
    p.add_argument("--fotograma", type=int, help="guarda solo ese fotograma (PNG)")
    a = p.parse_args()
    salida = os.path.abspath(a.salida)
    sup = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(sup)
    esc = Escena()

    if a.fotograma is not None:
        for f in range(a.fotograma + 1):
            esc.simular(f)
        esc.fotograma(ctx, a.fotograma)
        sup.write_to_png(salida + ".png")
        print(salida + ".png")
        return

    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    generar_audio(audio)
    ff = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-i", audio, "-c:v", "libx264", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", salida + ".mp4"], stdin=subprocess.PIPE)
    for f in range(F_FIN):
        esc.simular(f)
        esc.fotograma(ctx, f)
        sup.flush()
        ff.stdin.write(bytes(sup.get_data()))
    ff.stdin.close()
    ff.wait()
    print(f"Video guardado: {salida}.mp4")


if __name__ == "__main__":
    main()
