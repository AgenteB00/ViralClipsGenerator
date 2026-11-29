"""
"AGUA vs FUEGO" - pelea 1 contra 1 estilo videojuego (pixel detallado, ~56 s).

Usa el motor de volcan.py (esqueleto con poses interpoladas, ragdoll,
particulas) con una camara que sigue la accion, barras de vida, combos y
golpes especiales. En los golpes fuertes la accion se congela y se ve el
hueso romperse en RAYOS X (estilo dibujos animados, sin sangre):
  costillas de AGUA, pierna de FUEGO, mandibula de AGUA, antebrazo de FUEGO.
Final: choque de rayos agua vs fuego -> explosion de vapor -> ¿doble K.O.?

Uso:
    python pelea.py                     # video completo
    python pelea.py --fotograma 400     # un fotograma (PNG)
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
from inundacion import circulo, pixel, poligono, rgb, segmento, suave, texto
from volcan import CONT, LUZ, POSES, Ragdoll, esqueleto, lerp, mezcla_pose, mover, norm, vec

LW, LH, FPS, SR = 360, 640, 30, 44100
S = 1.6                                   # escala de los luchadores
SUELO = 500
G = 0.24

# ---------------------------------------------------------------- estilos
ESTILO = {
    "AGUA": {"piel": "#3AA0E6", "sombra": "#1E5CA3", "luz": "#A8E4FF",
             "short": "#122A5C", "acento": "#5BC8FF", "ojo": (.85, 1, 1)},
    "FUEGO": {"piel": "#E2552D", "sombra": "#8E2414", "luz": "#FFA24E",
              "short": "#1E1416", "acento": "#FF7A2E", "ojo": (1, .95, .4)},
}

# ------------------------------------------------------------ poses extra
POSES.update({
    "cross": dict(torso=16, brazos=((86, 92), (30, 150)), piernas=((-26, -10), (22, 10))),
    "patada": dict(torso=-18, brazos=((-60, -120), (40, 150)), piernas=((-12, -4), (92, 92))),
    "bloqueo": dict(torso=-6, brazos=((25, 172), (45, 186)), piernas=((-24, -8), (20, 8))),
    "lanzar": dict(torso=12, brazos=((72, 86), (86, 92)), piernas=((-28, -10), (24, 10))),
    "latigo_a": dict(torso=-10, brazos=((-30, 140), (150, 200)), piernas=((-24, -8), (22, 8))),
    "latigo_b": dict(torso=16, brazos=((-40, 150), (70, 60)), piernas=((-28, -10), (26, 12))),
    "escudo": dict(torso=-4, brazos=((70, 105), (95, 112)), piernas=((-26, -8), (22, 8))),
    "carga": dict(torso=-6, brazos=((-60, -125), (-40, -112)), piernas=((-34, -10), (32, 10))),
    "rayo": dict(torso=10, brazos=((84, 88), (92, 90)), piernas=((-34, -12), (32, 12))),
    "surf": dict(torso=12, brazos=((-95, -80), (70, 100)), piernas=((-22, -10), (26, 6))),
    "dolor": dict(torso=16, brazos=((55, 105), (14, 6)), piernas=((-18, -4), (20, 6))),
    "cojea": dict(torso=-8, brazos=((-35, 150), (28, 160)), piernas=((-14, -2), (40, -30))),
})


def espejo(p):
    """Pose mirando a la izquierda (angulos negados y lados cambiados)."""
    return dict(torso=-p["torso"],
                brazos=((-p["brazos"][1][0], -p["brazos"][1][1]),
                        (-p["brazos"][0][0], -p["brazos"][0][1])),
                piernas=((-p["piernas"][1][0], -p["piernas"][1][1]),
                         (-p["piernas"][0][0], -p["piernas"][0][1])))


# ============================================================== GUION
F_PELEA = 100                         # "¡PELEA!" (tiempo real)
# Rayos X: (tiempo de escena, victima, hueso). La accion se congela DRX fotogramas.
RX = [(302, "AGUA", "costillas"), (515, "FUEGO", "pierna"),
      (745, "AGUA", "mandibula"), (880, "FUEGO", "brazo")]
DRX = 24
S_RAYOS, S_BOOM, S_FIN = 1062, 1180, 1262


def escena(f):
    """Tiempo real -> (tiempo de escena, rayo X activo o None)."""
    s = f
    for t, quien, hueso in RX:
        if s > t:
            if s <= t + DRX:
                return t, (t, quien, hueso, s - t)
            s -= DRX
    return s, None


def real(s):
    return s + sum(DRX for t, _, _ in RX if t < s)


F_POST = real(S_FIN)
F_CTA = F_POST + 170
F_FIN = F_CTA + 180

CLAVES = {
    "AGUA": [(0, "guardia", 110), (100, "guardia", 120), (150, "bloqueo", 120),
             (166, "bloqueo", 108), (172, "guardia", 108), (176, "latigo_a", 112),
             (185, "latigo_b", 118), (195, "guardia", 115), (212, "escudo", 112),
             (232, "escudo", 108), (240, "guardia", 110), (250, "guardia", 140),
             (258, "patada", 160), (268, "guardia", 160), (284, "guardia", 160),
             (290, "golpeado", 152), (296, "guardia", 150), (302, "golpeado", 144),
             (314, "dolor", 138), (322, "golpeado", 128, -16), (334, "agacha", 118),
             (352, "dolor", 118), (370, "guardia", 120), (374, "carga", 120),
             (382, "lanzar", 122), (392, "guardia", 120), (455, "bloqueo", 120),
             (472, "bloqueo", 104), (480, "guardia", 104), (498, "latigo_a", 108),
             (512, "latigo_b", 116), (530, "guardia", 112), (556, "agacha", 112),
             (566, "aire", 112, -42), (574, "agacha", 112), (582, "golpeado", 104),
             (590, "guardia", 102), (596, "escudo", 104), (604, "guardia", 104),
             (620, "surf", 110), (650, "surf", 190), (660, "guardia", 190),
             (700, "guardia", 180), (740, "guardia", 178), (745, "golpeado", 176, -10),
             (752, "aire", 170, -62), (770, "aire", 160, -22), (778, "agacha", 156),
             (800, "dolor", 150), (825, "guardia", 140), (830, "carga", 140),
             (850, "carga", 140), (866, "guardia", 165), (880, "punch_d", 185),
             (892, "guardia", 180), (905, "guardia", 176), (915, "punch_d", 182),
             (922, "guardia", 178), (930, "golpeado", 170), (938, "guardia", 172),
             (945, "patada", 178), (952, "guardia", 176), (958, "golpeado", 166),
             (970, "guardia", 160), (980, "aire", 130, -30), (990, "cansado", 110),
             (1005, "cansado", 110), (1010, "carga", 112), (1060, "carga", 112),
             (1062, "rayo", 112), (S_BOOM, "rayo", 112)],
    "FUEGO": [(0, "guardia", 250), (100, "guardia", 240), (140, "guardia", 235),
              (154, "guardia", 175), (160, "punch_d", 170), (170, "guardia", 172),
              (183, "guardia", 172), (185, "golpeado", 180), (194, "golpeado", 192),
              (200, "guardia", 195), (204, "carga", 198), (210, "lanzar", 196),
              (220, "guardia", 195), (256, "guardia", 195), (260, "golpeado", 200),
              (270, "guardia", 212), (276, "guardia", 190), (290, "punch_d", 182),
              (296, "guardia", 180), (302, "cross", 176), (312, "guardia", 176),
              (322, "uppercut", 170), (332, "guardia", 172), (350, "guardia", 200),
              (396, "guardia", 205), (400, "golpeado", 212), (412, "golpeado", 226),
              (420, "guardia", 228), (430, "carga", 228), (445, "carga", 228),
              (452, "agacha", 220), (462, "aire", 170, -42), (470, "patada", 150, -10),
              (480, "guardia", 150), (496, "guardia", 165), (510, "guardia", 168),
              (515, "golpeado", 172), (530, "cojea", 190), (545, "cojea", 200),
              (548, "lanzar", 200), (556, "cojea", 200), (564, "lanzar", 200),
              (572, "cojea", 200), (580, "lanzar", 200), (590, "cojea", 200),
              (620, "cojea", 205), (646, "guardia", 205), (650, "golpeado", 212),
              (660, "golpeado", 240), (672, "agacha", 258), (690, "agacha", 258),
              (700, "carga", 255), (728, "carga", 255), (738, "guardia", 200),
              (745, "uppercut", 195), (760, "guardia", 200), (820, "guardia", 215),
              (860, "guardia", 212), (872, "bloqueo", 205), (880, "bloqueo", 208),
              (890, "golpeado", 220), (905, "guardia", 205), (915, "golpeado", 210),
              (922, "guardia", 205), (930, "punch_d", 196), (938, "guardia", 200),
              (945, "golpeado", 206), (952, "guardia", 202), (958, "patada", 196),
              (966, "guardia", 200), (980, "aire", 230, -30), (990, "cansado", 250),
              (1005, "cansado", 250), (1010, "carga", 248), (1060, "carga", 248),
              (1062, "rayo", 248), (S_BOOM, "rayo", 248)],
}
# Golpes: (escena, atacante, victima, dano, tipo)
GOLPES = [(160, "FUEGO", "AGUA", 3, "bloqueo"), (185, "AGUA", "FUEGO", 8, "agua"),
          (225, "FUEGO", "AGUA", 0, "vapor"), (260, "AGUA", "FUEGO", 8, "golpe"),
          (290, "FUEGO", "AGUA", 6, "fuego"), (302, "FUEGO", "AGUA", 8, "fuego"),
          (322, "FUEGO", "AGUA", 10, "fuego"), (400, "AGUA", "FUEGO", 10, "agua"),
          (470, "FUEGO", "AGUA", 4, "bloqueo"), (515, "AGUA", "FUEGO", 10, "agua"),
          (582, "FUEGO", "AGUA", 8, "fuego"), (598, "FUEGO", "AGUA", 0, "vapor"),
          (650, "AGUA", "FUEGO", 12, "agua"), (745, "FUEGO", "AGUA", 12, "fuego"),
          (880, "AGUA", "FUEGO", 10, "hielo"), (915, "AGUA", "FUEGO", 5, "hielo"),
          (930, "FUEGO", "AGUA", 5, "fuego"), (945, "AGUA", "FUEGO", 5, "agua"),
          (958, "FUEGO", "AGUA", 5, "fuego")]
# Proyectiles: (sale, llega, tipo, de, a, resultado)
PROYECTILES = [(210, 225, "fuego", "FUEGO", "AGUA", "vapor"),
               (384, 400, "agua", "AGUA", "FUEGO", "golpe"),
               (550, 566, "fuego", "FUEGO", "AGUA", "esquiva"),
               (566, 582, "fuego", "FUEGO", "AGUA", "golpe"),
               (582, 598, "fuego", "FUEGO", "AGUA", "desvio")]
ESPECIALES = [(176, "AGUA", "¡LÁTIGO DE AGUA!"), (204, "FUEGO", "¡BOLA DE FUEGO!"),
              (620, "AGUA", "¡OLA GIGANTE!"), (700, "FUEGO", "¡FUEGO TOTAL!"),
              (830, "AGUA", "¡PUÑO DE HIELO!"), (1010, "AGUA", "¡OCÉANO!"),
              (1010, "FUEGO", "¡VOLCÁN!")]
DIALOGOS = [(102, "AGUA", "El agua siempre encuentra el camino."),
            (135, "FUEGO", "¡Te voy a evaporar!"),
            (340, "AGUA", "Eso... dolió."), (420, "FUEGO", "¡¿Me apagaste?! ¡ARDE!"),
            (535, "FUEGO", "¡MI PIERNA!"), (790, "AGUA", "Mi... mandíbula..."),
            (832, "AGUA", "Agua... ¡HIELO!"), (900, "FUEGO", "¡¿Hielo?! ¡Eso es trampa!"),
            (992, "FUEGO", "Te queda... poco..."), (1000, "AGUA", "A ti también."),
            (1110, "AGUA", "¡NO... RETROCEDO!"), (1140, "FUEGO", "¡YO... TAMPOCO!")]
PIES_VIDA = {"AGUA": 100.0, "FUEGO": 100.0}


def vida(n, s):
    v = 100.0
    for t, _, vic, dano, _ in GOLPES:
        if vic == n and s >= t:
            v -= dano * min(1, (s - t + 1) / 4)
    if s >= S_RAYOS:                                  # el choque de rayos desgasta
        v -= (v - 6) * suave((s - S_RAYOS) / (S_BOOM - S_RAYOS))
    if s >= S_BOOM:
        v = max(0, 6 - (s - S_BOOM) * .6)
    return max(0, v)


def pose_en(n, s):
    ks = CLAVES[n]
    a, b = ks[0], ks[-1]
    for i in range(len(ks) - 1):
        if ks[i][0] <= s < ks[i + 1][0]:
            a, b = ks[i], ks[i + 1]
            break
    else:
        if s >= ks[-1][0]:
            a = b = ks[-1]
    t = 0 if b[0] == a[0] else suave((s - a[0]) / (b[0] - a[0]))
    pose = mezcla_pose(POSES[a[1]], POSES[b[1]], t)
    if n == "FUEGO":
        pose = espejo(pose)
    x = a[2] + (b[2] - a[2]) * t
    ya = a[3] if len(a) > 3 else 0
    yb = b[3] if len(b) > 3 else 0
    y = ya + (yb - ya) * t
    resp = math.sin(s / 9 + (0 if n == "AGUA" else 2)) * .8
    J = esqueleto(x, 400, pose, s=S, suelo=SUELO)
    return mover(J, 0, y + resp * .5)


def impacto(J, tipo):
    """Punto donde se ve el golpe en la victima."""
    if tipo in ("fuego", "hielo") or tipo == "golpe":
        return lerp(J["P"], J["cuello"], .7)
    return lerp(J["P"], J["cuello"], .55)


# ================================================================ MUNDO
class Mundo:
    def __init__(self):
        self.rnd = random.Random(8)
        self.part = []
        self.rag = {}
        self.J = {}
        self.eventos = []
        self.choque_x = 180

    def emitir(self, x, y, n, cols, v=(1, 3.5), ang=(0, 6.283), g=G * .6, vida=(10, 20),
               tam=(1, 2.5), tipo="chispa", sube=0.0):
        for _ in range(n):
            a = self.rnd.uniform(*ang)
            vv = self.rnd.uniform(*v)
            self.part.append([x, y, math.cos(a) * vv, math.sin(a) * vv - sube,
                              self.rnd.choice(cols), self.rnd.randint(*vida), g,
                              self.rnd.uniform(*tam), tipo, 0])

    def paso(self, f):
        s, rx = escena(f)
        self.s, self.rx = s, rx
        congelado = rx is not None
        for n in ("AGUA", "FUEGO"):
            if n in self.rag:
                if not congelado:
                    self.rag[n].paso(f, SUELO, limites=(14, LW - 14))
                self.J[n] = self.rag[n].J()
            else:
                self.J[n] = pose_en(n, s)
        if s >= S_BOOM and not self.rag and not congelado:     # explosion final
            self.rag["AGUA"] = Ragdoll(self.J["AGUA"], (-4.2, -6), self.rnd)
            self.rag["FUEGO"] = Ragdoll(self.J["FUEGO"], (4.2, -6), self.rnd)
            self.evento(f, "boom")
            for _ in range(3):
                self.emitir(self.choque_x, 420, 40, [(1, 1, 1), (.85, .9, .95)], v=(2, 7),
                            g=-.02, vida=(30, 60), tam=(6, 14), tipo="humo")
        if congelado:
            if rx[3] == 6:
                self.evento(f, "crack", rx[1])
            if rx[3] == 1:
                self.evento(f, "rayosx", rx[1])
            self.mover(congelado=True)
            return
        for t, at, vic, dano, tipo in GOLPES:
            if real(t) == f:
                p = impacto(self.J[vic], tipo)
                cols = {"fuego": [(1, .8, .3), (1, .45, .1)], "agua": [(.6, .9, 1), (1, 1, 1)],
                        "hielo": [(.8, 1, 1), (1, 1, 1)], "vapor": [(1, 1, 1)],
                        "bloqueo": [(1, 1, .8)], "golpe": [(1, 1, .7), (1, 1, 1)]}[tipo]
                self.emitir(*p, 16 if dano else 10, cols, v=(1.5, 5), vida=(8, 16))
                if tipo in ("vapor", "agua", "hielo") or (tipo == "fuego" and vic == "AGUA"):
                    self.emitir(*p, 8, [(1, 1, 1), (.9, .95, 1)], v=(.5, 1.5), g=-.03,
                                vida=(25, 45), tam=(4, 8), tipo="humo")
                self.evento(f, tipo, vic, dano / 12)
        for sale, llega, tipo, de, a, res in PROYECTILES:
            if real(llega) == f and res in ("vapor", "desvio"):
                p = impacto(self.J[a], tipo)
                self.emitir(p[0] - 10, p[1], 14, [(1, 1, 1), (.9, .95, 1)], v=(1, 3), g=-.03,
                            vida=(25, 45), tam=(4, 9), tipo="humo")
            if real(sale) == f:
                self.evento(f, "lanza_" + tipo, de)
        # ambiente de cada luchador
        if "FUEGO" not in self.rag:
            J = self.J["FUEGO"]
            grande = 1 + (1.2 if 420 <= s < 450 or 700 <= s < 745 or 1010 <= s < 1062 else 0)
            for _ in range(int(2 * grande)):
                self.part.append([J["cabeza"][0] + self.rnd.uniform(-7, 7) * S,
                                  J["cabeza"][1] - 7 * S, self.rnd.uniform(-.4, .4),
                                  self.rnd.uniform(-2, -1) * grande, self.rnd.choice([(1, .55, .1), (1, .85, .3)]),
                                  self.rnd.randint(6, 10), 0, 2.5 * grande, "fuego", 0])
            for m in J["mano"]:
                if self.rnd.random() < .5 * grande:
                    self.part.append([m[0], m[1], self.rnd.uniform(-.4, .4), self.rnd.uniform(-1.5, -.5),
                                      (1, .6, .15), 7, 0, 2, "fuego", 0])
            if 530 <= s < 640 and f % 9 == 0:             # cojea: chispas del hueso
                self.emitir(*J["rodilla"][0], 2, [(1, .8, .4)], v=(.5, 1.5), vida=(6, 10))
        if "AGUA" not in self.rag:
            J = self.J["AGUA"]
            if f % 3 == 0:
                self.part.append([J["cabeza"][0] + self.rnd.uniform(-6, 6), J["cabeza"][1] - 6 * S,
                                  self.rnd.uniform(-.3, .3), .5, (.6, .85, 1), 22, G * .5, 1.5, "gota", 0])
            if 850 <= s < 892:
                m = J["mano"][1]
                self.emitir(*m, 1, [(.8, 1, 1), (1, 1, 1)], v=(.2, .8), g=0, vida=(8, 14), tam=(1, 2))
            if 620 <= s < 655:                            # ola bajo los pies
                self.emitir(J["pie"][0][0] - 10, SUELO - 2, 6, [(.4, .75, 1), (.8, .95, 1)],
                            v=(1, 3), ang=(math.pi + .3, 2 * math.pi - .3), vida=(14, 24), tam=(2, 4))
        if S_RAYOS <= s < S_BOOM:                         # choque de rayos
            k = (s - S_RAYOS) / (S_BOOM - S_RAYOS)
            self.choque_x = 180 + 34 * math.sin(k * 9) * (1 - k * .5)
            if f % 2 == 0:
                self.emitir(self.choque_x, 420, 2, [(1, 1, 1), (.9, .95, 1), (1, .8, .4), (.6, .9, 1)],
                            v=(1.5, 4), ang=(-math.pi, 0), g=-.02, vida=(12, 22), tam=(2, 5),
                            tipo="humo")
            self.emitir(self.choque_x, 420, 3, [(1, 1, .8), (.7, .95, 1)], v=(2, 5), vida=(6, 12))
        self.mover()

    def mover(self, congelado=False):
        vivas = []
        for p in self.part:
            if not congelado or p[8] in ("humo", "fuego"):
                p[0] += p[2]
                p[1] += p[3]
                p[3] += p[6]
                if p[8] == "humo":
                    p[2] *= .96
                    p[3] *= .96
                if p[1] > SUELO - 1 and p[8] in ("chispa", "gota"):
                    p[1] = SUELO - 1
                    p[3] *= -.3
                    p[2] *= .6
                p[5] -= 1
                p[9] += 1
            if p[5] > 0:
                vivas.append(p)
        self.part = vivas

    def evento(self, f, tipo, quien="", fuerza=1.0):
        self.eventos.append((f, tipo, quien, fuerza))


# =============================================================== DIBUJO
class Dibujo:
    def __init__(self, mundo):
        self.m = mundo

    def miembro(self, ctx, a, b, w0, w1, col, sombra, luz, bulto=None):
        segmento(ctx, a, b, w0, w1)
        ctx.set_source_rgb(*col)
        ctx.fill()
        if bulto:
            circulo(ctx, lerp(a, b, bulto[0]), bulto[1])
            ctx.fill()
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = -dy / n, dx / n
        lado = 1 if nx * LUZ[0] + ny * LUZ[1] < 0 else -1
        segmento(ctx, (a[0] + nx * w0 * .3 * lado, a[1] + ny * w0 * .3 * lado),
                 (b[0] + nx * w1 * .3 * lado, b[1] + ny * w1 * .3 * lado), w0 * .4, w1 * .4)
        ctx.set_source_rgb(*sombra)
        ctx.fill()
        ctx.set_source_rgb(*luz)
        ctx.set_line_width(1)
        c = lerp(a, b, .7)
        ctx.move_to(a[0] - nx * w0 * .3 * lado, a[1] - ny * w0 * .3 * lado)
        ctx.line_to(c[0] - nx * w1 * .3 * lado, c[1] - ny * w1 * .3 * lado)
        ctx.stroke()

    def luchador(self, ctx, n, J, f, cara="normal", lesion=None, s=S):
        e = ESTILO[n]
        piel, sombra, luz = rgb(e["piel"]), rgb(e["sombra"]), rgb(e["luz"])
        short = rgb(e["short"])
        u = norm(vec(J["P"], J["cuello"]))
        r = (-u[1], u[0])
        P = J["P"]

        def T(x, y):
            return (P[0] + (r[0] * x + u[0] * y) * s, P[1] + (r[1] * x + u[1] * y) * s)
        torso = [T(-5.5, -1), T(-6, 8), T(-8.8, 13), T(-10.8, 18.5), T(-3, 21.5), T(3, 21.5),
                 T(10.8, 18.5), T(8.8, 13), T(6, 8), T(5.5, -1)]
        # aura
        brillo = (.35, .7, 1) if n == "AGUA" else (1, .5, .15)
        rg = cairo.RadialGradient(*lerp(P, J["cuello"], .5), 4, *lerp(P, J["cuello"], .5), 46 * s / 1.6)
        rg.add_color_stop_rgba(0, *brillo, .25)
        rg.add_color_stop_rgba(1, *brillo, 0)
        ctx.set_source(rg)
        circulo(ctx, lerp(P, J["cuello"], .5), 46 * s / 1.6)
        ctx.fill()
        # contorno
        ctx.set_source_rgb(*CONT)
        ctx.set_line_width(2)
        formas = []
        for i in (0, 1):
            formas += [("s", (J["cadera"][i], J["rodilla"][i], 8 * s, 5.6 * s)),
                       ("s", (J["rodilla"][i], J["pie"][i], 5.4 * s, 3.6 * s)),
                       ("c", (J["pie"][i], 2.9 * s)),
                       ("s", (J["hombro"][i], J["codo"][i], 6 * s, 4.8 * s)),
                       ("s", (J["codo"][i], J["mano"][i], 4.8 * s, 3.8 * s)),
                       ("c", (J["mano"][i], 3 * s)), ("c", (J["hombro"][i], 3.6 * s))]
        formas += [("p", torso), ("s", (J["cuello"], T(0, 19), 4.8 * s, 5.2 * s)),
                   ("c", (J["cabeza"], 6.8 * s))]
        for tipo, dat in formas:
            if tipo == "s":
                segmento(ctx, *dat)
            elif tipo == "c":
                circulo(ctx, *dat)
            else:
                poligono(ctx, dat)
            ctx.fill_preserve()
            ctx.stroke()
        # piernas
        for i in (0, 1):
            c, k, pi = J["cadera"][i], J["rodilla"][i], J["pie"][i]
            self.miembro(ctx, c, k, 8 * s, 5.6 * s, piel, sombra, luz, (.35, 3.9 * s))
            self.miembro(ctx, k, pi, 5.4 * s, 3.6 * s, piel, sombra, luz, (.28, 2.9 * s))
            segmento(ctx, c, lerp(c, k, .5), 8.4 * s, 7.2 * s)
            ctx.set_source_rgb(*short)
            ctx.fill()
            circulo(ctx, pi, 2.9 * s)                             # pie descalzo/vendas
            ctx.set_source_rgb(*(rgb("#E8E0D0") if n == "FUEGO" else rgb("#DDEFFF")))
            ctx.fill()
            if lesion == "pierna" and i == 0 and n == "FUEGO":
                segmento(ctx, lerp(k, pi, .2), lerp(k, pi, .8), 6 * s, 4.6 * s)
                ctx.set_source_rgb(*rgb("#F4F4F4"))
                ctx.fill()
        # torso
        poligono(ctx, torso)
        ctx.set_source_rgb(*piel)
        ctx.fill_preserve()
        ctx.save()
        ctx.clip()
        poligono(ctx, [T(3, -2), T(13, -2), T(13, 23), T(5, 23)])
        ctx.set_source_rgb(*sombra)
        ctx.fill()
        ctx.restore()
        ctx.set_line_width(1)
        ctx.set_source_rgb(*sombra)
        for lado in (-1, 1):
            ctx.move_to(*T(lado * 8.6, 15))
            ctx.curve_to(*T(lado * 5, 12.4), *T(lado * 2, 12.6), *T(0, 13.6))
        ctx.move_to(*T(0, 13.5))
        ctx.line_to(*T(0, 2))
        for y in (10.2, 6.8, 3.6):
            ctx.move_to(*T(-3.2, y))
            ctx.line_to(*T(3.2, y))
        ctx.stroke()
        ctx.set_source_rgb(*luz)
        for lado in (-1, 1):
            for y in (11.4, 8, 4.8):
                a = T(lado * 1.9 - .5, y)
                ctx.rectangle(round(a[0]), round(a[1]), 1, 1)
        ctx.fill()
        if n == "FUEGO":                                          # venas de magma
            pulso = .6 + .4 * math.sin(f / 4)
            ctx.set_source_rgba(1, .85, .3, pulso)
            for pts in (((-7, 16), (-4, 11), (-5, 6)), ((7, 16), (4, 12), (5, 5)),
                        ((-2, 20), (0, 17))):
                ctx.move_to(*T(*pts[0]))
                for q in pts[1:]:
                    ctx.line_to(*T(*q))
            ctx.stroke()
        else:                                                     # brillos de agua
            ctx.set_source_rgba(1, 1, 1, .7)
            for x, y in ((-6, 17), (-3, 9), (5, 14)):
                a = T(x, y)
                ctx.rectangle(round(a[0]), round(a[1]), 2, 1)
            ctx.fill()
        if lesion == "costillas" and n == "AGUA":
            for y in (12, 8.5):
                segmento(ctx, T(-8.5, y), T(8.5, y), 2.3 * s, 2.3 * s)
                ctx.set_source_rgb(*rgb("#F4F4F4"))
                ctx.fill()
        segmento(ctx, T(-5.9, 1.4), T(5.9, 1.4), 2.6 * s, 2.6 * s)
        ctx.set_source_rgb(*(rgb("#5BC8FF") if n == "AGUA" else rgb("#FFB02E")))
        ctx.fill()
        # brazos
        for i in (0, 1):
            h, e_, mn = J["hombro"][i], J["codo"][i], J["mano"][i]
            circulo(ctx, h, 3.6 * s)
            ctx.set_source_rgb(*piel)
            ctx.fill()
            self.miembro(ctx, h, e_, 6 * s, 4.8 * s, piel, sombra, luz, (.45, 3.4 * s))
            self.miembro(ctx, e_, mn, 4.8 * s, 3.8 * s, piel, sombra, luz, (.25, 2.8 * s))
            circulo(ctx, mn, 3 * s)                                # puno con venda
            ctx.set_source_rgb(*(rgb("#E8E0D0") if n == "FUEGO" else rgb("#DDEFFF")))
            ctx.fill()
            ctx.set_source_rgb(*sombra)
            ctx.rectangle(round(mn[0] - 1.6 * s), round(mn[1] + .4 * s), round(3.2 * s), 1)
            ctx.fill()
            if lesion == "brazo" and n == "FUEGO" and i == (0 if n == "FUEGO" else 1):
                segmento(ctx, lerp(e_, mn, .15), lerp(e_, mn, .8), 5.6 * s, 4.6 * s)
                ctx.set_source_rgb(*rgb("#F4F4F4"))
                ctx.fill()
        segmento(ctx, J["cuello"], T(0, 19), 4.8 * s, 5.2 * s)
        ctx.set_source_rgb(*piel)
        ctx.fill()
        self.cabeza(ctx, n, J, f, cara, lesion, s, u)

    def cabeza(self, ctx, n, J, f, cara, lesion, s, u):
        e = ESTILO[n]
        piel, sombra, luz = rgb(e["piel"]), rgb(e["sombra"]), rgb(e["luz"])
        cx, cy = J["cabeza"]
        ctx.save()
        ctx.translate(cx, cy)
        ctx.rotate(math.atan2(u[0], -u[1]))
        ctx.scale(s, s)
        ctx.save()
        ctx.scale(1, 1.08)
        circulo(ctx, (0, 0), 6)
        ctx.restore()
        ctx.set_source_rgb(*piel)
        ctx.fill()
        poligono(ctx, [(-5, 1), (-3.6, 5.6), (0, 7), (3.6, 5.6), (5, 1)])
        ctx.fill()
        poligono(ctx, [(2, -5), (5.6, -2), (5.4, 2.5), (3.4, 5.8), (1.5, 6.7), (3.5, 2)])
        ctx.set_source_rgb(*sombra)
        ctx.fill()
        if n == "FUEGO":                                         # pelo de llamas
            alto = [9 + 2.5 * math.sin(f / 2 + i * 1.3) for i in range(5)]
            poligono(ctx, [(-6, -1), (-6.6, -5), (-5.2, -6 - alto[0] * .6), (-3.2, -6),
                           (-1.8, -7.4 - alto[1] * .75), (0, -6.4), (1.8, -7.6 - alto[2] * .8),
                           (3.4, -6), (5.2, -6.2 - alto[3] * .6), (6.6, -5), (6, -1)])
            ctx.set_source_rgb(*rgb("#FF6A1F"))
            ctx.fill()
            poligono(ctx, [(-3.6, -4.6), (-1.6, -6.6 - alto[1] * .45), (0, -5),
                           (1.8, -6.8 - alto[2] * .5), (3.6, -4.6)])
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
        else:                                                     # pelo de ola
            ond = math.sin(f / 6) * .8
            poligono(ctx, [(-6.4, 0), (-6.6, -4), (-4, -7.2), (1, -8), (5.5, -6), (8.5 + ond, -8.5),
                           (7.6 + ond, -4.5), (6.4, -1), (4, -5), (-2, -5.4), (-5, -2)])
            ctx.set_source_rgb(*rgb("#1F6FC4"))
            ctx.fill()
            ctx.set_source_rgb(*rgb("#BFEFFF"))
            ctx.set_line_width(.8)
            ctx.move_to(-4, -6.2)
            ctx.curve_to(-1, -7.6, 3, -7.4, 6, -6)
            ctx.stroke()
            circulo(ctx, (8.6 + ond, -8.6), .9)
            ctx.fill()
        osc = CONT
        if cara == "ko":
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(.9)
            for x in (-2.4, 2.4):
                ctx.move_to(x - 1.3, -1.3)
                ctx.line_to(x + 1.3, 1.3)
                ctx.move_to(x + 1.3, -1.3)
                ctx.line_to(x - 1.3, 1.3)
            ctx.stroke()
        else:
            for x in (-2.4, 2.4):
                ctx.set_source_rgb(*e["ojo"])
                ctx.rectangle(x - 1.3, -1, 2.6, 2)
                ctx.fill()
                if cara != "brillo":
                    ctx.set_source_rgb(*osc)
                    mira = .5 if n == "AGUA" else -.5
                    ctx.rectangle(x - .4 + mira, -.7, 1, 1.4)
                    ctx.fill()
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(1)
            for lado in (-1, 1):
                ctx.move_to(lado * 3.9, -2.8)
                ctx.line_to(lado * 1.1, -1.7 if cara != "dolor" else -3.2)
            ctx.stroke()
        ctx.set_source_rgb(*sombra)
        ctx.rectangle(-.2, .6, 1, 1.3)
        ctx.fill()
        ctx.set_source_rgb(*osc)
        if cara in ("dolor", "ko"):
            ctx.save()
            ctx.translate(0, 4)
            ctx.scale(1, 1.3)
            circulo(ctx, (0, 0), 1.4)
            ctx.restore()
            ctx.fill()
        else:
            ctx.set_source_rgb(1, 1, 1)
            ctx.rectangle(-2, 3.2, 4, 1.3)
            ctx.fill()
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(.6)
            ctx.rectangle(-2, 3.2, 4, 1.3)
            ctx.stroke()
        if lesion == "mandibula" and n == "AGUA":
            ctx.set_source_rgb(*rgb("#F4F4F4"))
            ctx.rectangle(-5.4, 2.6, 10.8, 2)
            ctx.fill()
            ctx.rectangle(-1, -6.4, 2, 12)
            ctx.fill()
        ctx.restore()

    # ------------------------------------------------------------ escenario
    def escenario(self, ctx, f, s):
        # cielo partido: mar a la izquierda, volcan a la derecha
        for lado, (c1, c2) in ((0, ((.05, .12, .3), (.2, .45, .75))), (1, ((.25, .05, .05), (.85, .35, .1)))):
            g = cairo.LinearGradient(0, 0, 0, SUELO)
            g.add_color_stop_rgb(0, *c1)
            g.add_color_stop_rgb(1, *c2)
            ctx.set_source(g)
            if lado == 0:
                ctx.rectangle(-300, -200, 480, SUELO + 200)
            else:
                ctx.rectangle(180, -200, 500, SUELO + 200)
            ctx.fill()
        g = cairo.LinearGradient(150, 0, 210, 0)                  # mezcla en el centro
        g.add_color_stop_rgba(0, .2, .45, .75, 0)
        g.add_color_stop_rgba(.5, .6, .4, .5, .6)
        g.add_color_stop_rgba(1, .85, .35, .1, 0)
        ctx.set_source(g)
        ctx.rectangle(150, -200, 60, SUELO + 200)
        ctx.fill()
        # olas al fondo (izquierda) y volcan (derecha)
        ctx.set_source_rgb(.12, .3, .6)
        ctx.move_to(-300, SUELO)
        for x in range(-300, 182, 8):
            ctx.line_to(x, 410 + math.sin(x / 15 + f / 10) * 6)
        ctx.line_to(180, SUELO)
        ctx.close_path()
        ctx.fill()
        ctx.set_source_rgba(.8, .95, 1, .7)
        ctx.set_line_width(1.5)
        for x in range(-300, 176, 8):
            y = 410 + math.sin(x / 15 + f / 10) * 6
            ctx.move_to(x, y)
            ctx.line_to(x + 4, y)
        ctx.stroke()
        poligono(ctx, [(190, SUELO), (260, 300), (290, 296), (360, 330), (520, SUELO)])
        ctx.set_source_rgb(.22, .07, .07)
        ctx.fill()
        ctx.set_source_rgba(1, .55, .1, .9)
        ctx.rectangle(262, 296, 26, 4)
        ctx.fill()
        for i in range(5):
            t = (f * .5 + i * 40) % 200
            ctx.set_source_rgba(.3, .2, .2, .45 * (1 - t / 200))
            circulo(ctx, (275 + math.sin(i + f / 40) * 14 * t / 200, 290 - t * .5), 7 + t * .15)
            ctx.fill()
        # suelo de la arena (piedra)
        ctx.set_source_rgb(.2, .18, .22)
        ctx.rectangle(-300, SUELO, 960, 300)
        ctx.fill()
        ctx.set_source_rgb(.36, .33, .4)
        ctx.rectangle(-300, SUELO, 960, 3)
        ctx.fill()
        ctx.set_source_rgb(.15, .13, .17)
        for x in range(-300, 660, 30):
            ctx.rectangle(x, SUELO + 3, 1, 40)
        ctx.fill()
        ctx.set_source_rgba(.3, .6, 1, .25)                       # reflejos de color
        ctx.rectangle(-300, SUELO + 3, 480, 8)
        ctx.fill()
        ctx.set_source_rgba(1, .45, .1, .25)
        ctx.rectangle(180, SUELO + 3, 480, 8)
        ctx.fill()

    def proyectiles(self, ctx, f, s):
        for sale, llega, tipo, de, a, res in PROYECTILES:
            if not (sale <= s <= llega + (12 if res in ("esquiva", "desvio") else 0)):
                continue
            Jd, Ja = pose_en(de, sale), pose_en(a, llega)
            p0 = Jd["mano"][1 if de == "AGUA" else 0]
            p1 = lerp(Ja["P"], Ja["cuello"], .6)
            k = (s - sale) / (llega - sale)
            if res == "esquiva":
                p1 = (p1[0], p1[1] + 10)
            pos = lerp(p0, p1, k) if k <= 1 else (
                (p1[0] - (k - 1) * 120, p1[1]) if res == "esquiva" else (p1[0] + (k - 1) * 30, p1[1] - (k - 1) * 120))
            if s >= llega and res in ("golpe", "vapor"):
                continue
            col = (1, .55, .15) if tipo == "fuego" else (.35, .7, 1)
            rg = cairo.RadialGradient(*pos, 1, *pos, 14)
            rg.add_color_stop_rgba(0, 1, 1, .9, 1)
            rg.add_color_stop_rgba(.4, *col, .9)
            rg.add_color_stop_rgba(1, *col, 0)
            ctx.set_source(rg)
            circulo(ctx, pos, 14)
            ctx.fill()
            d_ = -1 if de == "FUEGO" else 1
            for j in range(4):                                       # estela
                ctx.set_source_rgba(*col, .5 - j * .1)
                circulo(ctx, (pos[0] - d_ * (8 + j * 6), pos[1] + math.sin(f + j) * 2), 6 - j)
                ctx.fill()

    def efectos(self, ctx, f, s):
        Ja, Jf = self.m.J["AGUA"], self.m.J["FUEGO"]
        # latigo de agua
        for t0, t1 in ((178, 190), (502, 518)):
            if t0 <= s < t1:
                m = Ja["mano"][1]
                obj = lerp(Jf["P"], Jf["cuello"], .5) if t1 < 300 else Jf["rodilla"][0]
                k = (s - t0) / (t1 - t0)
                ctx.set_source_rgba(.4, .75, 1, .9)
                ctx.set_line_width(4)
                ctx.move_to(*m)
                for j in range(1, 11):
                    t = j / 10 * min(1, k * 1.6)
                    p = lerp(m, obj, t)
                    ctx.line_to(p[0], p[1] - math.sin(t * math.pi) * 30 + math.sin(t * 12 + f) * 3)
                ctx.stroke()
                ctx.set_source_rgba(1, 1, 1, .8)
                ctx.set_line_width(1)
                ctx.move_to(*m)
                for j in range(1, 11):
                    t = j / 10 * min(1, k * 1.6)
                    p = lerp(m, obj, t)
                    ctx.line_to(p[0], p[1] - math.sin(t * math.pi) * 30 + math.sin(t * 12 + f) * 3 - 1)
                ctx.stroke()
        # escudo de agua
        for t0, t1 in ((212, 235), (596, 604)):
            if t0 <= s < t1:
                c = (Ja["mano"][1][0] + 8, Ja["mano"][1][1])
                ctx.set_source_rgba(.4, .8, 1, .45)
                ctx.save()
                ctx.translate(*c)
                ctx.scale(.45, 1)
                circulo(ctx, (0, 0), 30)
                ctx.restore()
                ctx.fill()
        # ola gigante
        if 620 <= s < 652:
            x = Ja["P"][0]
            ctx.new_path()
            ctx.move_to(x - 50, SUELO)
            ctx.curve_to(x - 30, SUELO - 40, x + 10, SUELO - 50, x + 26, SUELO - 20)
            ctx.line_to(x + 30, SUELO)
            ctx.close_path()
            ctx.set_source_rgba(.25, .6, .95, .7)
            ctx.fill()
        # punos de hielo
        if 850 <= s < 920:
            m = Ja["mano"][1]
            for j in range(5):
                a = j * 1.25 + f / 8
                ctx.set_source_rgba(.75, .95, 1, .9)
                poligono(ctx, [m, (m[0] + math.cos(a) * 9, m[1] + math.sin(a) * 9),
                               (m[0] + math.cos(a + .3) * 5, m[1] + math.sin(a + .3) * 5)])
                ctx.fill()
        # rayos finales
        if S_RAYOS <= s < S_BOOM:
            cx = self.m.choque_x
            for de, col, nucleo in (("AGUA", (.3, .65, 1), (.85, .97, 1)),
                                    ("FUEGO", (1, .45, .1), (1, .95, .6))):
                J = self.m.J[de]
                m = lerp(J["mano"][0], J["mano"][1], .5)
                grosor = 16 + 3 * math.sin(f / 2 + (0 if de == "AGUA" else 1))
                for w, c in ((grosor, col), (grosor * .45, nucleo)):
                    ctx.set_source_rgba(*c, .9)
                    ctx.new_path()
                    ctx.move_to(m[0], m[1] - w / 2)
                    pasos = 10
                    for j in range(pasos + 1):
                        x = m[0] + (cx - m[0]) * j / pasos
                        ctx.line_to(x, 420 + (m[1] - 420) * (1 - j / pasos) - w / 2 + math.sin(j + f) * 1.5)
                    for j in range(pasos, -1, -1):
                        x = m[0] + (cx - m[0]) * j / pasos
                        ctx.line_to(x, 420 + (m[1] - 420) * (1 - j / pasos) + w / 2 + math.sin(j + f) * 1.5)
                    ctx.close_path()
                    ctx.fill()
            rg = cairo.RadialGradient(cx, 420, 2, cx, 420, 46)
            rg.add_color_stop_rgba(0, 1, 1, 1, 1)
            rg.add_color_stop_rgba(1, 1, 1, 1, 0)
            ctx.set_source(rg)
            circulo(ctx, (cx, 420), 46)
            ctx.fill()

    def particulas(self, ctx):
        for x, y, vx, vy, col, vida, g, tam, tipo, edad in self.m.part:
            a = min(1, vida / 10)
            if tipo == "humo":
                ctx.set_source_rgba(*col, a * .55)
                circulo(ctx, (x, y), tam + edad * .25)
                ctx.fill()
            elif tipo == "fuego":
                ctx.set_source_rgba(*col, min(1, vida / 6))
                circulo(ctx, (x, y), tam * vida / 9)
                ctx.fill()
            elif tipo == "gota":
                ctx.set_source_rgba(*col, a)
                ctx.rectangle(round(x), round(y), 1, 2)
                ctx.fill()
            else:
                ctx.set_source_rgba(*col, a)
                ctx.rectangle(round(x), round(y), max(1, round(tam)), max(1, round(tam)))
                ctx.fill()

    def rayos_x(self, ctx, J, k, hueso, quien):
        ctx.set_source_rgba(.02, .05, .16, .9)
        ctx.rectangle(-400, -400, 1200, 1400)
        ctx.fill()
        bl = (.86, .97, 1)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(.4, .8, 1, .3)
        for i in (0, 1):
            for a, b, w in ((J["hombro"][i], J["codo"][i], 8), (J["codo"][i], J["mano"][i], 7),
                            (J["cadera"][i], J["rodilla"][i], 11), (J["rodilla"][i], J["pie"][i], 8)):
                segmento(ctx, a, b, w, w * .8)
                ctx.fill()
        u = norm(vec(J["P"], J["cuello"]))
        r = (-u[1], u[0])
        punto = None
        ctx.set_line_width(3)

        def linea(a, b, roto=False):
            nonlocal punto
            ctx.set_source_rgb(*bl)
            if roto and k >= 6:
                sep = min(1, (k - 6) / 4) * 4
                m = lerp(a, b, .5)
                d_ = norm(vec(a, b))
                ctx.move_to(*a)
                ctx.line_to(m[0] - d_[0] * sep, m[1] - d_[1] * sep)
                ctx.move_to(m[0] + d_[0] * sep, m[1] + d_[1] * sep + sep * .5)
                ctx.line_to(*b)
                punto = m
            else:
                ctx.move_to(*a)
                ctx.line_to(*b)
            ctx.stroke()
        brazo_roto = 0 if quien == "FUEGO" else 1
        for i in (0, 1):
            linea(J["hombro"][i], J["codo"][i])
            linea(J["codo"][i], J["mano"][i], hueso == "brazo" and i == brazo_roto)
            linea(J["cadera"][i], J["rodilla"][i])
            linea(J["rodilla"][i], J["pie"][i], hueso == "pierna" and i == 0)
        linea(J["P"], J["cuello"])
        linea(J["hombro"][0], J["hombro"][1])
        for kk, yy in enumerate((15, 12, 9, 6)):
            c = (J["P"][0] + u[0] * yy * S, J["P"][1] + u[1] * yy * S)
            linea((c[0] - r[0] * 8 * S, c[1] - r[1] * 8 * S),
                  (c[0] + r[0] * 8 * S, c[1] + r[1] * 8 * S), hueso == "costillas" and kk == 1)
        ctx.set_source_rgb(*bl)
        circulo(ctx, J["cabeza"], 6 * S)
        ctx.fill()
        ctx.set_source_rgb(.02, .05, .16)
        for x in (-2.4, 2.4):
            circulo(ctx, (J["cabeza"][0] + x * S, J["cabeza"][1]), 1.5 * S)
            ctx.fill()
        if hueso == "mandibula":
            cx, cy = J["cabeza"]
            sep = min(1, max(0, k - 6) / 4) * 3
            ctx.set_source_rgb(*bl)
            ctx.move_to(cx - 5 * S, cy + 4 * S)
            ctx.line_to(cx - 1 * S - sep, cy + 8 * S + sep)
            ctx.move_to(cx + 1 * S + sep, cy + 8 * S + sep * 1.5)
            ctx.line_to(cx + 5 * S, cy + 4 * S)
            ctx.stroke()
            if k >= 6:
                punto = (cx, cy + 8 * S)
        if punto and k < 14:
            rg = cairo.RadialGradient(*punto, 0, *punto, 18)
            rg.add_color_stop_rgba(0, 1, .3, .2, .9)
            rg.add_color_stop_rgba(1, 1, .3, .2, 0)
            ctx.set_source(rg)
            circulo(ctx, punto, 18)
            ctx.fill()
        return punto

    # ------------------------------------------------------------ camara
    def camara(self, f, s, rx):
        Ja, Jf = self.m.J["AGUA"], self.m.J["FUEGO"]
        cx = (Ja["P"][0] + Jf["P"][0]) / 2
        dist = abs(Ja["P"][0] - Jf["P"][0])
        z = max(1.45, min(2.2, 260 / max(60, dist + 60)))
        cy = 452
        if rx:
            J = self.m.J[rx[1]]
            k = suave(rx[3] / 6)
            cx = cx + (lerp(J["P"], J["cuello"], .5)[0] - cx) * k
            cy = 430 + (lerp(J["P"], J["cuello"], .5)[1] - 430) * k
            z = z + (2.6 - z) * k
        if S_RAYOS <= s < S_BOOM:
            z = 1.5
            cx = 180
        if s >= S_BOOM:
            z = max(1.0, 1.35 - (s - S_BOOM) * .01)
            cx = 180
            cy = 430
        return cx, cy, z

    def hud(self, ctx, f, s):
        for i, n in enumerate(("AGUA", "FUEGO")):
            v = vida(n, s)
            atras = vida(n, s - 8)
            x0 = 10 if i == 0 else LW - 10 - 150
            ctx.set_source_rgb(.08, .06, .1)
            ctx.rectangle(x0 - 2, 14, 154, 16)
            ctx.fill()
            for ancho, col in ((atras, (1, 1, 1)), (v, (.3, .7, 1) if n == "AGUA" else (1, .45, .15))):
                w = 150 * ancho / 100
                ctx.set_source_rgb(*col)
                if i == 0:
                    ctx.rectangle(x0, 16, w, 12)
                else:
                    ctx.rectangle(x0 + 150 - w, 16, w, 12)
                ctx.fill()
            texto(ctx, n, x0 + 4 if i == 0 else LW - 46, 46, 15, ESTILO[n]["acento"],
                  centro=i == 1)
        seg = max(0, 60 - int((f - F_PELEA) / FPS)) if f >= F_PELEA else 60
        texto(ctx, str(seg), LW / 2, 32, 20, "#FFFFFF")

    def subtitulo(self, ctx, f, s):
        d_ = None
        for t, n, txt in DIALOGOS:
            if t <= s < t + 40:
                d_ = (t, n, txt)
        if not d_:
            return
        t0, quien, txt = d_
        vis = txt[:max(1, int((s - t0 + 1) * 1.6))]
        ctx.set_source_rgba(.05, .04, .08, .75)
        ctx.rectangle(0, LH - 58, LW, 58)
        ctx.fill()
        texto(ctx, quien, LW / 2, LH - 40, 10, ESTILO[quien]["acento"], borde=None)
        tam = 16 if len(txt) <= 26 else 13
        ctx.select_font_face("DejaVu Sans", 0, 1)
        ctx.set_font_size(tam)
        ancho = ctx.text_extents(txt).x_advance
        texto(ctx, vis, LW / 2 - ancho / 2, LH - 16, tam, "#FFFFFF", centro=False)

    # --------------------------------------------------------- pantallas
    def intro(self, ctx, f):
        ctx.set_source_rgb(.04, .1, .25)
        ctx.rectangle(0, 0, LW / 2, LH)
        ctx.fill()
        ctx.set_source_rgb(.3, .06, .04)
        ctx.rectangle(LW / 2, 0, LW / 2, LH)
        ctx.fill()
        entra = suave(f / 14)
        for n, x, mir in (("AGUA", -80 + 170 * entra, False), ("FUEGO", LW + 80 - 170 * entra, True)):
            pose = POSES["guardia"] if not mir else espejo(POSES["guardia"])
            J = esqueleto(x, 300, pose, s=2.6, suelo=470)
            self.luchador(ctx, n, J, f, s=2.6)
            texto(ctx, n, x, 520, 30, ESTILO[n]["acento"])
        k = suave((f - 10) / 6)
        if k > 0:
            esc = 1 + (1 - k) * 2
            ctx.save()
            ctx.translate(LW / 2, 300)
            ctx.scale(esc, esc)
            texto(ctx, "VS", 0, 14, 56, "#FFFFFF", borde="#8E1B1F")
            ctx.restore()
        texto(ctx, "¿QUIÉN GANA?", LW / 2, 90, 26, "#FFD84A", borde="#5A2A10")

    def post(self, ctx, f):
        k = f - F_POST
        if k > 20:
            esc = 1 + max(0, 6 - (k - 20)) * .2
            ctx.save()
            ctx.translate(LW / 2, 200)
            ctx.scale(esc, esc)
            ctx.set_source_rgb(*rgb("#B3121F"))
            ctx.rectangle(-120, -30, 240, 52)
            ctx.fill()
            texto(ctx, "¡DOBLE K.O.!", 0, 8, 28, "#FFFFFF", borde="#5A0A10")
            ctx.restore()
        if k > 60:
            texto(ctx, "¿Gané...?", 80, 300, 14, ESTILO["FUEGO"]["acento"], alfa=suave((k - 60) / 8))
        if k > 90:
            texto(ctx, "Ni idea...", 280, 330, 14, ESTILO["AGUA"]["acento"], alfa=suave((k - 90) / 8))
        if k > 120:
            texto(ctx, "¿EMPATE?", LW / 2, 130, 26, "#FFD84A", alfa=suave((k - 120) / 8))

    def cta(self, ctx, f):
        t = f - F_CTA
        g = cairo.LinearGradient(0, 0, LW, 0)
        g.add_color_stop_rgb(0, .04, .12, .3)
        g.add_color_stop_rgb(.5, .12, .06, .14)
        g.add_color_stop_rgb(1, .32, .07, .04)
        ctx.set_source(g)
        ctx.paint()
        texto(ctx, "¿QUIÉN DEBIÓ GANAR?", LW / 2, 90, 22, "#FFFFFF")
        for n, x, mir in (("AGUA", 95, False), ("FUEGO", 265, True)):
            pose = POSES["victoria2"]
            J = esqueleto(x, 300, pose if not mir else espejo(pose), s=2.2, suelo=420)
            J = mover(J, 0, -abs(math.sin((f + (0 if mir else 7)) / 7)) * 6)
            self.luchador(ctx, n, J, f, s=2.2, lesion={"AGUA": "mandibula", "FUEGO": "brazo"}[n])
            texto(ctx, n, x, 460, 26, ESTILO[n]["acento"])
        if (t // 8) % 2 == 0:
            texto(ctx, "COMENTA: AGUA o FUEGO", LW / 2, 520, 18, "#FFD84A")
        texto(ctx, "PARTE 2: LA REVANCHA", LW / 2, 565, 16, "#FFFFFF")
        texto(ctx, "Sígueme para no perdértela", LW / 2, 600, 11, "#B9A9C8", borde=None)

    # ---------------------------------------------------------- fotograma
    def fotograma(self, ctx, f):
        pixel(ctx)
        if f < 40:
            self.intro(ctx, f)
            return
        if f >= F_CTA:
            self.cta(ctx, f)
            return
        s, rx = self.m.s, self.m.rx
        cx, cy, z = self.camara(f, s, rx)
        temb = 0
        for t, _, _, dano, _ in GOLPES:
            if 0 <= f - real(t) < 5 and dano >= 8:
                temb = 3
        if S_RAYOS <= s < S_BOOM:
            temb = 2
        if 0 <= s - S_BOOM < 14:
            temb = 6
        ox = random.Random(f).uniform(-temb, temb)
        oy = random.Random(f + 1).uniform(-temb, temb)
        ctx.save()
        ctx.translate(LW / 2 + ox, LH / 2 + 20 + oy)
        ctx.scale(z, z)
        ctx.translate(-cx, -cy)
        self.escenario(ctx, f, s)
        lesion = {"AGUA": None, "FUEGO": None}
        if s >= 302 + 1:
            lesion["AGUA"] = "costillas"
        if s >= 745 + 1:
            lesion["AGUA"] = "mandibula"
        if s >= 515 + 1:
            lesion["FUEGO"] = "pierna"
        if s >= 880 + 1:
            lesion["FUEGO"] = "brazo"
        for n in ("FUEGO", "AGUA"):
            cara = "normal"
            if n in self.m.rag:
                cara = "ko"
            elif any(0 <= s - t < 10 for t, _, vic, d, _ in GOLPES if vic == n and d > 0):
                cara = "dolor"
            elif n == "FUEGO" and (700 <= s < 745 or 420 <= s < 450):
                cara = "brillo"
            self.luchador(ctx, n, self.m.J[n], f, cara, lesion[n])
        self.efectos(ctx, f, s)
        self.proyectiles(ctx, f, s)
        self.particulas(ctx)
        punto = None
        if rx:
            punto = self.rayos_x(ctx, self.m.J[rx[1]], rx[3], rx[2], rx[1])
        ctx.restore()
        if rx and rx[3] >= 6:
            tam = 34 + 10 * suave((rx[3] - 6) / 3)
            ctx.save()
            ctx.translate(LW / 2, 180)
            ctx.rotate(-.1)
            texto(ctx, "¡CRACK!", 0, 0, tam, "#FFE14A", borde="#8E1B1F")
            ctx.restore()
            texto(ctx, {"costillas": "COSTILLAS", "pierna": "PIERNA", "mandibula": "MANDÍBULA",
                        "brazo": "ANTEBRAZO"}[rx[2]], LW / 2, 220, 16, "#FFFFFF")
        if s >= S_BOOM and s - S_BOOM < 5:
            ctx.set_source_rgba(1, 1, 1, 1 - (s - S_BOOM) / 5)
            ctx.paint()
        self.hud(ctx, f, s)
        if 40 <= f < F_PELEA:
            k = f - 40
            if k < 30:
                texto(ctx, "ROUND 1", LW / 2, 250, 36 + max(0, 6 - k) * 4, "#FFFFFF", borde="#1B1424")
            else:
                texto(ctx, "¡PELEA!", LW / 2, 250, 44 + max(0, 36 - k) * 4, "#FFD84A", borde="#8E1B1F")
        for t0, n, txt in ESPECIALES:
            if t0 <= s < t0 + 26 and not rx:
                y = 110 if n == "AGUA" else 140
                if t0 == 1010:
                    y = 110 if n == "AGUA" else 150
                texto(ctx, txt, LW / 2, y, 20 + max(0, 3 - (s - t0)) * 3, ESTILO[n]["acento"])
        combo = sum(1 for t in (290, 302, 322) if s >= t)
        if 290 <= s < 350 and not rx:
            texto(ctx, f"COMBO x{combo}", LW - 70, 100, 16, "#FF7A2E")
        if f >= F_POST:
            self.post(ctx, f)
        self.subtitulo(ctx, f, s)


# ================================================================ AUDIO
def lp(x, k):
    return np.convolve(x, np.ones(k) / k, mode="same")


def generar_audio(ruta, eventos):
    n = int(F_FIN / FPS * SR) + SR
    L, R = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(3)
    PAN = {"AGUA": -.5, "FUEGO": .5, "": 0}

    def poner(f, sig, p=0.0, vol=1.0):
        i = int(f / FPS * SR)
        if i >= n or i < 0:
            return
        s_ = sig[:n - i] * vol
        L[i:i + len(s_)] += s_ * (1 - p) * .7
        R[i:i + len(s_)] += s_ * (1 + p) * .7

    def golpe(v=1.0):
        s_ = bombo(.8 * v)
        r_ = ruido(.1, .35 * v, .03, rnd=rng)
        s_[:len(r_)] += r_
        return s_

    def crack():
        s_ = ruido(.14, .9, .016, agudo=True, rnd=rng)
        for k in range(6):
            c = ruido(.03, .5, .006, agudo=True, rnd=rng)
            i = int((.02 + k * .017) * SR)
            s_[i:i + len(c)] += c[:len(s_) - i]
        return s_

    def vapor(d=.5, v=.25):
        s_ = ruido(d, v, d * .6, agudo=True, rnd=rng)
        return lp(s_, 2)

    def fuego(d=.4, v=.3):
        return lp(ruido(d, v, d * .5, rnd=rng), 6) * 2

    def agua(d=.35, v=.3):
        s_ = lp(ruido(d, v, d * .4, rnd=rng), 3)
        for k in range(5):
            i = int(k * .05 * SR)
            gota = onda(rng.uniform(500, 1100), .06, "sin", .06, hasta=1600, decay=.04)
            gota = gota[:max(0, len(s_) - i)]
            s_[i:i + len(gota)] += gota
        return s_

    # musica de pelea (Mi menor, 150 bpm)
    acordes = [52, 48, 50, 47]
    mel = [[76, None, 79, 76, 74, None, 71, 74], [72, None, 76, 72, 71, None, 67, 71],
           [74, None, 78, 74, 73, None, 69, 74], [71, None, 75, 78, 76, None, 75, 71]]
    for f in range(F_PELEA - 12, F_POST, 6):
        k = (f - F_PELEA + 12) // 6
        comp, t = (k // 8) % 4, k % 8
        raiz = acordes[comp] - 12
        poner(f, onda(hz(raiz + (12 if t % 2 else 0)), .18, "tri", .22))
        if t in (0, 3, 4):
            poner(f, bombo(.42))
        if t in (2, 6):
            poner(f, caja(.18))
        poner(f, hihat(.045))
        nota = mel[comp][t]
        if nota:
            poner(f, onda(hz(nota), .16, "sq", .06, .25))
    # intro: golpes del VS
    poner(10, golpe(1.2))
    poner(10, onda(45, 1.5, "sin", .7, decay=.6))
    poner(40, golpe(.8))
    poner(70, golpe(1.0))
    poner(70, ruido(1.0, .2, .5, agudo=True, rnd=rng))
    for i, nota in enumerate((64, 67, 71, 76)):
        poner(70 + i * 2, onda(hz(nota), .2, "sq", .07, .25))
    # eventos
    for f, tipo, quien, fu in eventos:
        p = PAN.get(quien, 0)
        if tipo == "fuego":
            poner(f, golpe(.6 + fu), p)
            poner(f, fuego(), p)
        elif tipo == "agua":
            poner(f, golpe(.6 + fu), p)
            poner(f, agua(), p)
        elif tipo == "hielo":
            poner(f, golpe(.7 + fu), p)
            poner(f, onda(2200, .3, "sin", .1, decay=.15) + onda(3300, .3, "sin", .06, decay=.1), p)
        elif tipo == "golpe":
            poner(f, golpe(1.0), p)
        elif tipo == "bloqueo":
            poner(f, golpe(.5), p)
            poner(f, onda(900, .15, "sq", .05, decay=.06), p)
        elif tipo == "vapor":
            poner(f, vapor(.8, .3), p)
        elif tipo == "lanza_fuego":
            poner(f, fuego(.5, .25), p)
            poner(f, onda(200, .3, "sq", .05, .5, hasta=600), p)
        elif tipo == "lanza_agua":
            poner(f, agua(.4, .25), p)
        elif tipo == "rayosx":
            poner(f, onda(2200, .5, "sq", .035, .5), p)
        elif tipo == "crack":
            poner(f, crack() * .9, p)
            poner(f, onda(90, .3, "sin", .5, hasta=45, decay=.1), p)
            poner(f + 6, lp(onda(700, .4, "sq", .08, .5, hasta=280), 4), p)
        elif tipo == "boom":
            poner(f, golpe(1.4))
            poner(f, onda(38, 2.5, "sin", .9, decay=1.0))
            poner(f, vapor(2.5, .5))
    # latigos, ola, hielo, carga y rayos
    for s0 in (178, 502):
        poner(real(s0), onda(400, .25, "sq", .05, .5, hasta=1400), -.5)
    poner(real(620), agua(1.0, .35), -.5)
    poner(real(830), onda(1500, 1.0, "sin", .05, hasta=3000), -.5)
    for s0, p in ((420, .5), (700, .5), (1010, 0)):
        poner(real(s0), fuego(1.2, .3), p)
        m = int(1.2 * SR)
        poner(real(s0), ruido(1.2, .15, 99, agudo=True, rnd=rng) * np.linspace(0, 1, m) ** 2)
    m = int((real(S_BOOM) - real(S_RAYOS)) / FPS * SR)
    rug = lp(rng.uniform(-1, 1, m), 4) * .3 + lp(rng.uniform(-1, 1, m), 40) * 1.2
    rug *= np.linspace(.6, 1.2, m) * (1 + .3 * np.sin(np.arange(m) / SR * 2 * np.pi * 9))
    poner(real(S_RAYOS), rug * .5)
    # despues: campanas de K.O. y calma
    for k in range(3):
        poner(F_POST + 20 + k * 7, onda(1250, .9, "sin", .12, decay=.35) + onda(2510, .9, "sin", .06, decay=.2))
    for f in range(F_POST + 30, F_FIN, 12):
        k = (f - F_POST) // 12
        poner(f, onda(hz((64, 67, 71, 76, 71, 67)[k % 6]), .3, "tri", .07, decay=.25))
    poner(F_CTA, onda(hz(72), .12, "sq", .1))
    poner(F_CTA + 5, onda(hz(79), .3, "sq", .1, decay=.3))

    est = np.stack([L, R], axis=1)
    est = np.tanh(est * 1.05)
    est = est / np.max(np.abs(est)) * .8
    est = est[:int(F_FIN / FPS * SR)]
    with wave.open(ruta, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((est * 32767).astype(np.int16).tobytes())


# ================================================================= main
def main():
    a = argparse.ArgumentParser(description="Agua vs Fuego")
    a.add_argument("--salida", default="agua_vs_fuego")
    a.add_argument("--fotograma", type=int)
    args = a.parse_args()
    salida = os.path.abspath(args.salida)
    sup = cairo.ImageSurface(cairo.FORMAT_RGB24, LW, LH)
    ctx = cairo.Context(sup)
    if args.fotograma is not None:
        m = Mundo()
        for f in range(args.fotograma + 1):
            m.paso(f)
        Dibujo(m).fotograma(ctx, args.fotograma)
        sup.write_to_png(salida + "_lowres.png")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", salida + "_lowres.png",
                        "-vf", "scale=1080:1920:flags=neighbor", salida + ".png"])
        print(salida + ".png")
        return
    m = Mundo()
    for f in range(F_FIN):
        m.paso(f)
    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    generar_audio(audio, m.eventos)
    m = Mundo()
    dib = Dibujo(m)
    ff = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
        "-s", f"{LW}x{LH}", "-r", str(FPS), "-i", "-", "-i", audio,
        "-vf", "scale=1080:1920:flags=neighbor,format=yuv420p",
        "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", salida + ".mp4"], stdin=subprocess.PIPE)
    for f in range(F_FIN):
        m.paso(f)
        dib.fotograma(ctx, f)
        sup.flush()
        ff.stdin.write(bytes(sup.get_data()))
    ff.stdin.close()
    ff.wait()
    print(f"Video guardado: {salida}.mp4 ({F_FIN / FPS:.1f} s)")


if __name__ == "__main__":
    main()
