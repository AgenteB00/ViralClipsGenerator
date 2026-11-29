"""
"¿QUIEN AGUANTA MAS?" EP. 2 - LA INUNDACION (estilo 8 bits).

Los 4 personajes, ahora con fisico atletico y un PODER cada uno, quedan
encerrados en tanques que se llenan de agua:
  MOTIVACION - SUPER VELOCIDAD: nada tan rapido que choca contra el vidrio
               (rayos X: pierna rota) y se queda sin aire.
  EGO        - AURA DE ORO: una burbuja de aire... que pincha su propia
               corona al posar. Se golpea la cabeza (rayos X: craneo).
  ENOJO      - PUNO DE FUEGO: agrieta el vidrio a punetazos, se rompe la mano
               (rayos X) y se queda sin aire.
  DISCIPLINA - RESPIRACION ZEN: gasta el aire muy despacio y, al final,
               GOLPE PRECISO: rompe el vidrio de un solo golpe.
Nadie muere: al final todos aparecen vendados (dibujos animados, sin sangre).

Los personajes se dibujan con un esqueleto animado (pose por angulos) a baja
resolucion y sin suavizado, y se amplian x4: aspecto pixel con movimiento fluido.

Uso:
    python inundacion.py                    # video completo
    python inundacion.py --fotograma 300    # solo un fotograma (PNG)
    python inundacion.py --disenos          # hoja de personajes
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

LW, LH, ESC = 270, 480, 4               # lienzo pixel -> 1080x1920
FPS, SR = 30, 44100
HEAD, PIE = 44, 44
PW, PH = 135, 196
PANEL = {"ENOJO": (0, HEAD), "DISCIPLINA": (135, HEAD),
         "MOTIVACION": (0, HEAD + PH), "EGO": (135, HEAD + PH)}
ORDEN = ["ENOJO", "DISCIPLINA", "MOTIVACION", "EGO"]
SUELO, TECHO, PARED_D = 180, 12, 129


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def suave(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def kf(puntos, n):
    xs, ys = zip(*puntos)
    return float(np.interp(n, xs, ys))


def d(a):
    """Direccion de un angulo (0 = abajo, 90 = derecha, 180 = arriba)."""
    r = math.radians(a)
    return math.sin(r), math.cos(r)


CONT = rgb("#1B1424")
PJ = {
    "ENOJO": {"piel": "#D64A3A", "sombra": "#9E2A24", "pelo": "#F5821F",
              "short": "#26212E", "camisa": None, "acento": "#FF5A3C"},
    "DISCIPLINA": {"piel": "#A5683F", "sombra": "#744425", "pelo": "#1E1A24",
                   "short": "#F4F4F4", "pantalon": True, "camisa": "gi",
                   "acento": "#4C8DFF"},
    "MOTIVACION": {"piel": "#F6C8A0", "sombra": "#D9966A", "pelo": "#FFD84A",
                   "short": "#2F6FD6", "camisa": "tirantes", "acento": "#FF9A2E"},
    "EGO": {"piel": "#F2B983", "sombra": "#C98A55", "pelo": "#4F1F7A",
            "short": "#8A3CC4", "camisa": None, "acento": "#C77DFF",
            "musculo": 1.25},
}

# ------------------------------------------------------------------ tiempos
LLENO = 45                              # el agua cubre las cabezas
KO = {"MOTIVACION": 125, "ENOJO": 520, "EGO": 645}
RX = [(105, "MOTIVACION", "pierna"), (336, "ENOJO", "mano"),
      (628, "EGO", "craneo")]
DRX = 16
GOLPES_ENOJO = [300, 318, 336, 360, 380, 480, 495, 505]
F_GOLPE = 750                           # Disciplina rompe el vidrio
F_GRUPO, F_CTA, F_FIN = 800, 890, 975
PODER = [(55, "MOTIVACION", "¡SÚPER VELOCIDAD!"), (180, "EGO", "¡AURA DE ORO!"),
         (284, "ENOJO", "¡PUÑO DE FUEGO!"), (405, "DISCIPLINA", "RESPIRACIÓN ZEN"),
         (725, "DISCIPLINA", "¡GOLPE PRECISO!")]
PLANOS = [(48, 130, "MOTIVACION"), (170, 250, "EGO"), (280, 370, "ENOJO"),
          (400, 470, "DISCIPLINA"), (470, 540, "ENOJO"), (570, 650, "EGO"),
          (680, F_GRUPO, "DISCIPLINA")]
DIALOGOS = [
    (12, "EGO", "¿Agua? Qué vulgar."),
    (50, "MOTIVACION", "¡Voy a romper el récord!"),
    (88, "MOTIVACION", "¡MÁS RÁPIDO!"),
    (122, "MOTIVACION", "Mi... pierna..."),
    (182, "EGO", "Yo respiro lujo."),
    (215, "ENOJO", "¡¿Quién abrió el agua?!"),
    (288, "ENOJO", "¡Te voy a romper, vidrio!"),
    (354, "ENOJO", "¡No me importa!"),
    (410, "DISCIPLINA", "Menos prisa. Menos aire."),
    (498, "ENOJO", "Aún... puedo..."),
    (575, "EGO", "Miren estos músculos."),
    (617, "EGO", "¿Eh? ¡MI BURBUJA!"),
    (705, "DISCIPLINA", "Ahora."),
    (782, "DISCIPLINA", "Paso a paso."),
]
AIRE = {
    "MOTIVACION": [(0, 100), (LLENO, 100), (100, 40), (125, 0)],
    "EGO": [(0, 100), (LLENO, 100), (170, 92), (615, 80), (640, 0)],
    "ENOJO": [(0, 100), (LLENO, 100), (280, 82), (340, 45), (470, 12), (520, 0)],
    "DISCIPLINA": [(0, 100), (LLENO, 100), (660, 40), (720, 9), (750, 5)],
}


def plano_en(f):
    for a, b, n in PLANOS:
        if a <= f < b:
            return n
    return None


def dialogo_en(f):
    act = None
    for t, n, txt in DIALOGOS:
        if t <= f < t + 42:
            act = (t, n, txt)
    return act


# =================================================================== RIG
class Rig:
    """Esqueleto: pelvis + angulos absolutos de brazos/piernas."""

    def __init__(self, x, y, s=1.0, torso=0.0, brazos=((-8, -4), (8, 4)),
                 piernas=((-5, 0), (5, 0))):
        self.s = s
        u = (math.sin(math.radians(torso)), -math.cos(math.radians(torso)))
        r = (math.cos(math.radians(torso)), math.sin(math.radians(torso)))
        self.u, self.r, self.torso = u, r, torso
        P = (x, y)
        self.P = P

        def mas(p, v, k):
            return (p[0] + v[0] * k * s, p[1] + v[1] * k * s)

        self.cuello = mas(P, u, 21)
        self.cabeza = mas(self.cuello, u, 7)
        self.hombro = [mas(mas(P, u, 19), r, -10), mas(mas(P, u, 19), r, 10)]
        self.cadera = [mas(P, r, -4.5), mas(P, r, 4.5)]
        self.codo, self.mano, self.rodilla, self.pie = [], [], [], []
        for i in range(2):
            a1, a2 = brazos[i]
            e = mas(self.hombro[i], d(a1), 12)
            self.codo.append(e)
            self.mano.append(mas(e, d(a2), 11))
            l1, l2 = piernas[i]
            k = mas(self.cadera[i], d(l1), 16)
            self.rodilla.append(k)
            self.pie.append(mas(k, d(l2), 15))


def poligono(ctx, pts):
    ctx.new_path()
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.close_path()


def segmento(ctx, a, b, w0, w1):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1
    nx, ny = -dy / n, dx / n
    poligono(ctx, [(a[0] + nx * w0 / 2, a[1] + ny * w0 / 2),
                   (b[0] + nx * w1 / 2, b[1] + ny * w1 / 2),
                   (b[0] - nx * w1 / 2, b[1] - ny * w1 / 2),
                   (a[0] - nx * w0 / 2, a[1] - ny * w0 / 2)])


def circulo(ctx, c, r):
    ctx.new_path()
    ctx.arc(c[0], c[1], max(.6, r), 0, 2 * math.pi)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


class Dibujo:
    def __init__(self):
        self.rnd = random.Random(4)

    # -------------------------------------------------------- personaje
    def personaje(self, ctx, nombre, rig, f, cara="normal", extra=None):
        extra = extra or {}
        p = PJ[nombre]
        s = rig.s
        m = p.get("musculo", 1.0)
        piel, sombra = rgb(p["piel"]), rgb(p["sombra"])
        short = rgb(p["short"])
        pantalon = p.get("pantalon")

        # capa de Ego (detras)
        if nombre == "EGO" and not extra.get("sin_capa"):
            ond = math.sin(f / 6) * 3 * s
            hl, hr = rig.hombro
            pie_y = max(rig.pie[0][1], rig.pie[1][1]) - 4 * s
            poligono(ctx, [hl, hr, (hr[0] + 7 * s + ond, pie_y),
                           (hl[0] - 7 * s + ond * .5, pie_y + 2 * s)])
            ctx.set_source_rgb(*rgb("#B8242A"))
            ctx.fill_preserve()
            ctx.set_source_rgb(*CONT)
            ctx.set_line_width(1)
            ctx.stroke()

        partes = []                 # (tipo, datos, color) en orden de dibujo

        def pierna(i):
            c, k, pi = rig.cadera[i], rig.rodilla[i], rig.pie[i]
            col_m = short if pantalon else piel
            partes.append(("seg", (c, k, 7.5 * s * m, 5 * s * m), col_m))
            partes.append(("circ", (lerp(c, k, .35), 3.6 * s * m), col_m))
            partes.append(("seg", (k, pi, 5 * s * m, 3.4 * s), col_m))
            partes.append(("circ", (lerp(k, pi, .3), 2.7 * s * m), col_m))
            if not pantalon:                                 # short
                partes.append(("seg", (c, lerp(c, k, .55), 7.8 * s * m, 6.6 * s * m),
                               short))
            zap = rgb("#F4F4F4") if nombre == "MOTIVACION" else (
                piel if nombre == "DISCIPLINA" else rgb("#26212E"))
            partes.append(("circ", ((pi[0] + 1.2 * s, pi[1]), 2.6 * s), zap))
            if extra.get("yeso_pierna") and i == 1:
                partes.append(("seg", (lerp(k, pi, .1), pi, 6 * s, 5 * s),
                               rgb("#F4F4F4")))

        def brazo(i):
            h, e, mn = rig.hombro[i], rig.codo[i], rig.mano[i]
            partes.append(("seg", (h, e, 5.6 * s * m, 4.6 * s * m), piel))
            partes.append(("circ", (lerp(h, e, .45), 3.1 * s * m), piel))
            partes.append(("seg", (e, mn, 4.6 * s * m, 3.6 * s), piel))
            partes.append(("circ", (lerp(e, mn, .25), 2.5 * s * m), piel))
            mano_col = piel
            if extra.get("yeso_mano") and i == 1:
                mano_col = rgb("#F4F4F4")
            partes.append(("circ", (mn, 2.7 * s * (1.25 if extra.get("yeso_mano") and i == 1 else 1)),
                           mano_col))
            if nombre == "ENOJO":                             # munequera
                partes.append(("seg", (lerp(e, mn, .62), lerp(e, mn, .8), 4.4 * s, 4 * s),
                               rgb("#26212E")))

        for i in (0, 1):
            pierna(i)
        # torso
        P, u, r = rig.P, rig.u, rig.r

        def T(x, y):
            return (P[0] + (r[0] * x + u[0] * y) * s, P[1] + (r[1] * x + u[1] * y) * s)
        torso_pts = [T(-5.5, -1), T(-5.8, 8), T(-8.5 * m, 13), T(-10.5 * m, 18.5),
                     T(-3, 21.5), T(3, 21.5), T(10.5 * m, 18.5), T(8.5 * m, 13),
                     T(5.8, 8), T(5.5, -1)]
        camisa = p.get("camisa")
        col_t = piel
        if camisa == "gi":
            col_t = rgb("#F4F4F4")
        elif camisa == "tirantes":
            col_t = rgb("#F5821F")
        partes.append(("poly", torso_pts, col_t))
        partes.append(("circ", (rig.hombro[0], 3.4 * s * m), piel))
        partes.append(("circ", (rig.hombro[1], 3.4 * s * m), piel))
        for i in (0, 1):
            brazo(i)
        partes.append(("seg", (rig.cuello, T(0, 19), 4.5 * s, 5 * s), piel))
        partes.append(("circ", (rig.cabeza, (6.6 if cara == "inflada" else 5.8) * s), piel))

        # 1) silueta (contorno) 2) relleno
        for tipo, datos, col in partes:
            self._forma(ctx, tipo, datos)
            ctx.set_source_rgb(*CONT)
            ctx.set_line_width(2)
            ctx.fill_preserve()
            ctx.stroke()
        for tipo, datos, col in partes:
            self._forma(ctx, tipo, datos)
            ctx.set_source_rgb(*col)
            ctx.fill()

        # detalles del torso
        ctx.set_line_width(1)
        if camisa is None:                                   # abdominales
            ctx.set_source_rgb(*sombra)
            for y in (10.5, 7, 3.5):
                for x in (-1.8, 1.8):
                    a = T(x - .9, y)
                    ctx.rectangle(round(a[0]), round(a[1]), max(1, 1.4 * s), max(1, s))
            ctx.fill()
            for lado in (-1, 1):                              # pectorales
                a, b = T(lado * 8 * m, 14.5), T(0, 13)
                ctx.move_to(*a)
                ctx.line_to(*b)
            ctx.stroke()
        elif camisa == "gi":                                  # V del kimono
            poligono(ctx, [T(-3, 21.5), T(3, 21.5), T(0, 11)])
            ctx.set_source_rgb(*piel)
            ctx.fill()
            ctx.set_source_rgb(*rgb("#B4BCC6"))
            for lado in (-1, 1):
                ctx.move_to(*T(lado * 3.5, 21.5))
                ctx.line_to(*T(0, 10))
            ctx.stroke()
        elif camisa == "tirantes":                            # rayo
            poligono(ctx, [T(1, 17), T(-2.5, 10), T(.5, 10), T(-1.5, 4),
                           T(3, 12), T(0, 12)])
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
        # cinturon
        cin = {"DISCIPLINA": "#1B1424", "EGO": "#FFD84A"}.get(nombre)
        if cin:
            segmento(ctx, T(-5.8, 1.5), T(5.8, 1.5), 2.4 * s, 2.4 * s)
            ctx.set_source_rgb(*rgb(cin))
            ctx.fill()
        if nombre == "EGO":                                   # cadena de oro
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.move_to(*T(-4, 20))
            ctx.curve_to(*T(-3, 15), *T(3, 15), *T(4, 20))
            ctx.stroke()
            circulo(ctx, T(0, 15.2), 1.3 * s)
            ctx.fill()
        self.cabeza(ctx, nombre, rig, f, cara, extra)

    @staticmethod
    def _forma(ctx, tipo, datos):
        if tipo == "seg":
            segmento(ctx, *datos)
        elif tipo == "circ":
            circulo(ctx, *datos)
        else:
            poligono(ctx, datos)

    def cabeza(self, ctx, nombre, rig, f, cara, extra):
        s = rig.s
        cx, cy = rig.cabeza
        ctx.save()
        ctx.translate(cx, cy)
        ctx.rotate(math.radians(rig.torso))
        ctx.scale(s, s)
        osc = CONT
        p = PJ[nombre]
        # pelo
        if nombre == "ENOJO":
            fl = [(-5, -2), (-4.5, -9 - 2 * math.sin(f / 2)), (-2, -4),
                  (0, -11 - 2 * math.sin(f / 2 + 1)), (2, -4),
                  (4.5, -9 - 2 * math.sin(f / 2 + 2)), (5, -2)]
            poligono(ctx, fl)
            ctx.set_source_rgb(*rgb("#F5821F"))
            ctx.fill()
            poligono(ctx, [(-3, -3), (0, -7 - math.sin(f / 2)), (3, -3)])
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
        elif nombre == "MOTIVACION":
            ctx.new_path()
            ctx.arc(0, -.5, 6.2, math.pi, 2 * math.pi)
            ctx.close_path()
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
            for pts in ([(-6, -2), (-12, -6), (-4, -5)], [(-5, -4), (-10, -11), (-1, -6)],
                        [(-2, -6), (-5, -13), (2, -6)], [(1, -6), (1, -12), (5, -4)]):
                poligono(ctx, pts)
                ctx.set_source_rgb(*rgb("#FFD84A"))
                ctx.fill()
            ctx.set_source_rgb(*rgb("#C48A12"))
            ctx.set_line_width(.8)
            ctx.move_to(-8, -7)
            ctx.line_to(-2, -5)
            ctx.move_to(-3, -10)
            ctx.line_to(0, -6)
            ctx.stroke()
            ctx.rectangle(-6, -3.5, 12, 1.6)
            ctx.set_source_rgb(*rgb("#E2382D"))
            ctx.fill()
        else:
            ctx.new_path()
            ctx.arc(0, -.5, 6, math.pi, 2 * math.pi)
            ctx.close_path()
            ctx.set_source_rgb(*rgb(p["pelo"]))
            ctx.fill()
        if nombre == "DISCIPLINA":                           # cinta azul
            ctx.rectangle(-6, -3, 12, 1.8)
            ctx.set_source_rgb(*rgb("#2F6FD6"))
            ctx.fill()
            ond = math.sin(f / 5) * 1.5
            poligono(ctx, [(-5.5, -3), (-11, -4 + ond), (-12, -2 + ond), (-5.5, -1.5)])
            ctx.fill()
        if nombre == "EGO" and not extra.get("sin_corona"):
            poligono(ctx, [(-4.5, -5), (-4.5, -10), (-2.3, -7), (0, -11.5),
                           (2.3, -7), (4.5, -10), (4.5, -5)])
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
        # cara
        ctx.set_source_rgb(*osc)
        if cara == "ko":
            for x in (-2.3, 2.3):
                ctx.move_to(x - 1.3, -1.3)
                ctx.line_to(x + 1.3, 1.3)
                ctx.move_to(x + 1.3, -1.3)
                ctx.line_to(x - 1.3, 1.3)
            ctx.set_line_width(.9)
            ctx.stroke()
            circulo(ctx, (0, 3), 1.3)
            ctx.fill()
        elif cara == "zen":
            ctx.set_line_width(.9)
            for x in (-2.3, 2.3):
                ctx.move_to(x - 1.3, 0)
                ctx.line_to(x + 1.3, 0)
            ctx.stroke()
            ctx.move_to(-1.2, 3)
            ctx.line_to(1.2, 3)
            ctx.stroke()
        else:
            for x in (-2.3, 2.3):
                ctx.rectangle(x - .6, -.9, 1.3, 1.6)
            ctx.fill()
            if cara in ("enojo", "inflada", "esfuerzo"):
                ctx.set_line_width(.9)
                ctx.move_to(-3.6, -2.8)
                ctx.line_to(-1.2, -1.8)
                ctx.move_to(3.6, -2.8)
                ctx.line_to(1.2, -1.8)
                ctx.stroke()
            if cara == "inflada":                            # aguanta el aire
                ctx.set_source_rgb(*rgb("#F28B8B"))
                for x in (-3.8, 3.8):
                    circulo(ctx, (x, 2.2), 1.6)
                    ctx.fill()
                ctx.set_source_rgb(*osc)
                ctx.rectangle(-1, 2.8, 2, .9)
                ctx.fill()
            elif cara == "grito":
                circulo(ctx, (0, 3), 1.8)
                ctx.fill()
            else:
                ctx.rectangle(-1.5, 2.8, 3, .9)
                ctx.fill()
        if nombre == "EGO" and cara not in ("ko",):          # gafas de sol
            ctx.set_source_rgb(*rgb("#26212E"))
            ctx.rectangle(-5, -1.6, 10, 2.6)
            ctx.fill()
            ctx.set_source_rgb(1, 1, 1)
            ctx.rectangle(-3.8, -1.2, 1, .8)
            ctx.fill()
        if extra.get("venda_cabeza"):
            ctx.rectangle(-6, -4.5, 12, 2.2)
            ctx.set_source_rgb(*rgb("#F4F4F4"))
            ctx.fill()
        ctx.restore()

    # ---------------------------------------------------------- rayos X
    def rayos_x(self, ctx, rig, k, hueso):
        s = rig.s
        ctx.set_source_rgba(.02, .07, .2, .86)
        ctx.rectangle(0, 0, PW, PH)
        ctx.fill()
        bl = (.85, .97, 1)
        ctx.set_line_width(max(1, 2.2 * s))
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        roto_pt = None

        def hueso_seg(a, b, roto):
            nonlocal roto_pt
            ctx.set_source_rgb(*bl)
            if roto and k >= 4:
                sep = min(1, (k - 4) / 4) * 2.2 * s
                mx, my = lerp(a, b, .5)
                dx, dy = b[0] - a[0], b[1] - a[1]
                n = math.hypot(dx, dy) or 1
                ux, uy = dx / n, dy / n
                ctx.move_to(*a)
                ctx.line_to(mx - ux * sep, my - uy * sep)
                ctx.move_to(mx + ux * sep, my + uy * sep + sep * .5)
                ctx.line_to(*b)
                ctx.stroke()
                roto_pt = (mx, my)
            else:
                ctx.move_to(*a)
                ctx.line_to(*b)
                ctx.stroke()
        P, u, r = rig.P, rig.u, rig.r
        for i in (0, 1):
            hueso_seg(rig.cadera[i], rig.rodilla[i], False)
            hueso_seg(rig.rodilla[i], rig.pie[i], hueso == "pierna" and i == 1)
            hueso_seg(rig.hombro[i], rig.codo[i], False)
            hueso_seg(rig.codo[i], rig.mano[i], hueso == "mano" and i == 1)
        hueso_seg(P, rig.cuello, False)
        for k2 in (14, 11, 8):                                 # costillas
            c = (P[0] + u[0] * k2 * s, P[1] + u[1] * k2 * s)
            ctx.move_to(c[0] - r[0] * 7 * s, c[1] - r[1] * 7 * s)
            ctx.line_to(c[0] + r[0] * 7 * s, c[1] + r[1] * 7 * s)
        ctx.stroke()
        circulo(ctx, rig.cabeza, 5 * s)                         # craneo
        ctx.fill()
        ctx.set_source_rgb(.02, .07, .2)
        for x in (-2, 2):
            circulo(ctx, (rig.cabeza[0] + x * s, rig.cabeza[1]), 1.2 * s)
            ctx.fill()
        if hueso == "craneo" and k >= 4:
            cx, cy = rig.cabeza
            ctx.set_line_width(max(1, s))
            ctx.move_to(cx - 1 * s, cy - 5 * s)
            ctx.line_to(cx + .5 * s, cy - 3 * s)
            ctx.line_to(cx - .8 * s, cy - 1.8 * s)
            ctx.line_to(cx + 1 * s, cy - .5 * s)
            ctx.stroke()
            roto_pt = (cx, cy - 4 * s)
        if roto_pt and k < 10:
            rg = cairo.RadialGradient(*roto_pt, 0, *roto_pt, 10 * s)
            rg.add_color_stop_rgba(0, 1, .3, .2, .9)
            rg.add_color_stop_rgba(1, 1, .3, .2, 0)
            ctx.set_source(rg)
            circulo(ctx, roto_pt, 10 * s)
            ctx.fill()
        if k >= 4:
            tam = 16 + 5 * suave((k - 4) / 3)
            x = PW / 2
            y = max(56, (roto_pt or rig.P)[1] - 26)
            texto(ctx, "¡CRACK!", x, y, tam, "#FFE14A", borde="#8E1B1F")

    # ---------------------------------------------------- hoja de disenos
    def hoja(self, ruta):
        sup = cairo.ImageSurface(cairo.FORMAT_RGB24, 270, 150)
        ctx = cairo.Context(sup)
        pixel(ctx)
        ctx.set_source_rgb(*rgb("#1E1A36"))
        ctx.paint()
        poses = [dict(), dict(brazos=((-95, 165), (95, 195))),
                 dict(brazos=((-60, -110), (60, 110)), piernas=((-15, 5), (15, -5)))]
        for i, n in enumerate(ORDEN):
            for j, pz in enumerate(poses):
                x = 22 + i * 66 + j * 0
                if j:
                    continue
                rig = Rig(x + 12, 70, 1.4, **pz)
                self.personaje(ctx, n, rig, 0, "normal")
                texto(ctx, n, x + 12, 140, 9, PJ[n]["acento"])
        sup.write_to_png(ruta)


# ------------------------------------------------------------------ texto
def pixel(ctx):
    ctx.set_antialias(cairo.ANTIALIAS_NONE)
    fo = cairo.FontOptions()
    fo.set_antialias(cairo.ANTIALIAS_NONE)
    fo.set_hint_style(cairo.HINT_STYLE_FULL)
    ctx.set_font_options(fo)


def texto(ctx, s, x, y, tam, color, borde="#1B1424", centro=True, alfa=1.0):
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(tam)
    ext = ctx.text_extents(s)
    x0 = round(x - ext.x_advance / 2) if centro else round(x)
    y0 = round(y)
    if borde:
        ctx.set_source_rgba(*rgb(borde), alfa)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
            ctx.move_to(x0 + dx, y0 + dy)
            ctx.show_text(s)
    ctx.set_source_rgba(*(rgb(color) if isinstance(color, str) else color), alfa)
    ctx.move_to(x0, y0)
    ctx.show_text(s)
    return ext.x_advance


# ================================================================= ESCENA
class Episodio(Dibujo):
    def __init__(self):
        super().__init__()
        self.part = {n: [] for n in ORDEN}

    # --------------------------------------------------------- estado
    def aire(self, n, f):
        return max(0.0, kf(AIRE[n], f))

    def nivel_agua(self, n, f):
        nivel = SUELO - (SUELO - TECHO + 2) * suave(f / LLENO)
        if n == "DISCIPLINA" and f >= F_GOLPE:
            nivel = TECHO + (SUELO + 4 - TECHO) * suave((f - F_GOLPE) / 22)
        return nivel

    def pose(self, n, f):
        """Devuelve (rig, cara, extra) del personaje n en el fotograma f."""
        flota = f >= LLENO - 8
        bob = math.sin(f / 14 + ORDEN.index(n)) * 2.5
        pat = math.sin(f / 5 + ORDEN.index(n)) * 14
        de_pie = dict(brazos=((-12, -6), (12, 6)), piernas=((-5, 0), (5, 0)))
        flotando = dict(brazos=((-60 + pat * .4, -100), (60 - pat * .4, 100)),
                        piernas=((-12 + pat * .5, -4), (12 - pat * .5, 4)))
        x0 = 62
        cara = "inflada" if f >= LLENO - 6 else ("normal" if f < LLENO - 16 else "esfuerzo")
        extra = {}
        ko = KO.get(n)
        if ko is not None and f >= ko:                       # K.O. flotando
            t = f - ko
            y = max(TECHO + 14, 120 - t * .6) + bob * .4
            rig = Rig(x0 + 8, y, 1, torso=-100 + math.sin(t / 12) * 6,
                      brazos=((-5, 8), (10, 20)), piernas=((-25, -10), (-5, 5)))
            if n == "EGO":
                extra["sin_corona"] = True
            return rig, "ko", extra
        if not flota:
            mira_arriba = f > 15
            return Rig(x0, SUELO - 31, 1, **de_pie), ("grito" if mira_arriba and f < LLENO - 16 else cara), extra

        if n == "MOTIVACION":
            if 50 <= f < 100:                                # super velocidad
                t = (f - 50) / 50
                ang = t * t * 9 * math.pi
                cx, cy = 67 + 30 * math.cos(ang), 112 + 26 * math.sin(ang)
                giro = math.degrees(ang) + 180
                bra = f * 40
                return Rig(cx, cy, 1, torso=giro, brazos=((bra, bra), (bra + 180, bra + 180)),
                           piernas=((giro + 180 + pat, giro + 180), (giro + 180 - pat, giro + 180))), "esfuerzo", extra
            if 100 <= f < 105:                               # se lanza al vidrio
                t = (f - 100) / 5
                return Rig(70 + 45 * t, 110, 1, torso=90, brazos=((90, 90), (100, 100)),
                           piernas=((-90, -90), (-80, -80))), "esfuerzo", extra
            if 105 <= f < KO["MOTIVACION"]:                   # rebota, dolor
                t = (f - 105) / 20
                return Rig(110 - 25 * t, 112, 1, torso=60 - 40 * t,
                           brazos=((-30, -60), (30, 70)), piernas=((-20, -10), (40, 80))), "grito", extra
        if n == "EGO":
            burbuja = 180 <= f < 615
            extra["burbuja"] = burbuja
            if 575 <= f < 615:                                 # posa
                return Rig(x0, 116 + bob * .5, 1, brazos=((-95, 165), (95, 195)),
                           piernas=((-8, 0), (8, 0))), "normal", extra
            if 615 <= f < 628:                                 # panico, sube
                t = (f - 615) / 13
                return Rig(x0, 116 - 76 * t, 1, torso=math.sin(f) * 10,
                           brazos=((-150 + pat * 2, -170), (150 - pat * 2, 170)),
                           piernas=((-20 + pat, 0), (20 - pat, 0))), "grito", extra
            if 628 <= f < KO["EGO"]:
                return Rig(x0, TECHO + 30, 1, torso=10, brazos=((-40, -20), (40, 20)),
                           piernas=((-10, 0), (10, 0))), "grito", extra
            if burbuja:
                return Rig(x0, 116 + bob, 1, brazos=((-35, 60), (35, -60)),
                           piernas=((-8 + pat * .3, 0), (8 - pat * .3, 0))), "normal", extra
            return Rig(x0, 116 + bob, 1, **flotando), cara, extra
        if n == "ENOJO":
            cerca = f >= 270
            x = x0 + (28 if cerca else 0)
            golpe = next((g for g in GOLPES_ENOJO if 0 <= f - g < 6), None)
            if cerca:
                roto = f >= RX[1][0] + 6
                brazo_d = (90, 90) if golpe is not None and not (roto and golpe > 340) else (40, 150)
                brazo_i = (-40, 150)
                if golpe is not None and roto and golpe > 340:
                    brazo_i = (75, 80)
                if roto:
                    extra["yeso_mano"] = f >= 700
                    brazo_d = (30, 10) if golpe is None or golpe <= 340 else brazo_d
                extra["fuego"] = 284 <= f < 470
                return Rig(x, 116 + bob * .5, 1, torso=8,
                           brazos=(brazo_i, brazo_d), piernas=((-15 + pat * .3, -5), (20, 10))), "enojo", extra
            return Rig(x, 116 + bob, 1, **flotando), "enojo", extra
        if n == "DISCIPLINA":
            if f >= F_GOLPE:                                  # cae, aterriza, gana
                t = f - F_GOLPE
                y = min(SUELO - 31, 116 + t * 2.5)
                if t > 32:
                    return Rig(x0, SUELO - 31, 1, brazos=((-40, 40), (170, 180)),
                               piernas=((-8, 0), (8, 0))), "normal", extra
                return Rig(x0, y, 1, brazos=((90, 90), (-40, -20)),
                           piernas=((-15, 10), (15, -10))), "esfuerzo", extra
            if f >= 700:                                      # golpe preciso
                k = (f - 700) / 50
                return Rig(x0 + 10 * suave(k), 116, 1, torso=6 * suave(k),
                           brazos=((-60, -150), (60 + 30 * suave(k), 120 - 30 * suave(k))),
                           piernas=((-20, 15), (25, 0))), "esfuerzo", extra
            if f >= 60:                                       # meditacion
                return Rig(x0, 116 + bob * .6, 1, brazos=((-28, 150), (28, 210)),
                           piernas=((-78, 80), (78, -80))), "zen", extra
        return Rig(x0, 116 + bob, 1, **flotando), cara, extra

    # ----------------------------------------------------------- panel
    def panel(self, ctx, n, f):
        acento = PJ[n]["acento"]
        # fondo: tanque de azulejos
        ctx.set_source_rgb(*rgb("#2A2440"))
        ctx.rectangle(0, 0, PW, PH)
        ctx.fill()
        ctx.set_source_rgb(*rgb("#332C4E"))
        for y in range(0, PH, 12):
            for x in range(-(y // 12 % 2) * 6, PW, 12):
                ctx.rectangle(x + 1, y + 1, 10, 10)
        ctx.fill()
        ctx.set_source_rgb(*rgb("#1A1528"))
        ctx.rectangle(0, SUELO, PW, PH - SUELO)
        ctx.fill()
        # tuberia que echa agua
        ctx.set_source_rgb(*rgb("#6B7080"))
        ctx.rectangle(4, TECHO - 2, 18, 8)
        ctx.fill()
        nivel = self.nivel_agua(n, f)
        if f < LLENO + 10:
            ctx.set_source_rgba(.5, .8, 1, .85)
            ctx.rectangle(9, TECHO + 6, 8, nivel - TECHO - 6)
            ctx.fill()

        rig, cara, extra = self.pose(n, f)
        self.agua(ctx, n, f, nivel, fondo=True)
        # aura / poderes detras del personaje
        if n == "DISCIPLINA" and 405 <= f < F_GOLPE and f >= 60:
            a = .25 + .1 * math.sin(f / 8) + (.4 * suave((f - 700) / 40) if f >= 700 else 0)
            rg = cairo.RadialGradient(*rig.P, 4, *rig.P, 40)
            rg.add_color_stop_rgba(0, .4, .7, 1, a)
            rg.add_color_stop_rgba(1, .4, .7, 1, 0)
            ctx.set_source(rg)
            circulo(ctx, rig.P, 40)
            ctx.fill()
        if n == "MOTIVACION" and 50 <= f < 105:                # estela de velocidad
            ctx.set_source_rgba(1, .85, .3, .5)
            ctx.set_line_width(2)
            ctx.new_path()
            ctx.arc(67, 112, 30, 0, 2 * math.pi)
            ctx.stroke()
        self.personaje(ctx, n, rig, f, cara, extra)
        if extra.get("burbuja"):                               # aura de oro
            cx, cy = rig.cabeza
            ctx.set_source_rgba(1, .85, .3, .25)
            circulo(ctx, (cx, cy), 12)
            ctx.fill()
            ctx.set_source_rgba(1, .9, .4, .9)
            ctx.set_line_width(1)
            ctx.new_path()
            ctx.arc(cx, cy, 12, 0, 2 * math.pi)
            ctx.stroke()
            ctx.set_source_rgb(1, 1, 1)
            ctx.rectangle(cx - 7, cy - 8, 2, 2)
            ctx.fill()
        if extra.get("fuego"):                                 # punos de fuego
            for mn in rig.mano:
                for k in range(3):
                    r = 3.5 + k * 1.3 + math.sin(f * 1.7 + k) * .8
                    ctx.set_source_rgba(*((1, .85, .3), (1, .5, .15), (.9, .2, .1))[k], .7 - k * .2)
                    circulo(ctx, mn, r)
                    ctx.fill()
        if n == "DISCIPLINA" and 700 <= f < F_GOLPE:          # energia en la mano
            mn = rig.mano[1]
            k = suave((f - 700) / 45)
            ctx.set_source_rgba(.5, .8, 1, .4 + .5 * k)
            circulo(ctx, mn, 2 + 6 * k + math.sin(f) * .8)
            ctx.fill()
            ctx.set_source_rgba(1, 1, 1, .9)
            circulo(ctx, mn, 1 + 2 * k)
            ctx.fill()

        self.agua(ctx, n, f, nivel, fondo=False)
        # vidrio y grietas
        ctx.set_source_rgba(.75, .9, 1, .35)
        ctx.rectangle(PARED_D, TECHO - 2, 3, SUELO - TECHO + 2)
        ctx.fill()
        if n == "ENOJO":
            grietas = sum(1 for g in GOLPES_ENOJO if f >= g + 2)
            self.grietas(ctx, (PARED_D, 112), grietas)
        if n == "DISCIPLINA" and f >= F_GOLPE:
            ctx.set_source_rgb(*rgb("#2A2440"))
            ctx.rectangle(PARED_D, TECHO - 2, 6, SUELO - TECHO + 2)
            ctx.fill()

        # rayos X
        rx = next(((t0, h) for t0, p, h in RX if p == n and t0 <= f < t0 + DRX), None)
        if rx:
            self.rayos_x(ctx, rig, f - rx[0], rx[1])
        self.dibujar_particulas(ctx, n)
        # interfaz
        self.medidor(ctx, n, f, acento)
        for t0, quien, txt in PODER:
            if quien == n and t0 <= f < t0 + 30:
                esc = 13 if f - t0 > 2 else 16
                ctx.set_source_rgba(.05, .04, .1, .8)
                ctx.rectangle(2, 58, PW - 4, 22)
                ctx.fill()
                texto(ctx, txt, PW / 2, 74, esc if len(txt) < 14 else 11, acento)
        ko = KO.get(n)
        if ko is not None and f >= ko + 4:
            ctx.set_source_rgba(.02, .02, .06, min(.45, (f - ko) / 40))
            ctx.rectangle(0, 0, PW, PH)
            ctx.fill()
            crece = max(0, 5 - (f - ko - 4))
            ctx.set_source_rgb(*rgb("#B3121F"))
            ctx.rectangle(30 - crece * 2, 84 - crece, 75 + crece * 4, 26 + crece * 2)
            ctx.fill()
            texto(ctx, "K.O.", PW / 2, 104, 20 + crece, "#FFFFFF", borde="#5A0A10")
        if n == "DISCIPLINA" and KO["EGO"] <= f < 680 and (f // 5) % 2:
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.set_line_width(2)
            ctx.rectangle(1, 1, PW - 2, PH - 2)
            ctx.stroke()

    def agua(self, ctx, n, f, nivel, fondo):
        if nivel >= SUELO:
            return
        olas = [(x, nivel + math.sin(x / 9 + f / 6) * 1.5) for x in range(0, PW + 6, 6)]
        ctx.new_path()
        ctx.move_to(0, SUELO)
        for x, y in olas:
            ctx.line_to(x, y)
        ctx.line_to(PW, SUELO)
        ctx.close_path()
        if fondo:
            g = cairo.LinearGradient(0, nivel, 0, SUELO)
            g.add_color_stop_rgba(0, .22, .55, .95, .55)
            g.add_color_stop_rgba(1, .06, .16, .5, .8)
            ctx.set_source(g)
            ctx.fill()
            return
        ctx.set_source_rgba(.2, .5, .9, .14)                   # tinte delante
        ctx.fill()
        ctx.set_source_rgba(.75, .95, 1, .9)
        ctx.set_line_width(1)
        ctx.new_path()
        ctx.move_to(*olas[0])
        for p in olas[1:]:
            ctx.line_to(*p)
        ctx.stroke()
        ctx.set_source_rgba(.7, .9, 1, .1)                     # rayos de luz
        for k in range(3):
            x = (k * 47 + f * .7) % (PW + 40) - 20
            poligono(ctx, [(x, nivel), (x + 8, nivel), (x - 10, SUELO), (x - 24, SUELO)])
            ctx.fill()

    def grietas(self, ctx, c, n):
        if n <= 0:
            return
        r = random.Random(9)
        ctx.set_source_rgba(1, 1, 1, .9)
        ctx.set_line_width(1)
        for k in range(min(14, n * 2)):
            ang = math.pi / 2 + r.uniform(-1.4, 1.4) + math.pi
            largo = r.uniform(8, 18) * (1 + n * .15)
            ctx.move_to(*c)
            x, y = c
            for _ in range(3):
                ang += r.uniform(-.4, .4)
                x += math.cos(ang) * largo / 3
                y += math.sin(ang) * largo / 3
                ctx.line_to(x, y)
        ctx.stroke()

    def medidor(self, ctx, n, f, acento):
        a = self.aire(n, f)
        ctx.set_source_rgba(.04, .03, .08, .75)
        ctx.rectangle(2, 2, 92, 25)
        ctx.fill()
        texto(ctx, n, 5, 12, 9, acento, centro=False)
        ctx.set_source_rgb(.6, .85, 1)                        # burbuja
        ctx.set_line_width(1)
        ctx.new_path()
        ctx.arc(9, 20, 3, 0, 2 * math.pi)
        ctx.stroke()
        ctx.set_source_rgb(*rgb("#141020"))
        ctx.rectangle(15, 17, 50, 6)
        ctx.fill()
        col = (.4, .85, 1) if a > 50 else ((1, .8, .25) if a > 20 else (1, .3, .3))
        if a > 0:
            ctx.set_source_rgb(*col)
            ctx.rectangle(16, 18, 48 * a / 100, 4)
            ctx.fill()
        texto(ctx, f"{a:.0f}%", 80, 23, 8, col if a > 0 else "#FF4D4D")

    # ------------------------------------------------------- particulas
    def emitir(self, n, x, y, cant, cols, vx=(-.5, .5), vy=(-1.2, -.4), g=0.0,
               vida=(20, 40), tam=(1, 2), tipo="burbuja"):
        for _ in range(cant):
            self.part[n].append([x, y, self.rnd.uniform(*vx), self.rnd.uniform(*vy),
                                 self.rnd.choice(cols), self.rnd.randint(*vida), g,
                                 self.rnd.uniform(*tam), tipo])

    def simular(self, f):
        for n in ORDEN:
            rig, cara, extra = self.pose(n, f)
            nivel = self.nivel_agua(n, f)
            if f < LLENO:
                self.emitir(n, 13 + self.rnd.uniform(-3, 3), nivel, 2, [(.8, .95, 1)],
                            vx=(-1.5, 1.5), vy=(-1.5, -.4), g=.15, vida=(6, 12))
            bajo = rig.cabeza[1] > nivel + 4
            if bajo and f % (40 if n == "DISCIPLINA" else 14) == 0 and (KO.get(n) is None or f < KO[n]):
                self.emitir(n, rig.cabeza[0] + 2, rig.cabeza[1] + 3, 1, [(.8, .95, 1)])
            if KO.get(n) == f:                                 # se escapa el aire
                self.emitir(n, rig.cabeza[0], rig.cabeza[1], 14, [(.8, .95, 1)],
                            vx=(-1, 1), vy=(-2.2, -.8), tam=(1, 3))
            if n == "MOTIVACION" and 50 <= f < 105:
                self.emitir(n, rig.P[0], rig.P[1], 2, [(1, .9, .4), (.8, .95, 1)],
                            vx=(-.3, .3), vy=(-.3, .3), vida=(8, 14))
            if extra.get("fuego") and f % 2 == 0:
                for mn in rig.mano:
                    self.emitir(n, *mn, 1, [(.85, .85, .9)], vy=(-1.5, -.8), vida=(10, 20),
                                tam=(1.5, 3), tipo="vapor")
            if n == "ENOJO" and f in GOLPES_ENOJO:
                self.emitir(n, PARED_D - 2, 112, 10, [(1, 1, 1), (1, .8, .3)],
                            vx=(-2.5, -.3), vy=(-2, 2), vida=(6, 12))
            if n == "EGO" and f == 615:                       # POP
                self.emitir(n, *rig.cabeza, 16, [(1, .9, .4), (.9, .95, 1)],
                            vx=(-2, 2), vy=(-2, 2), vida=(8, 14))
            if n == "DISCIPLINA" and 700 <= f < F_GOLPE and f % 2 == 0:
                a = self.rnd.uniform(0, 6.28)
                mn = rig.mano[1]
                self.emitir(n, mn[0] + 30 * math.cos(a), mn[1] + 30 * math.sin(a), 1,
                            [(.6, .85, 1), (1, 1, 1)], vx=(-math.cos(a) * 1.8,) * 2,
                            vy=(-math.sin(a) * 1.8,) * 2, vida=(15, 16), tipo="chispa")
            if n == "DISCIPLINA" and f == F_GOLPE:            # vidrio roto
                self.emitir(n, PARED_D, 112, 40, [(.8, .95, 1), (1, 1, 1)],
                            vx=(.5, 4), vy=(-3, 3), g=.12, vida=(15, 30), tam=(1, 2.5),
                            tipo="vidrio")
            if (n == "ENOJO" and f == RX[1][0] + 4) or (n == "MOTIVACION" and f == RX[0][0] + 4) \
                    or (n == "EGO" and f == RX[2][0] + 4):
                pass
            vivas = []
            for p in self.part[n]:
                p[0] += p[2] + (math.sin(f / 4 + p[1]) * .2 if p[8] == "burbuja" else 0)
                p[1] += p[3]
                p[3] += p[6]
                p[5] -= 1
                if p[5] > 0 and -10 < p[1] < PH + 10:
                    if p[8] == "burbuja" and p[1] < nivel:
                        continue
                    vivas.append(p)
            self.part[n] = vivas

    def dibujar_particulas(self, ctx, n):
        for x, y, _, _, col, vida, _, tam, tipo in self.part[n]:
            if tipo == "burbuja":
                ctx.set_source_rgba(*col, .9)
                ctx.set_line_width(1)
                ctx.new_path()
                ctx.arc(x, y, max(1, tam), 0, 2 * math.pi)
                ctx.stroke()
            elif tipo == "vapor":
                ctx.set_source_rgba(*col, .5)
                circulo(ctx, (x, y), tam)
                ctx.fill()
            else:
                ctx.set_source_rgba(*col, 1)
                ctx.rectangle(round(x), round(y), max(1, round(tam)), max(1, round(tam)))
                ctx.fill()

    # ---------------------------------------------------------- pantallas
    def cabecera(self, ctx, f):
        ctx.set_source_rgb(*rgb("#141022"))
        ctx.rectangle(0, 0, LW, HEAD)
        ctx.fill()
        texto(ctx, "¿QUIÉN AGUANTA MÁS?", LW / 2, 17, 15, "#FFD84A", borde="#5A2A10")
        en_pie = 4 - sum(1 for t in KO.values() if f >= t)
        txt = "EP.2: LA INUNDACIÓN" if f < 60 else (
            f"EN PIE: {en_pie}/4" if en_pie > 1 else "SOLO QUEDA UNO")
        reciente = any(0 <= f - t < 20 for t in KO.values())
        col = "#FF5A5A" if reciente and (f // 4) % 2 else "#BFE8FF"
        texto(ctx, txt, LW / 2, 35, 11, col)

    def subtitulo(self, ctx, f):
        ctx.set_source_rgb(*rgb("#141022"))
        ctx.rectangle(0, LH - PIE, LW, PIE)
        ctx.fill()
        dlg = dialogo_en(f)
        if not dlg:
            return
        t0, quien, txt = dlg
        vis = txt[:max(1, int((f - t0 + 1) * 1.5))]
        texto(ctx, quien, LW / 2, LH - PIE + 12, 8, PJ[quien]["acento"], borde=None)
        tam = 13 if len(txt) <= 22 else 11
        ctx.select_font_face("DejaVu Sans", 0, 1)
        ctx.set_font_size(tam)
        ancho = ctx.text_extents(txt).x_advance
        texto(ctx, vis, LW / 2 - ancho / 2, LH - 14, tam, "#FFFFFF", centro=False)

    def grupo(self, ctx, f):
        t = f - F_GRUPO
        g = cairo.LinearGradient(0, 0, 0, LH)
        g.add_color_stop_rgb(0, *rgb("#1E1A36"))
        g.add_color_stop_rgb(1, *rgb("#3B2F5E"))
        ctx.set_source(g)
        ctx.paint()
        ctx.set_source_rgb(*rgb("#1A1528"))
        ctx.rectangle(0, 330, LW, LH - 330)
        ctx.fill()
        ctx.set_source_rgba(.3, .6, .95, .5)                  # charcos
        for x in (30, 120, 200):
            ctx.save()
            ctx.translate(x, 336)
            ctx.scale(1, .2)
            circulo(ctx, (0, 0), 30)
            ctx.restore()
            ctx.fill()
        orden = [("MOTIVACION", 42), ("ENOJO", 98), ("DISCIPLINA", 160), ("EGO", 222)]
        for i, (n, x) in enumerate(orden):
            entra = suave((t - i * 4) / 10)
            if entra <= 0:
                continue
            y = 330 - 31 * 1.45 - (1 - entra) * 20
            extra = {}
            br = ((-12, -6), (12, 6))
            cara = "normal"
            if n == "MOTIVACION":
                extra["yeso_pierna"] = True
            if n == "ENOJO":
                extra["yeso_mano"] = True
                cara = "enojo"
            if n == "EGO":
                extra["venda_cabeza"] = True
                br = ((-95, 165), (95, 195))
            if n == "DISCIPLINA":
                br = ((-40, 40), (170, 180)) if t > 20 else br
                y -= abs(math.sin(t / 6)) * 4 if t > 20 else 0
            rig = Rig(x, y, 1.45, brazos=br)
            self.personaje(ctx, n, rig, f, cara, extra)
            if n == "MOTIVACION":                             # muleta
                ctx.set_source_rgb(*rgb("#B4BCC6"))
                ctx.set_line_width(2)
                ctx.move_to(x - 22, y - 14)
                ctx.line_to(x - 24, 330)
                ctx.stroke()
            if n == "ENOJO" and f % 6 < 3:
                mn = rig.mano[1]
                ctx.set_source_rgba(.9, .9, .9, .6)
                circulo(ctx, (mn[0] + 2, mn[1] - 6), 2.5)
                ctx.fill()
        if t > 22:
            a = suave((t - 22) / 10)
            texto(ctx, "LA FUERZA SIN CONTROL", LW / 2, 90, 14, "#FFFFFF", alfa=a)
            texto(ctx, "SE AGOTA.", LW / 2, 110, 14, "#FF8A5A", alfa=a)
        if t > 45:
            a = suave((t - 45) / 10)
            texto(ctx, "EL CONTROL", LW / 2, 150, 20, "#FFFFFF", alfa=a)
            texto(ctx, "GANA.", LW / 2, 178, 26, "#4C8DFF", alfa=a)
        texto(ctx, "DISCIPLINA GANA", LW / 2, 380, 15, "#4C8DFF")
        if t < 3:
            ctx.set_source_rgba(1, 1, 1, (3 - t) / 3)
            ctx.paint()

    def cta(self, ctx, f):
        t = f - F_CTA
        ctx.set_source_rgb(*rgb("#141022"))
        ctx.paint()
        texto(ctx, "¿QUIÉN QUIERES QUE", LW / 2, 70, 15, "#FFFFFF")
        texto(ctx, "PELEE EN EL EP.3?", LW / 2, 92, 15, "#FFD84A")
        for i, n in enumerate(ORDEN):
            x = 40 + i * 63
            rebote = abs(math.sin((f + i * 7) / 6)) * 3
            rig = Rig(x, 230 - rebote, 1.25)
            self.personaje(ctx, n, rig, f, "normal" if n != "ENOJO" else "enojo")
            texto(ctx, n if n != "MOTIVACION" else "MOTIV.", x, 285, 8, PJ[n]["acento"])
        if (t // 8) % 2 == 0:
            texto(ctx, "¡COMENTA ABAJO!", LW / 2, 340, 17, "#FFFFFF")
        texto(ctx, "Sígueme para el EP.3", LW / 2, 380, 10, "#9A93B8", borde=None)

    def fotograma(self, ctx, f):
        pixel(ctx)
        if f >= F_CTA:
            self.cta(ctx, f)
            return
        if f >= F_GRUPO:
            self.grupo(ctx, f)
            return
        ctx.set_source_rgb(*rgb("#0E0B18"))
        ctx.paint()
        n = plano_en(f)
        if n:
            ctx.save()
            ctx.translate(0, HEAD)
            ctx.rectangle(0, 0, LW, LH - HEAD - PIE)
            ctx.clip()
            ctx.scale(2, 2)
            self.panel(ctx, n, f)
            ctx.restore()
        else:
            for p in ORDEN:
                x, y = PANEL[p]
                ctx.save()
                ctx.translate(x, y)
                ctx.rectangle(0, 0, PW, PH)
                ctx.clip()
                self.panel(ctx, p, f)
                ctx.restore()
            ctx.set_source_rgb(*rgb("#0E0B18"))
            ctx.rectangle(LW / 2 - 1, HEAD, 2, 2 * PH)
            ctx.rectangle(0, HEAD + PH - 1, LW, 2)
            ctx.fill()
        self.cabecera(ctx, f)
        self.subtitulo(ctx, f)


# ================================================================== AUDIO
def lp(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same")


def generar_audio(ruta):
    n = int(F_FIN / FPS * SR) + SR
    mus = np.zeros(n)
    L, R = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(6)
    PAN = {"ENOJO": -.6, "MOTIVACION": -.6, "DISCIPLINA": .6, "EGO": .6}

    def poner(f, sig, p=0.0, buf=None):
        i = int(f / FPS * SR)
        if i >= n:
            return
        s = sig[:n - i]
        if buf is not None:
            buf[i:i + len(s)] += s
            return
        L[i:i + len(s)] += s * (1 - p) * .7
        R[i:i + len(s)] += s * (1 + p) * .7

    def tom(v=.5, f0=120):
        return onda(f0, .35, "sin", v, hasta=f0 / 2.2, decay=.15)

    def crack():
        s = ruido(.12, .9, .015, agudo=True, rnd=rng)
        for k in range(5):
            c = ruido(.03, .5, .006, agudo=True, rnd=rng)
            i = int((.02 + k * .018) * SR)
            s[i:i + len(c)] += c[:len(s) - i]
        return s

    def campana(v=.15):
        return (onda(1250, .9, "sin", v, decay=.35) + onda(2510, .9, "sin", v * .5, decay=.2)
                + onda(3780, .9, "sin", v * .25, decay=.1))

    def voz(quien, txt, t0):
        base = {"ENOJO": 130, "DISCIPLINA": 260, "MOTIVACION": 480, "EGO": 190}[quien]
        forma = "tri" if quien == "DISCIPLINA" else "sq"
        for i, ch in enumerate(txt):
            if ch.isalpha() and i % 2 == 0:
                fr = base * (1 + .12 * math.sin(i * 1.9))
                poner(t0 + i / 1.5, onda(fr, .045, forma, .06, .5, decay=.03), PAN[quien])

    # --- musica chiptune (La menor) en un bufer aparte (para "mojarla")
    acordes = [57, 53, 60, 55]
    melodia = [[69, None, 72, None, 76, None, 74, 72], [69, None, 72, None, 77, None, 76, 74],
               [72, None, 76, None, 79, None, 77, 76], [74, None, 71, None, 67, None, 71, 74]]
    for f in range(0, F_GRUPO, 7):
        k = f // 7
        compas, tiempo = (k // 8) % 4, k % 8
        raiz = acordes[compas] - 24
        poner(f, onda(hz(raiz + (12 if tiempo % 2 else 0)), .2, "tri", .2), buf=mus)
        if tiempo in (0, 4):
            poner(f, bombo(.4), buf=mus)
        if tiempo in (2, 6):
            poner(f, caja(.16), buf=mus)
        poner(f, hihat(.05), buf=mus)
        nota = melodia[compas][tiempo]
        if nota and f > 30:
            sube = 12 if f >= KO["EGO"] else 0
            poner(f, onda(hz(nota + sube), .18, "sq", .07, .25), buf=mus)
    # bajo el agua la musica suena apagada (filtro paso bajo)
    apagada = lp(mus, 30) * 1.3
    t = np.arange(n) / SR
    mezcla = np.clip((t - LLENO / FPS) / .4, 0, 1) * (1 - np.clip((t - F_GOLPE / FPS) / .2, 0, 1))
    final = mus * (1 - mezcla) + apagada * mezcla
    final[int(F_GRUPO / FPS * SR):] = 0
    L += final * .7
    R += final * .7

    # --- inundacion
    agua = lp(rng.uniform(-1, 1, int(1.8 * SR)), 6) * .5
    agua *= np.linspace(1, .2, len(agua))
    poner(0, agua)
    poner(0, onda(330, .3, "sq", .06) + onda(415, .3, "sq", .05))   # alarma
    poner(10, onda(330, .3, "sq", .06) + onda(415, .3, "sq", .05))
    ins = lp(rng.uniform(-1, 1, int(.7 * SR)), 10)
    ins *= np.linspace(0, 1, len(ins)) ** 2 * .35
    poner(LLENO - 26, ins)                                           # inspiran
    for f in range(LLENO, F_GRUPO, 23):                              # burbujas
        poner(f + rng.integers(0, 10), onda(rng.uniform(500, 900), .08, "sin", .05,
                                            hasta=1600, decay=.05), rng.uniform(-.7, .7))
    for t0, quien, txt in DIALOGOS:
        voz(quien, txt, t0)
    for t0, quien, _ in PODER:                                       # poderes
        p = PAN[quien]
        for i, nota in enumerate((72, 76, 79, 84)):
            poner(t0 + i * 2, onda(hz(nota), .2, "sq", .06, .25), p)
    # MOTIVACION
    zip_ = onda(300, 1.6, "sq", .05, .5, hasta=1400)
    poner(50, zip_, PAN["MOTIVACION"])
    poner(105, bombo(.9), PAN["MOTIVACION"])
    poner(105, onda(900, .3, "sq", .08, decay=.1) + onda(1350, .3, "sq", .06, decay=.08),
          PAN["MOTIVACION"])
    # EGO: burbuja de oro, POP, golpe en el techo
    for i, nota in enumerate((84, 88, 91, 96)):
        poner(180 + i * 3, onda(hz(nota), .4, "sin", .06, decay=.3), PAN["EGO"])
    poner(615, onda(1800, .06, "sin", .25, hasta=300), PAN["EGO"])
    poner(628, bombo(.8), PAN["EGO"])
    poner(628, onda(500, .2, "sq", .08, hasta=200), PAN["EGO"])
    # ENOJO: punetazos al vidrio
    for g in GOLPES_ENOJO:
        v = .9 if g < 470 else .45
        poner(g, lp(bombo(v), 4), PAN["ENOJO"])
        poner(g, ruido(.15, .2 * v, .04, agudo=True, rnd=rng), PAN["ENOJO"])
    for f in range(284, 470, 20):
        poner(f, lp(ruido(.3, .08, .2, rnd=rng), 3), PAN["ENOJO"])  # chisporroteo
    # DISCIPLINA: corazon lento y campana zen
    for f in range(405, 700, 47):
        poner(f, onda(55, .12, "sin", .3, hasta=40, decay=.06), PAN["DISCIPLINA"])
        poner(f + 6, onda(52, .1, "sin", .2, hasta=40, decay=.05), PAN["DISCIPLINA"])
    poner(405, onda(hz(69), 2.5, "sin", .08, decay=1.2) + onda(hz(76), 2.5, "sin", .05, decay=1.0),
          PAN["DISCIPLINA"])
    m = int((F_GOLPE - 700) / FPS * SR)
    sub = ruido(m / SR, .25, 99, agudo=True, rnd=rng) * np.linspace(0, 1, m) ** 2
    poner(700, sub)
    poner(F_GOLPE, bombo(1.0))
    poner(F_GOLPE, onda(45, 1.6, "sin", .8, decay=.7))
    vidrio = ruido(1.0, .5, .3, agudo=True, rnd=rng)
    for k in range(10):
        poner(F_GOLPE + k * 2, onda(rng.uniform(2500, 5000), .2, "sin", .05, decay=.08))
    poner(F_GOLPE, vidrio)
    sale = lp(rng.uniform(-1, 1, int(1.2 * SR)), 8) * np.linspace(.6, 0, int(1.2 * SR))
    poner(F_GOLPE + 2, sale)
    # rayos X + huesos + "ay"
    for t0, quien, _ in RX:
        p = PAN[quien]
        zap = onda(2200, .45, "sq", .03, .5)
        poner(t0, zap, p)
        poner(t0 + 4, crack() * .8, p)
        poner(t0 + 4, onda(90, .3, "sin", .5, hasta=45, decay=.1), p)
        poner(t0 + 10, lp(onda(700, .35, "sq", .07, .5, hasta=300), 4), p)
    # K.O.: campana de boxeo
    for quien, f in KO.items():
        for k in range(3):
            poner(f + 4 + k * 6, campana(.12), PAN[quien])
        poner(f, lp(rng.uniform(-1, 1, int(.5 * SR)), 5) * .2 *
              np.linspace(1, 0, int(.5 * SR)), PAN[quien])
    # victoria + grupo + llamada final
    t0 = F_GOLPE + 34
    for i, (nota, du) in enumerate(((69, .12), (73, .12), (76, .12), (81, .5), (78, .15),
                                    (81, .15), (85, 1.2))):
        poner(t0, onda(hz(nota), du, "sq", .12, .5))
        poner(t0, onda(hz(nota - 4), du, "sq", .05, .25))
        t0 += du * FPS
    for f in range(F_GRUPO, F_FIN, 10):
        k = (f - F_GRUPO) // 10
        nota = (57, 61, 64, 69, 64, 61)[k % 6] + 12
        poner(f, onda(hz(nota), .3, "tri", .08, decay=.25))
        if k % 4 == 0:
            poner(f, onda(hz(45), .9, "tri", .2, decay=.6))
    poner(F_CTA, onda(hz(72), .12, "sq", .1))
    poner(F_CTA + 5, onda(hz(79), .3, "sq", .1, decay=.3))

    est = np.stack([L, R], axis=1)
    est = np.tanh(est * 1.1)
    est = est / np.max(np.abs(est)) * .8
    est = est[:int(F_FIN / FPS * SR)]
    with wave.open(ruta, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((est * 32767).astype(np.int16).tobytes())


# =================================================================== main
def main():
    p = argparse.ArgumentParser(description="Quien aguanta mas? Ep.2 La inundacion")
    p.add_argument("--salida", default="quien_aguanta_mas_ep2")
    p.add_argument("--fotograma", type=int)
    p.add_argument("--disenos", action="store_true")
    a = p.parse_args()
    salida = os.path.abspath(a.salida)
    ep = Episodio()
    if a.disenos:
        ep.hoja(salida + "_disenos_lowres.png")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i",
                        salida + "_disenos_lowres.png", "-vf",
                        "scale=iw*4:ih*4:flags=neighbor", salida + "_disenos.png"])
        print(salida + "_disenos.png")
        return
    sup = cairo.ImageSurface(cairo.FORMAT_RGB24, LW, LH)
    ctx = cairo.Context(sup)
    if a.fotograma is not None:
        for f in range(a.fotograma + 1):
            ep.simular(f)
        ep.fotograma(ctx, a.fotograma)
        sup.write_to_png(salida + "_lowres.png")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", salida + "_lowres.png",
                        "-vf", "scale=1080:1920:flags=neighbor", salida + ".png"])
        print(salida + ".png")
        return
    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    generar_audio(audio)
    ff = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
        "-s", f"{LW}x{LH}", "-r", str(FPS), "-i", "-", "-i", audio,
        "-vf", "scale=1080:1920:flags=neighbor,format=yuv420p",
        "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", salida + ".mp4"], stdin=subprocess.PIPE)
    for f in range(F_FIN):
        ep.simular(f)
        ep.fotograma(ctx, f)
        sup.flush()
        ff.stdin.write(bytes(sup.get_data()))
    ff.stdin.close()
    ff.wait()
    print(f"Video guardado: {salida}.mp4")


if __name__ == "__main__":
    main()
