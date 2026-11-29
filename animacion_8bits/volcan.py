"""
"¿QUIEN AGUANTA MAS?" EP. 3 - EL VOLCAN  (60 s, estilo pixel detallado)

Motor nuevo respecto al Ep. 2:
  * FISICAS: rocas con gravedad, rebote, giro y rotura en fragmentos;
    munecos de trapo (ragdoll, integracion de Verlet con restricciones)
    cuando alguien queda K.O.; capa y cintas con tela simulada.
  * FLUIDEZ: biblioteca de poses + fotogramas clave interpolados con
    suavizado, respiracion, apoyo automatico de los pies en el suelo.
  * DETALLE: lienzo 360x640 (x3), personajes mas grandes con sombreado de
    musculos (luz arriba-izquierda), manos, pies y caras definidas.

Historia: la erupcion empieza y llueven rocas sobre 4 plataformas.
  EGO        ESCUDO DE ORO: rebota todo... hasta que se mira en la lava.
  MOTIVACION SUPER VELOCIDAD: esquiva 12 rocas... y se agota.
  ENOJO      PUNO DE FUEGO: revienta rocas... hasta que llega la gigante.
  DISCIPLINA MOVIMIENTO MINIMO: gasta lo justo y cruza la lava paso a paso.
Lesiones de dibujos animados (rayos X), sin sangre; al final todos viven.

Uso:
    python volcan.py                     # video completo (60 s)
    python volcan.py --fotograma 300     # un fotograma (PNG)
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
from inundacion import circulo, kf, pixel, poligono, rgb, segmento, suave, texto

LW, LH = 360, 640
FPS, SR = 30, 44100
HEAD, PIE = 56, 56
PW, PH = 180, 264
PANEL = {"ENOJO": (0, HEAD), "DISCIPLINA": (180, HEAD),
         "MOTIVACION": (0, HEAD + PH), "EGO": (180, HEAD + PH)}
ORDEN = ["ENOJO", "DISCIPLINA", "MOTIVACION", "EGO"]
S = 1.3                                   # escala de los personajes
G = 0.22                                  # gravedad (px / fotograma^2)
PLAT_Y, PLAT_X0, PLAT_X1 = 205, 24, 156
X0 = 90
LUZ = (-0.6, -0.8)
CONT = rgb("#170F1C")


def lava_y(n, f):
    y = 240 - 12 * suave(f / 1250)
    if n == "DISCIPLINA" and f > 1300:
        y -= 6 * suave((f - 1300) / 100)
    return y


# --------------------------------------------------------------- personajes
PJ = {
    "ENOJO": {"piel": "#D64A3A", "sombra": "#962620", "luz": "#F07A5E",
              "short": "#26212E", "acento": "#FF5A3C"},
    "DISCIPLINA": {"piel": "#A5683F", "sombra": "#6E3F22", "luz": "#C98A5C",
                   "short": "#F2F2F2", "pantalon": True, "camisa": "gi",
                   "acento": "#4C8DFF"},
    "MOTIVACION": {"piel": "#F6C8A0", "sombra": "#CF8C62", "luz": "#FFE2C6",
                   "short": "#2F6FD6", "camisa": "tirantes", "acento": "#FF9A2E"},
    "EGO": {"piel": "#F2B983", "sombra": "#BF7D4A", "luz": "#FFD9AE",
            "short": "#8A3CC4", "acento": "#C77DFF", "musculo": 1.22},
}

# ------------------------------------------------------------------ poses
# brazos: ((arriba, antebrazo) izq, der), piernas: ((muslo, pierna) izq, der)
# angulos absolutos: 0 = abajo, 90 = derecha, 180 = arriba, -90 = izquierda
POSES = {
    "pie": dict(torso=0, brazos=((-10, -4), (10, 4)), piernas=((-6, -2), (6, 2))),
    "guardia": dict(torso=4, brazos=((-35, 150), (28, 160)), piernas=((-20, -4), (22, 8))),
    "esq_i": dict(torso=-20, brazos=((-70, -95), (45, 120)), piernas=((-32, -12), (10, -4))),
    "esq_d": dict(torso=20, brazos=((-45, -120), (70, 95)), piernas=((-10, 4), (32, 12))),
    "punch_d": dict(torso=12, brazos=((-35, 160), (95, 92)), piernas=((-28, -10), (22, 12))),
    "punch_i": dict(torso=-8, brazos=((-95, -92), (35, 160)), piernas=((-22, -8), (26, 10))),
    "uppercut": dict(torso=8, brazos=((-35, 160), (120, 175)), piernas=((-25, -8), (25, 15))),
    "flex": dict(torso=0, brazos=((-95, 165), (95, 195)), piernas=((-9, 0), (9, 0))),
    "cruzado": dict(torso=0, brazos=((-30, 60), (30, -60)), piernas=((-8, 0), (8, 0))),
    "admira": dict(torso=14, brazos=((-20, 20), (140, 215)), piernas=((-6, 4), (12, 6))),
    "sorpresa": dict(torso=-6, brazos=((-140, -170), (140, 170)), piernas=((-10, 0), (12, 0))),
    "golpeado": dict(torso=-22, brazos=((-120, -150), (110, 150)), piernas=((-25, -5), (28, 10))),
    "palma": dict(torso=10, brazos=((-40, 150), (110, 130)), piernas=((-24, -8), (24, 10))),
    "zen": dict(torso=0, brazos=((-28, 150), (28, 210)), piernas=((-22, -5), (22, 5))),
    "cansado": dict(torso=28, brazos=((-5, 18), (14, -10)), piernas=((-16, 6), (18, -4))),
    "agacha": dict(torso=18, brazos=((-30, -10), (40, 20)), piernas=((-60, 15), (55, -20))),
    "aire": dict(torso=8, brazos=((-140, -165), (140, 165)), piernas=((-70, 10), (75, -15))),
    "balance": dict(torso=0, brazos=((-92, -92), (92, 92)), piernas=((-12, 0), (12, 0))),
    "victoria": dict(torso=0, brazos=((-40, 40), (170, 180)), piernas=((-9, 0), (9, 0))),
    "victoria2": dict(torso=0, brazos=((-160, -175), (160, 175)), piernas=((-12, 0), (12, 0))),
}


def mezcla_pose(a, b, t):
    def m(x, y):
        return x + (y - x) * t
    return dict(torso=m(a["torso"], b["torso"]),
                brazos=tuple(tuple(m(a["brazos"][i][j], b["brazos"][i][j]) for j in (0, 1))
                             for i in (0, 1)),
                piernas=tuple(tuple(m(a["piernas"][i][j], b["piernas"][i][j]) for j in (0, 1))
                              for i in (0, 1)))


def dirv(a):
    r = math.radians(a)
    return math.sin(r), math.cos(r)


def esqueleto(x, y, pose, s=S, suelo=None):
    """Articulaciones a partir de la pelvis y una pose. Con `suelo`, apoya los pies."""
    to = math.radians(pose["torso"])
    u = (math.sin(to), -math.cos(to))
    r = (math.cos(to), math.sin(to))

    def mas(p, v, k):
        return (p[0] + v[0] * k * s, p[1] + v[1] * k * s)
    P = (x, y)
    J = {"P": P, "cuello": mas(P, u, 21)}
    J["cabeza"] = mas(J["cuello"], u, 7.5)
    J["hombro"] = [mas(mas(P, u, 19), r, -10), mas(mas(P, u, 19), r, 10)]
    J["cadera"] = [mas(P, r, -4.5), mas(P, r, 4.5)]
    J["codo"], J["mano"], J["rodilla"], J["pie"] = [], [], [], []
    for i in (0, 1):
        a1, a2 = pose["brazos"][i]
        e = mas(J["hombro"][i], dirv(a1), 12)
        J["codo"].append(e)
        J["mano"].append(mas(e, dirv(a2), 11))
        l1, l2 = pose["piernas"][i]
        k = mas(J["cadera"][i], dirv(l1), 16)
        J["rodilla"].append(k)
        J["pie"].append(mas(k, dirv(l2), 15))
    if suelo is not None:
        dy = suelo - 2 * s - max(J["pie"][0][1], J["pie"][1][1])
        J = mover(J, 0, dy)
    return J


def mover(J, dx, dy):
    out = {}
    for k, v in J.items():
        if isinstance(v, list):
            out[k] = [(p[0] + dx, p[1] + dy) for p in v]
        else:
            out[k] = (v[0] + dx, v[1] + dy)
    return out


def vec(a, b):
    return b[0] - a[0], b[1] - a[1]


def norm(v):
    n = math.hypot(*v) or 1
    return v[0] / n, v[1] / n


# ================================================================ GUION
T_KO = {"MOTIVACION": 750, "ENOJO": 972, "EGO": 1172}
RX = [(730, "MOTIVACION", "costillas"), (950, "ENOJO", "brazo"),
      (1150, "EGO", "mandibula")]
DRX = 18
F_FINAL, F_GRUPO, F_CTA, F_FIN = 1250, 1530, 1680, 1800
F_ERUPCION = 15
ESCUDO = (100, 1130)
SALTOS = [1345, 1385, 1425, 1468]   # Disciplina cruza la lava (4 saltos)
PIEDRAS = [(97, 1, 0), (116, 3, 2), (135, 0, 4)]   # (x, desfase y, fase)
ACANTILADO_X = 152

PLANOS = [(55, 112, "EGO"), (150, 300, "MOTIVACION"), (360, 510, "ENOJO"),
          (560, 680, "DISCIPLINA"), (680, 780, "MOTIVACION"),
          (830, 1000, "ENOJO"), (1050, 1200, "EGO"), (F_FINAL, F_GRUPO, "DISCIPLINA")]

DIALOGOS = [
    (20, "EGO", "Hasta el volcán me aplaude."),
    (88, "EGO", "¡¡MI CORONA!!"),
    (125, "ENOJO", "¿Lluvia de rocas? ¡Perfecto!"),
    (165, "MOTIVACION", "¡Ni me van a tocar!"),
    (250, "MOTIVACION", "¡Doce seguidas!"),
    (372, "ENOJO", "¡VENGAN DE UNA EN UNA!"),
    (450, "ENOJO", "¡MÁS! ¡QUIERO MÁS!"),
    (572, "DISCIPLINA", "No gastes de más."),
    (630, "DISCIPLINA", "Solo lo necesario."),
    (695, "MOTIVACION", "Necesito... un descanso..."),
    (760, "MOTIVACION", "Mañana... sigo..."),
    (840, "ENOJO", "¿Esa gigante? ¡Es MÍA!"),
    (975, "ENOJO", "Gané... ¿no?"),
    (1060, "EGO", "Inquebrantable."),
    (1088, "EGO", "¿Ese guapo de la lava soy yo?"),
    (1136, "EGO", "¿Y mi escudo?"),
    (1162, "EGO", "¡MI CARA PERFECTA!"),
    (1265, "DISCIPLINA", "Respira."),
    (1325, "DISCIPLINA", "Un paso."),
    (1395, "DISCIPLINA", "Y otro."),
    (1500, "DISCIPLINA", "Paso a paso."),
]
PODER = [(100, "EGO", "¡ESCUDO DE ORO!"), (156, "MOTIVACION", "¡SÚPER VELOCIDAD!"),
         (364, "ENOJO", "¡PUÑO DE FUEGO!"), (562, "DISCIPLINA", "MOVIMIENTO MÍNIMO"),
         (1318, "DISCIPLINA", "¡PASO A PASO!")]
ENERGIA = {
    "MOTIVACION": [(0, 100), (150, 100), (300, 70), (680, 12), (750, 0)],
    "ENOJO": [(0, 100), (360, 96), (520, 70), (830, 45), (972, 0)],
    "EGO": [(0, 100), (1130, 88), (1172, 0)],
    "DISCIPLINA": [(0, 72), (1250, 70), (1500, 66)],
}

# Esquivas de Motivacion (fotograma en que pasa la roca)
ESQUIVAS = [170, 186, 200, 213, 225, 236, 246, 255, 264, 273, 282, 290,
            330, 370, 420, 480, 550, 620]
GOLPES_ENOJO = [380, 398, 416, 434, 452, 470, 488, 503, 540, 580, 630, 690, 760, 810]
DESVIOS = [590, 650, 720, 800, 880, 960, 1040, 1120, 1200]
ESCUDO_REBOTES = [125, 175, 230, 290, 360, 430, 520, 610, 700, 800, 900, 1000, 1070, 1110]


def claves(n):
    """Fotogramas clave de cada personaje: (f, pose, x, extra)."""
    k = []
    if n == "EGO":
        k = [(0, "flex", X0), (80, "flex", X0), (86, "golpeado", X0 - 4), (100, "cruzado", X0),
             (280, "cruzado", X0), (300, "flex", X0), (480, "flex", X0), (500, "cruzado", X0),
             (700, "cruzado", X0), (720, "flex", X0), (880, "flex", X0), (900, "cruzado", X0),
             (1075, "cruzado", X0), (1090, "admira", X0 + 6), (1128, "admira", X0 + 6),
             (1136, "sorpresa", X0 + 2), (1149, "sorpresa", X0 + 2), (1153, "golpeado", X0 - 2)]
    elif n == "MOTIVACION":
        k = [(0, "pie", X0), (150, "guardia", X0)]
        lado = 1
        for t in ESQUIVAS:
            k.append((t - 7, "guardia", k[-1][2]))
            nx = X0 + lado * 24
            k.append((t - 2, "esq_d" if lado > 0 else "esq_i", nx))
            k.append((t + 5, "guardia", nx))
            lado = -lado
        k += [(660, "guardia", X0), (690, "cansado", X0), (728, "cansado", X0),
              (733, "golpeado", X0 - 3)]
    elif n == "ENOJO":
        k = [(0, "guardia", X0)]
        for i, t in enumerate(GOLPES_ENOJO):
            p = "punch_d" if i % 2 == 0 else "punch_i"
            k += [(t - 6, "guardia", X0), (t, p, X0 + 3), (t + 6, "guardia", X0)]
        k += [(900, "guardia", X0), (940, "agacha", X0 - 2), (950, "uppercut", X0 + 4),
              (958, "uppercut", X0 + 4), (966, "golpeado", X0 - 4)]
    elif n == "DISCIPLINA":
        k = [(0, "pie", X0), (60, "zen", X0)]
        for t in DESVIOS:
            k += [(t - 8, "zen", X0), (t - 1, "palma", X0 + 2), (t + 7, "zen", X0)]
        k += [(1260, "balance", X0), (1330, "balance", X0)]
        xs = [X0] + [p[0] for p in PIEDRAS] + [ACANTILADO_X + 4]
        for i, t in enumerate(SALTOS):
            k += [(t - 8, "agacha", xs[i]), (t, "aire", (xs[i] + xs[i + 1]) / 2),
                  (t + 9, "agacha", xs[i + 1]), (t + 16, "balance" if i < len(SALTOS) - 1 else "pie", xs[i + 1])]
        k += [(1500, "victoria", xs[-1]), (1530, "victoria2", xs[-1])]
    return sorted(k, key=lambda c: c[0])


CLAVES = {n: claves(n) for n in ORDEN}


def suelo_de(n, x, f):
    """Altura del suelo bajo el personaje (plataforma, piedras o acantilado)."""
    if n == "DISCIPLINA" and f >= 1330:
        if x >= ACANTILADO_X - 6:
            return 168
        for px, dy, fase in PIEDRAS:
            if abs(x - px) < 10:
                return lava_y(n, f) - 4 + dy + math.sin(f / 9 + fase) * 1.5
        return lava_y(n, f) - 4
    if n == "DISCIPLINA" and f >= 1260:
        return PLAT_Y + (x - 90) * math.tan(math.radians(inclinacion(f)))
    return PLAT_Y


def inclinacion(f):
    if f < 1260:
        return 0.0
    return -8 * suave((f - 1260) / 40) + 3 * math.sin((f - 1260) / 9) * suave((f - 1260) / 20)


def pose_en(n, f):
    """Esqueleto del personaje (sin fisica) con poses interpoladas."""
    ks = CLAVES[n]
    a = ks[0]
    b = ks[-1]
    for i in range(len(ks) - 1):
        if ks[i][0] <= f < ks[i + 1][0]:
            a, b = ks[i], ks[i + 1]
            break
    else:
        if f >= ks[-1][0]:
            a = b = ks[-1]
    t = 0 if b[0] == a[0] else suave((f - a[0]) / (b[0] - a[0]))
    pose = mezcla_pose(POSES[a[1]], POSES[b[1]], t)
    x = a[2] + (b[2] - a[2]) * t
    resp = math.sin(f / 11 + ORDEN.index(n)) * .6           # respiracion
    pose["brazos"] = tuple((br[0] + resp * (2 if i else -2), br[1]) for i, br in
                           enumerate(pose["brazos"]))
    if n == "DISCIPLINA" and f >= 1260:                      # equilibrio
        pose["torso"] += -inclinacion(f) * .8
    J = esqueleto(x, 140, pose, suelo=suelo_de(n, x, f))
    J = mover(J, 0, resp * .5)
    if n == "DISCIPLINA" and 1330 <= f < 1500:               # saltos
        for t0 in SALTOS:
            if t0 - 8 <= f < t0 + 9:
                k = (f - (t0 - 8)) / 17
                J = mover(J, 0, -32 * 4 * k * (1 - k))
    return J, pose["torso"]


# ================================================================ FISICA
class Roca:
    def __init__(self, x, y, vx, vy, r, rnd, caliente=True, tipo="roca"):
        self.x, self.y, self.vx, self.vy, self.r = x, y, vx, vy, r
        self.ang, self.va = rnd.uniform(0, 6.28), rnd.uniform(-.15, .15)
        lados = 7 if r > 4 else 5
        self.forma = [(math.cos(i * 6.283 / lados) * r * rnd.uniform(.75, 1.15),
                       math.sin(i * 6.283 / lados) * r * rnd.uniform(.75, 1.15))
                      for i in range(lados)]
        self.caliente = caliente
        self.tipo = tipo
        self.vivo = True
        self.llega = None                  # (fotograma, efecto)
        self.calor = 1.0


class Ragdoll:
    """Muneco de trapo: puntos con integracion de Verlet + restricciones."""
    NOMBRES = ["cabeza", "cuello", "P", "hombro0", "hombro1", "codo0", "codo1",
               "mano0", "mano1", "cadera0", "cadera1", "rodilla0", "rodilla1",
               "pie0", "pie1"]
    HUESOS = [("cabeza", "cuello"), ("cuello", "P"), ("cuello", "hombro0"),
              ("cuello", "hombro1"), ("hombro0", "hombro1"), ("hombro0", "codo0"),
              ("codo0", "mano0"), ("hombro1", "codo1"), ("codo1", "mano1"),
              ("P", "cadera0"), ("P", "cadera1"), ("cadera0", "cadera1"),
              ("hombro0", "cadera0"), ("hombro1", "cadera1"), ("hombro0", "cadera1"),
              ("hombro1", "cadera0"), ("cadera0", "rodilla0"), ("rodilla0", "pie0"),
              ("cadera1", "rodilla1"), ("rodilla1", "pie1"), ("cabeza", "hombro0"),
              ("cabeza", "hombro1")]

    def __init__(self, J, v, rnd):
        self.p = {}
        for nombre in self.NOMBRES:
            base = nombre.rstrip("01")
            val = J[base][int(nombre[-1])] if nombre[-1] in "01" else J[base]
            self.p[nombre] = list(val)
        self.prev = {}
        py = J["P"][1]
        alto = max(1.0, py - J["cabeza"][1])
        for k, val in self.p.items():
            jit = (rnd.uniform(-.4, .4), rnd.uniform(-.4, .4))
            h = (py - val[1]) / alto                      # 1 en la cabeza, <0 en los pies
            fx = v[0] * (.2 + 1.2 * h)
            fy = v[1] * (.6 + .6 * max(0.0, h))
            self.prev[k] = [val[0] - fx - jit[0], val[1] - fy - jit[1]]
        self.largo = {(a, b): math.dist(self.p[a], self.p[b]) for a, b in self.HUESOS}
        self.golpes = []

    def paso(self, f, suelo, limites=(PLAT_X0 + 2, PLAT_X1 - 2)):
        for k in self.p:
            x, y = self.p[k]
            px, py = self.prev[k]
            vx, vy = (x - px) * .99, (y - py) * .99
            self.prev[k] = [x, y]
            self.p[k] = [x + vx, y + vy + G]
        for _ in range(8):
            for (a, b), L in self.largo.items():
                pa, pb = self.p[a], self.p[b]
                dx, dy = pb[0] - pa[0], pb[1] - pa[1]
                dd = math.hypot(dx, dy) or 1e-6
                c = (dd - L) / dd * .5
                pa[0] += dx * c
                pa[1] += dy * c
                pb[0] -= dx * c
                pb[1] -= dy * c
            for k, pt in self.p.items():
                lim = suelo - (3 if k == "cabeza" else 1.5)
                if pt[1] > lim:
                    vy = pt[1] - self.prev[k][1]
                    if vy > 2.2 and k in ("cabeza", "P"):
                        self.golpes.append((f, min(1, vy / 6)))
                    pt[1] = lim
                    self.prev[k][0] = pt[0] - (pt[0] - self.prev[k][0]) * .6   # friccion
                pt[0] = min(limites[1], max(limites[0], pt[0]))

    def J(self):
        g = self.p
        return {"cabeza": tuple(g["cabeza"]), "cuello": tuple(g["cuello"]), "P": tuple(g["P"]),
                **{k: [tuple(g[k + "0"]), tuple(g[k + "1"])]
                   for k in ("hombro", "codo", "mano", "cadera", "rodilla", "pie")}}


class Cadena:
    """Tela/cinta: cadena de puntos con gravedad, viento y restricciones."""

    def __init__(self, ancla, n, largo):
        self.p = [[ancla[0], ancla[1] + i * largo] for i in range(n)]
        self.prev = [p[:] for p in self.p]
        self.largo = largo

    def paso(self, ancla, f, viento=(0, -.05), rnd=None):
        self.p[0] = list(ancla)
        for i in range(1, len(self.p)):
            x, y = self.p[i]
            px, py = self.prev[i]
            racha = math.sin(f / 7 + i) * .05
            self.prev[i] = [x, y]
            self.p[i] = [x + (x - px) * .95 + viento[0] + racha,
                         y + (y - py) * .95 + G * .5 + viento[1]]
        for _ in range(4):
            for i in range(1, len(self.p)):
                a, b = self.p[i - 1], self.p[i]
                dx, dy = b[0] - a[0], b[1] - a[1]
                dd = math.hypot(dx, dy) or 1e-6
                c = (dd - self.largo) / dd
                if i == 1:
                    b[0] -= dx * c
                    b[1] -= dy * c
                else:
                    a[0] += dx * c * .5
                    a[1] += dy * c * .5
                    b[0] -= dx * c * .5
                    b[1] -= dy * c * .5


class Mundo:
    """Toda la simulacion; registra eventos para el sonido."""

    def __init__(self):
        self.rnd = random.Random(21)
        self.rocas = {n: [] for n in ORDEN}
        self.part = {n: [] for n in ORDEN}
        self.rag = {}
        self.eventos = []
        self.corona = None                       # corona voladora de Ego
        self.telas = {}
        self.programa = self.programar()
        self.J = {}

    # -------------------------------------------------- rocas programadas
    def programar(self):
        """Rocas que llegan a un punto exacto en un fotograma exacto."""
        prog = []
        r = random.Random(5)

        def roca(n, t, objetivo, efecto, radio=None, vuelo=None):
            vuelo = vuelo or r.randint(34, 46)
            sx = objetivo[0] + r.uniform(-50, 50)
            sx = min(PW - 10, max(10, sx))
            sy = -14
            vx = (objetivo[0] - sx) / vuelo
            vy = (objetivo[1] - sy - .5 * G * vuelo * vuelo) / vuelo
            prog.append((t - vuelo, n, sx, sy, vx, vy, radio or r.uniform(5, 8), (t, efecto)))

        J, _ = pose_en("EGO", 85)
        roca("EGO", 85, (J["cabeza"][0], J["cabeza"][1] - 9 * S), "corona", 5)
        for t in ESCUDO_REBOTES:
            J, _ = pose_en("EGO", t)
            roca("EGO", t, (J["cabeza"][0] + r.uniform(-8, 8), J["cabeza"][1] - 34), "escudo")
        J, _ = pose_en("EGO", 1150)
        roca("EGO", 1150, J["cabeza"], "golpe", 7)
        for t in ESQUIVAS:
            J, _ = pose_en("MOTIVACION", t - 9)
            roca("MOTIVACION", t, (J["cabeza"][0], J["cabeza"][1]), "pasa", None, 30)
        J, _ = pose_en("MOTIVACION", 730)
        roca("MOTIVACION", 730, J["cuello"], "golpe", 9)
        for i, t in enumerate(GOLPES_ENOJO):
            J, _ = pose_en("ENOJO", t)
            m = J["mano"][1 if i % 2 == 0 else 0]
            roca("ENOJO", t, (m[0] + (3 if i % 2 == 0 else -3), m[1]), "romper")
        J, _ = pose_en("ENOJO", 950)
        roca("ENOJO", 950, (J["mano"][1][0] + 6, J["mano"][1][1] - 16), "gigante", 22, 70)
        for t in DESVIOS:
            J, _ = pose_en("DISCIPLINA", t)
            roca("DISCIPLINA", t, (J["mano"][1][0] + 4, J["mano"][1][1] - 2), "desviar")
        return sorted(prog, key=lambda p: p[0])

    def evento(self, f, tipo, n, fuerza=1.0):
        self.eventos.append((f, tipo, n, fuerza))

    # -------------------------------------------------------------- paso
    def paso(self, f):
        for n in ORDEN:                                    # esqueletos
            if n in self.rag:
                self.rag[n].paso(f, PLAT_Y)
                self.J[n] = self.rag[n].J()
            else:
                self.J[n], _ = pose_en(n, f)
            if T_KO.get(n) == f:                           # empieza el ragdoll
                v = {"MOTIVACION": (-2.2, -2.6), "ENOJO": (-2.6, -2.2),
                     "EGO": (-2.2, -2.8)}[n]
                self.rag[n] = Ragdoll(self.J[n], v, self.rnd)
                self.evento(f, "ko", n)
            if n in self.rag:
                for (fg, fu) in self.rag[n].golpes:
                    if fg == f:
                        self.evento(f, "golpe_suelo", n, fu)
        # tela: capa de Ego y cintas de Disciplina
        Je = self.J["EGO"]
        for i in (0, 1):
            clave = f"capa{i}"
            if clave not in self.telas:
                self.telas[clave] = Cadena(Je["hombro"][i], 7, 6.5)
            self.telas[clave].paso(Je["hombro"][i], f, viento=(.05 * (1 if i else -1), -.06))
        Jd = self.J["DISCIPLINA"]
        cab = Jd["cabeza"]
        u = norm(vec(Jd["P"], Jd["cuello"]))
        ancla = (cab[0] - 7 * S * -u[1] * -1 - 6 * S, cab[1] - 3 * S)
        if "cinta" not in self.telas:
            self.telas["cinta"] = Cadena(ancla, 6, 3.5)
        self.telas["cinta"].paso(ancla, f, viento=(-.08, -.09))

        # rocas programadas
        for (t0, n, sx, sy, vx, vy, rr, llega) in self.programa:
            if t0 == f:
                ro = Roca(sx, sy, vx, vy, rr, self.rnd)
                ro.llega = llega
                self.rocas[n].append(ro)
        # rocas de ambiente (caen lejos de los personajes)
        if f >= F_ERUPCION and f < F_GRUPO and f % 9 == 0:
            for n in ORDEN:
                x = self.rnd.choice([self.rnd.uniform(2, 20), self.rnd.uniform(160, 178)])
                ro = Roca(x, -12, self.rnd.uniform(-.5, .5), self.rnd.uniform(0, 1.5),
                          self.rnd.uniform(2.5, 6), self.rnd)
                self.rocas[n].append(ro)
        if f == F_ERUPCION:
            for n in ORDEN:
                self.evento(f, "erupcion", n)
        for n in ORDEN:
            self.mover_rocas(n, f)
            self.mover_particulas(n, f)
        if self.corona:
            c = self.corona
            c[0] += c[2]
            c[1] += c[3]
            c[3] += G
            c[4] += c[5]
            if c[1] > PLAT_Y - 3:
                c[1] = PLAT_Y - 3
                if abs(c[3]) > 1.2:
                    self.evento(f, "tink", "EGO", min(1, abs(c[3]) / 4))
                c[3] *= -.45
                c[2] *= .7
                c[5] *= .6
        self.ambiente(f)

    def mover_rocas(self, n, f):
        vivas = []
        lava = lava_y(n, f)
        J = self.J[n]
        for ro in self.rocas[n]:
            ro.x += ro.vx
            ro.y += ro.vy
            ro.vy += G
            ro.ang += ro.va
            ro.calor = max(.25, ro.calor - .004)
            if ro.llega and ro.llega[0] == f:
                self.efecto(n, ro, ro.llega[1], f, J)
                ro.llega = None
            escudo = n == "EGO" and ESCUDO[0] <= f < ESCUDO[1]
            if escudo and n not in self.rag:                 # cupula dorada
                c = (J["cabeza"][0], J["cabeza"][1] + 6)
                rad = 30
                dx, dy = ro.x - c[0], ro.y - c[1]
                dd = math.hypot(dx, dy)
                if dd < rad + ro.r and dy < 8:
                    nx, ny = dx / dd, dy / dd
                    vn = ro.vx * nx + ro.vy * ny
                    if vn < 0:
                        ro.vx -= 1.8 * vn * nx
                        ro.vy -= 1.8 * vn * ny
                        ro.va = -ro.va * 1.5
                        ro.x, ro.y = c[0] + nx * (rad + ro.r), c[1] + ny * (rad + ro.r)
                        self.evento(f, "escudo", n, min(1, abs(vn) / 4))
                        self.chispas(n, c[0] + nx * rad, c[1] + ny * rad, [(1, .9, .4)], 6)
            sobre = PLAT_X0 < ro.x < PLAT_X1 and n != "DISCIPLINA" or (
                n == "DISCIPLINA" and f < 1330 and PLAT_X0 < ro.x < PLAT_X1)
            if sobre and ro.y + ro.r > PLAT_Y and ro.vy > 0 and ro.y < PLAT_Y + 6:
                ro.y = PLAT_Y - ro.r
                if ro.vy > 1.5:
                    self.evento(f, "roca_suelo", n, min(1, ro.r * ro.vy / 40))
                    self.chispas(n, ro.x, PLAT_Y, [(.5, .4, .35), (1, .6, .2)], 3)
                ro.vy *= -.32
                ro.vx *= .82
                ro.va = ro.vx / max(1, ro.r)
                if abs(ro.vy) < .5:
                    ro.vy = 0
                    ro.vx *= .9
                    ro.quieta = getattr(ro, "quieta", 0) + 1
            if ro.y - ro.r > lava:                           # se hunde en la lava
                self.evento(f, "lava", n, min(1, ro.r / 8))
                for _ in range(4):
                    self.part[n].append([ro.x, lava, self.rnd.uniform(-1, 1),
                                         self.rnd.uniform(-2.5, -1), (1, .6, .1), 20, G, 1.5, "chispa"])
                continue
            if ro.x < -30 or ro.x > PW + 30 or ro.y > PH + 20:
                continue
            if getattr(ro, "quieta", 0) > 25:                     # se desmorona
                for _ in range(3):
                    self.part[n].append([ro.x, ro.y, self.rnd.uniform(-.6, .6), self.rnd.uniform(-1, 0),
                                         (.35, .28, .28), 14, G * .5, 1.5, "chispa"])
                continue
            vivas.append(ro)
        self.rocas[n] = vivas

    def efecto(self, n, ro, tipo, f, J):
        if tipo == "romper":
            ro.vivo = False
            ro.y = 9999
            self.evento(f, "romper", n)
            for _ in range(7):
                fr = Roca(ro.x, ro.y if ro.y < 900 else J["mano"][1][1], 0, 0, self.rnd.uniform(1.5, 3), self.rnd)
                fr.x = ro.x
                fr.y = J["mano"][1][1]
                ang = self.rnd.uniform(-math.pi, 0)
                vel = self.rnd.uniform(2, 4.5)
                fr.vx, fr.vy = math.cos(ang) * vel + 1, math.sin(ang) * vel
                fr.va = self.rnd.uniform(-.4, .4)
                self.rocas[n].append(fr)
            self.chispas(n, ro.x, J["mano"][1][1], [(1, .8, .3), (1, .4, .1)], 10)
        elif tipo == "desviar":
            ro.vx, ro.vy = 3.8, -2.2
            ro.va = .35
            self.evento(f, "desviar", n)
            self.chispas(n, ro.x, ro.y, [(.6, .85, 1), (1, 1, 1)], 8)
        elif tipo == "corona":
            ro.vx, ro.vy = -2.2, -2.5
            self.corona = [J["cabeza"][0], J["cabeza"][1] - 9 * S, 2.4, -4.2, 0.0, .35]
            self.evento(f, "corona", n)
            self.chispas(n, ro.x, ro.y, [(1, .9, .4)], 8)
        elif tipo == "golpe":
            ro.vx, ro.vy = 2.5, -2.5
            self.evento(f, "golpe_cuerpo", n)
            self.chispas(n, ro.x, ro.y, [(1, 1, 1), (1, .8, .3)], 10)
        elif tipo == "gigante":
            ro.vivo = False
            ro.y = 9999
            self.evento(f, "gigante", n)
            for i in (-1, 1):                               # se parte en dos
                mitad = Roca(J["mano"][1][0] + 8 + i * 6, J["mano"][1][1] - 16, 1.2 * i + 1.2,
                             -3.5, 14, self.rnd)
                mitad.va = .2 * i
                self.rocas[n].append(mitad)
            self.chispas(n, J["mano"][1][0] + 6, J["mano"][1][1] - 16,
                         [(1, .8, .3), (1, .4, .1), (1, 1, 1)], 22)

    def chispas(self, n, x, y, cols, k):
        for _ in range(k):
            a = self.rnd.uniform(0, 6.28)
            v = self.rnd.uniform(1, 3.5)
            self.part[n].append([x, y, math.cos(a) * v, math.sin(a) * v - 1,
                                 self.rnd.choice(cols), self.rnd.randint(8, 16), G * .6,
                                 self.rnd.uniform(1, 2), "chispa"])

    def ambiente(self, f):
        for n in ORDEN:
            if f % 3 == 0:                                   # brasas que suben
                self.part[n].append([self.rnd.uniform(0, PW), lava_y(n, f), self.rnd.uniform(-.3, .3),
                                     self.rnd.uniform(-1.4, -.6), (1, self.rnd.uniform(.4, .8), .15),
                                     self.rnd.randint(40, 80), -.003, 1, "brasa"])
            if f % 11 == 0:                                  # burbujas de lava
                self.part[n].append([self.rnd.uniform(5, PW - 5), lava_y(n, f) + 2, 0, 0,
                                     (1, .75, .2), 14, 0, self.rnd.uniform(2, 4), "burbuja"])
            J = self.J[n]
            if n == "ENOJO" and n not in self.rag and f % 2 == 0:
                cab = J["cabeza"]
                self.part[n].append([cab[0] + self.rnd.uniform(-5, 5), cab[1] - 8,
                                     self.rnd.uniform(-.3, .3), self.rnd.uniform(-1.6, -.8),
                                     self.rnd.choice([(1, .55, .1), (1, .85, .3)]), 8, 0, 2, "fuego"])
                if 364 <= f < 972:
                    for m in J["mano"]:
                        self.part[n].append([m[0], m[1], self.rnd.uniform(-.4, .4),
                                             self.rnd.uniform(-1.2, -.4),
                                             self.rnd.choice([(1, .55, .1), (1, .85, .3)]), 7, 0, 2.2, "fuego"])
            if n == "MOTIVACION" and 150 <= f < 300 and n not in self.rag and f % 2 == 0:
                c = J["P"]
                self.part[n].append([c[0], c[1] - 10, 0, 0, (1, .85, .3), 6, 0, 3, "estela"])
            if n == "DISCIPLINA" and 1330 <= f < 1500:
                for t0 in SALTOS:
                    if f == t0 + 9:
                        self.evento(f, "aterriza", n)
                        for _ in range(8):
                            self.part[n].append([J["pie"][1][0], J["pie"][1][1], self.rnd.uniform(-1.5, 1.5),
                                                 self.rnd.uniform(-1.8, -.4), (1, .6, .2), 14, G * .5, 1.5, "chispa"])
                    if f == t0 - 8:
                        self.evento(f, "salta", n)

    def mover_particulas(self, n, f):
        vivas = []
        for p in self.part[n]:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += p[6]
            p[5] -= 1
            if p[5] > 0:
                vivas.append(p)
        self.part[n] = vivas


# ================================================================= DIBUJO
class Dibujo:
    def __init__(self, mundo):
        self.m = mundo

    # ------------------------------------------------------------- cuerpo
    def miembro(self, ctx, a, b, w0, w1, col, sombra, luz, bulto=None):
        """Segmento con bulto muscular y sombreado (luz arriba-izquierda)."""
        segmento(ctx, a, b, w0, w1)
        ctx.set_source_rgb(*col)
        ctx.fill()
        if bulto:
            circulo(ctx, lerp(a, b, bulto[0]), bulto[1])
            ctx.fill()
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = -dy / n, dx / n
        lado = 1 if nx * LUZ[0] + ny * LUZ[1] < 0 else -1      # lado en sombra
        off0, off1 = w0 * .3 * lado, w1 * .3 * lado
        segmento(ctx, (a[0] + nx * off0, a[1] + ny * off0), (b[0] + nx * off1, b[1] + ny * off1),
                 w0 * .4, w1 * .4)
        ctx.set_source_rgb(*sombra)
        ctx.fill()
        ctx.set_source_rgb(*luz)
        ctx.set_line_width(1)
        ctx.move_to(a[0] - nx * w0 * .3 * lado, a[1] - ny * w0 * .3 * lado)
        ctx.line_to(lerp(a, b, .7)[0] - nx * w1 * .3 * lado, lerp(a, b, .7)[1] - ny * w1 * .3 * lado)
        ctx.stroke()

    def personaje(self, ctx, n, J, f, cara="normal", extra=None, s=S, telas=True):
        extra = extra or {}
        p = PJ[n]
        mu = p.get("musculo", 1.0)
        piel, sombra, luz = rgb(p["piel"]), rgb(p["sombra"]), rgb(p["luz"])
        short = rgb(p["short"])
        pantalon = p.get("pantalon")
        u = norm(vec(J["P"], J["cuello"]))
        r = (-u[1], u[0])
        P = J["P"]

        def T(x, y):
            return (P[0] + (r[0] * x + u[0] * y) * s, P[1] + (r[1] * x + u[1] * y) * s)

        # capa (detras, tela simulada)
        if n == "EGO" and not telas:                         # capa fija
            hl, hr = J["hombro"]
            yb = max(J["pie"][0][1], J["pie"][1][1]) - 6 * s
            poligono(ctx, [hl, hr, (hr[0] + 8 * s, yb), (hl[0] - 8 * s, yb)])
            ctx.set_source_rgb(*CONT)
            ctx.set_line_width(2)
            ctx.stroke_preserve()
            ctx.set_source_rgb(*rgb("#B8242A"))
            ctx.fill()
        if n == "EGO" and telas and "capa0" in self.m.telas and not extra.get("sin_capa"):
            c0, c1 = self.m.telas["capa0"].p, self.m.telas["capa1"].p
            poligono(ctx, [tuple(q) for q in c0] + [tuple(q) for q in reversed(c1)])
            ctx.set_source_rgb(*CONT)
            ctx.set_line_width(2)
            ctx.stroke_preserve()
            ctx.set_source_rgb(*rgb("#B8242A"))
            ctx.fill()
            ctx.set_source_rgb(*rgb("#7E141A"))
            for i in range(2, len(c0), 2):
                ctx.move_to(*lerp(c0[i], c1[i], .35))
                ctx.line_to(*lerp(c0[i - 1], c1[i - 1], .4))
            ctx.set_line_width(1)
            ctx.stroke()
        if n == "DISCIPLINA" and telas and "cinta" in self.m.telas:
            pts = self.m.telas["cinta"].p
            ctx.set_source_rgb(*rgb("#2F6FD6"))
            ctx.set_line_width(2.2)
            ctx.move_to(*pts[0])
            for q in pts[1:]:
                ctx.line_to(*q)
            ctx.stroke()

        torso_pts = [T(-5.5, -1), T(-6, 8), T(-8.6 * mu, 13), T(-10.6 * mu, 18.5),
                     T(-3, 21.5), T(3, 21.5), T(10.6 * mu, 18.5), T(8.6 * mu, 13),
                     T(6, 8), T(5.5, -1)]
        # silueta de contorno (todo engordado 1 px)
        formas = []
        for i in (0, 1):
            formas += [("s", (J["cadera"][i], J["rodilla"][i], 8 * s * mu, 5.6 * s * mu)),
                       ("s", (J["rodilla"][i], J["pie"][i], 5.4 * s * mu, 3.6 * s)),
                       ("c", ((J["pie"][i][0] + 1.5 * s, J["pie"][i][1]), 2.8 * s)),
                       ("s", (J["hombro"][i], J["codo"][i], 6 * s * mu, 4.8 * s * mu)),
                       ("s", (J["codo"][i], J["mano"][i], 4.8 * s * mu, 3.8 * s)),
                       ("c", (J["mano"][i], 2.9 * s)),
                       ("c", (J["hombro"][i], 3.6 * s * mu))]
        formas += [("p", torso_pts), ("s", (J["cuello"], T(0, 19), 4.8 * s, 5.2 * s)),
                   ("c", (J["cabeza"], 6.6 * s))]
        ctx.set_source_rgb(*CONT)
        ctx.set_line_width(2)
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
        for i in (1, 0) if u[0] > 0 else (0, 1):
            c, k, pi = J["cadera"][i], J["rodilla"][i], J["pie"][i]
            colm = short if pantalon else piel
            somb = rgb("#B4BCC6") if pantalon else sombra
            lz = rgb("#FFFFFF") if pantalon else luz
            self.miembro(ctx, c, k, 8 * s * mu, 5.6 * s * mu, colm, somb, lz, (.35, 3.8 * s * mu))
            self.miembro(ctx, k, pi, 5.4 * s * mu, 3.6 * s, colm, somb, lz, (.28, 2.9 * s * mu))
            if not pantalon:
                segmento(ctx, c, lerp(c, k, .55), 8.4 * s * mu, 7 * s * mu)
                ctx.set_source_rgb(*short)
                ctx.fill()
                segmento(ctx, lerp(c, k, .45), lerp(c, k, .55), 8.6 * s * mu, 7.2 * s * mu)
                ctx.set_source_rgb(*[v * .7 for v in short])
                ctx.fill()
            zap = {"MOTIVACION": "#F4F4F4", "DISCIPLINA": None}.get(n, "#2A2633")
            ctx.save()
            ctx.translate(pi[0] + 1.5 * s, pi[1])
            ctx.scale(1, .62)
            circulo(ctx, (0, 0), 3 * s)
            ctx.restore()
            ctx.set_source_rgb(*(rgb(zap) if zap else piel))
            ctx.fill()
            if n == "MOTIVACION":
                ctx.set_source_rgb(*rgb("#E2382D"))
                ctx.rectangle(pi[0] - 1 * s, pi[1] - 1, 4 * s, 1)
                ctx.fill()
        # torso
        camisa = p.get("camisa")
        col_t = {"gi": rgb("#F2F2F2"), "tirantes": rgb("#F5821F")}.get(camisa, piel)
        sombra_t = {"gi": rgb("#B4BCC6"), "tirantes": rgb("#C4501A")}.get(camisa, sombra)
        poligono(ctx, torso_pts)
        ctx.set_source_rgb(*col_t)
        ctx.fill_preserve()
        ctx.save()
        ctx.clip()
        poligono(ctx, [T(3, -2), T(12 * mu, -2), T(12 * mu, 23), T(5, 23)])
        ctx.set_source_rgb(*sombra_t)
        ctx.fill()
        ctx.restore()
        ctx.set_line_width(1)
        if camisa is None:
            ctx.set_source_rgb(*sombra)
            for lado in (-1, 1):                                    # pectorales
                ctx.move_to(*T(lado * 8.5 * mu, 15))
                ctx.curve_to(*T(lado * 5, 12.4), *T(lado * 2, 12.6), *T(0, 13.6))
            ctx.stroke()
            ctx.move_to(*T(0, 13.5))
            ctx.line_to(*T(0, 2))
            ctx.stroke()
            for y in (10.2, 6.8, 3.6):                              # abdominales
                ctx.move_to(*T(-3.2, y))
                ctx.line_to(*T(3.2, y))
            ctx.stroke()
            ctx.set_source_rgb(*luz)
            for lado in (-1, 1):
                for y in (11.4, 8, 4.8):
                    a = T(lado * 1.9 - .5, y)
                    ctx.rectangle(round(a[0]), round(a[1]), 1, 1)
            ctx.fill()
            ctx.set_source_rgb(*sombra)
            for lado in (-1, 1):                                    # oblicuos
                ctx.move_to(*T(lado * 6.5, 11))
                ctx.line_to(*T(lado * 4.6, 1))
            ctx.stroke()
        elif camisa == "gi":
            poligono(ctx, [T(-3.2, 21.5), T(3.2, 21.5), T(0, 10.5)])
            ctx.set_source_rgb(*piel)
            ctx.fill()
            ctx.set_source_rgb(*sombra)
            ctx.move_to(*T(-1.6, 15))
            ctx.line_to(*T(1.6, 15))
            ctx.stroke()
            ctx.set_source_rgb(*rgb("#8E96A3"))
            for lado in (-1, 1):
                ctx.move_to(*T(lado * 3.8, 21.5))
                ctx.line_to(*T(0, 9.5))
                ctx.move_to(*T(lado * 6, 12))
                ctx.line_to(*T(lado * 5, 5))
            ctx.stroke()
        elif camisa == "tirantes":
            poligono(ctx, [T(1.3, 17), T(-2.8, 10), T(.4, 10), T(-1.6, 3.5), T(3.2, 12), T(.2, 12)])
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
            ctx.set_source_rgb(*rgb("#C4501A"))
            ctx.move_to(*T(-5, 6))
            ctx.line_to(*T(-3, 9))
            ctx.stroke()
        cin = {"DISCIPLINA": "#1B1424", "EGO": "#FFD84A", "ENOJO": "#3A3344",
               "MOTIVACION": "#1D3A85"}[n]
        segmento(ctx, T(-5.9, 1.4), T(5.9, 1.4), 2.6 * s, 2.6 * s)
        ctx.set_source_rgb(*rgb(cin))
        ctx.fill()
        if n == "DISCIPLINA":                                         # nudo
            ctx.set_source_rgb(*rgb("#1B1424"))
            segmento(ctx, T(1, 1), T(3, -4), 1.6 * s, 1.2 * s)
            ctx.fill()
        if extra.get("venda_torso"):
            for y in (12, 8):
                segmento(ctx, T(-8, y), T(8, y), 2.4 * s, 2.4 * s)
                ctx.set_source_rgb(*rgb("#F4F4F4"))
                ctx.fill()
        # brazos
        for i in (0, 1):
            h, e, mn = J["hombro"][i], J["codo"][i], J["mano"][i]
            circulo(ctx, h, 3.6 * s * mu)                              # deltoides
            ctx.set_source_rgb(*(col_t if camisa == "gi" else piel))
            ctx.fill()
            self.miembro(ctx, h, e, 6 * s * mu, 4.8 * s * mu, piel, sombra, luz, (.45, 3.3 * s * mu))
            self.miembro(ctx, e, mn, 4.8 * s * mu, 3.8 * s, piel, sombra, luz, (.25, 2.7 * s * mu))
            yeso = (extra.get("cabestrillo") and i == 1)
            circulo(ctx, mn, 2.9 * s)
            ctx.set_source_rgb(*(rgb("#F4F4F4") if yeso else piel))
            ctx.fill()
            ctx.set_source_rgb(*sombra)
            ctx.rectangle(round(mn[0] - 1.5 * s), round(mn[1] + .6 * s), round(3 * s), 1)
            ctx.fill()
            if n == "ENOJO":
                segmento(ctx, lerp(e, mn, .6), lerp(e, mn, .82), 4.6 * s, 4.2 * s)
                ctx.set_source_rgb(*rgb("#26212E"))
                ctx.fill()
            if n == "MOTIVACION":
                segmento(ctx, lerp(e, mn, .66), lerp(e, mn, .82), 4.5 * s, 4.2 * s)
                ctx.set_source_rgb(*rgb("#E2382D"))
                ctx.fill()
        if extra.get("cabestrillo"):
            h = J["hombro"][1]
            ctx.set_source_rgb(*rgb("#E8E8E8"))
            ctx.set_line_width(2)
            ctx.move_to(*J["hombro"][0])
            ctx.line_to(*lerp(J["codo"][1], J["mano"][1], .5))
            ctx.stroke()
        if n == "EGO":                                                # cadena
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.set_line_width(1)
            ctx.move_to(*T(-4.2, 20))
            ctx.curve_to(*T(-3, 14.8), *T(3, 14.8), *T(4.2, 20))
            ctx.stroke()
            poligono(ctx, [T(0, 16.3), T(1.4, 14.6), T(0, 12.9), T(-1.4, 14.6)])
            ctx.fill()
        # cuello + cabeza
        segmento(ctx, J["cuello"], T(0, 19), 4.8 * s, 5.2 * s)
        ctx.set_source_rgb(*piel)
        ctx.fill()
        self.cabeza(ctx, n, J, f, cara, extra, s, u)

    def cabeza(self, ctx, n, J, f, cara, extra, s, u):
        p = PJ[n]
        cx, cy = J["cabeza"]
        ang = math.atan2(u[0], -u[1])
        ctx.save()
        ctx.translate(cx, cy)
        ctx.rotate(ang)
        ctx.scale(s, s)
        piel, sombra, luz = rgb(p["piel"]), rgb(p["sombra"]), rgb(p["luz"])
        # craneo + mandibula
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
        for x in (-6.2, 6.2):                                         # orejas
            circulo(ctx, (x, .6), 1.3)
            ctx.set_source_rgb(*(sombra if x > 0 else piel))
            ctx.fill()
        ctx.set_source_rgb(*luz)
        ctx.rectangle(-4, -3.5, 1, 1)
        ctx.fill()
        # pelo
        if n == "ENOJO":
            alto = [9 + 2 * math.sin(f / 2 + i) for i in range(5)]
            poligono(ctx, [(-6, -1), (-6.4, -5), (-5, -6.2 - alto[0] * .5), (-3.2, -6),
                           (-1.8, -7.5 - alto[1] * .6), (0, -6.4), (1.8, -7.6 - alto[2] * .65),
                           (3.4, -6), (5, -6.4 - alto[3] * .5), (6.4, -5), (6, -1)])
            ctx.set_source_rgb(*rgb("#F5821F"))
            ctx.fill()
            poligono(ctx, [(-3.5, -4.5), (-1.6, -6.6 - alto[1] * .35), (0, -5),
                           (1.8, -6.8 - alto[2] * .4), (3.5, -4.5)])
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
        elif n == "MOTIVACION":
            ctx.new_path()
            ctx.arc(0, -.4, 6.4, math.pi, 2 * math.pi)
            ctx.close_path()
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.fill()
            reb = math.sin(f / 3) * .6
            for pts in ([(-6.2, -2), (-12.5, -6 + reb), (-4, -5.2)],
                        [(-5, -4.5), (-10.5, -11.5 + reb), (-1.4, -6.4)],
                        [(-2, -6.2), (-5.2, -13.5 + reb), (2, -6.4)],
                        [(1, -6.4), (1.6, -12.6 + reb), (5.2, -4.4)],
                        [(4, -5), (7.4, -9 + reb), (6.3, -2)]):
                poligono(ctx, pts)
                ctx.set_source_rgb(*rgb("#FFD84A"))
                ctx.fill()
            ctx.set_source_rgb(*rgb("#C48A12"))
            ctx.set_line_width(.7)
            for a, b in (((-9, -7), (-3, -5.2)), ((-4, -11), (-.6, -6.4)), ((1.5, -10.5), (2.6, -6))):
                ctx.move_to(*a)
                ctx.line_to(*b)
            ctx.stroke()
            ctx.rectangle(-6.4, -3.4, 12.8, 1.6)
            ctx.set_source_rgb(*rgb("#E2382D"))
            ctx.fill()
        else:
            col = {"DISCIPLINA": "#1E1A24", "EGO": "#4F1F7A"}[n]
            ctx.new_path()
            ctx.arc(0, -.6, 6.4, math.pi * 1.02, 2 * math.pi * .99)
            ctx.close_path()
            ctx.set_source_rgb(*rgb(col))
            ctx.fill()
            if n == "EGO":                                        # tupe
                poligono(ctx, [(-5, -4), (-2, -9), (4, -9.5), (6.5, -5), (2, -6.5)])
                ctx.fill()
                ctx.set_source_rgb(*rgb("#7B3FB8"))
                ctx.set_line_width(.7)
                ctx.move_to(-1, -8)
                ctx.line_to(4, -8.4)
                ctx.stroke()
        if n == "DISCIPLINA":
            ctx.rectangle(-6.4, -3, 12.8, 1.9)
            ctx.set_source_rgb(*rgb("#2F6FD6"))
            ctx.fill()
            ctx.set_source_rgb(*rgb("#1D3A85"))
            ctx.rectangle(-6.4, -1.4, 12.8, .5)
            ctx.fill()
        if n == "EGO" and extra.get("corona") and not extra.get("sin_corona"):
            dibujar_corona(ctx, 0, -6.6, 1)
        # cara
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
            ctx.save()
            ctx.translate(0, 3.6)
            ctx.scale(1.2, .8)
            circulo(ctx, (0, 0), 1.4)
            ctx.restore()
            ctx.fill()
        elif cara == "zen":
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(.8)
            for x in (-2.4, 2.4):
                ctx.move_to(x - 1.4, .2)
                ctx.curve_to(x - .5, 1, x + .5, 1, x + 1.4, .2)
            ctx.stroke()
            ctx.move_to(-1.2, 3.6)
            ctx.curve_to(-.4, 4.2, .4, 4.2, 1.2, 3.6)
            ctx.stroke()
        else:
            for x in (-2.4, 2.4):                                  # ojos
                ctx.set_source_rgb(1, 1, 1)
                ctx.rectangle(x - 1.2, -.9, 2.4, 1.8)
                ctx.fill()
                ctx.set_source_rgb(*osc)
                dx = .3 if cara != "admira" else 0
                dy = .5 if cara == "admira" else 0
                ctx.rectangle(x - .3 + dx, -.7 + dy, 1, 1.4)
                ctx.fill()
            ctx.set_source_rgb(*osc)
            ctx.set_line_width(.9)
            if cara in ("enojo", "esfuerzo", "golpe"):
                ctx.move_to(-3.8, -2.6)
                ctx.line_to(-1.1, -1.6)
                ctx.move_to(3.8, -2.6)
                ctx.line_to(1.1, -1.6)
            elif cara in ("sorpresa", "golpe"):
                ctx.move_to(-3.6, -2.8)
                ctx.line_to(-1.2, -3.2)
                ctx.move_to(3.6, -2.8)
                ctx.line_to(1.2, -3.2)
            else:
                ctx.move_to(-3.6, -2.4)
                ctx.line_to(-1.2, -2.4)
                ctx.move_to(3.6, -2.4)
                ctx.line_to(1.2, -2.4)
            ctx.stroke()
            ctx.set_source_rgb(*sombra)                             # nariz
            ctx.rectangle(-.2, .6, 1, 1.3)
            ctx.fill()
            ctx.set_source_rgb(*osc)
            if cara in ("sorpresa", "golpe", "grito"):
                ctx.save()
                ctx.translate(0, 3.9)
                ctx.scale(1, 1.3)
                circulo(ctx, (0, 0), 1.4)
                ctx.restore()
                ctx.fill()
            elif cara in ("enojo", "esfuerzo"):
                ctx.set_source_rgb(1, 1, 1)
                ctx.rectangle(-1.9, 3.2, 3.8, 1.3)
                ctx.fill()
                ctx.set_source_rgb(*osc)
                ctx.set_line_width(.6)
                ctx.rectangle(-1.9, 3.2, 3.8, 1.3)
                ctx.stroke()
            elif cara == "cansado":
                ctx.save()
                ctx.translate(0, 4)
                ctx.scale(1.2, .7)
                circulo(ctx, (0, 0), 1.2)
                ctx.restore()
                ctx.fill()
            else:                                                   # sonrisa
                ctx.set_line_width(.8)
                ctx.move_to(-1.8, 3.4)
                ctx.curve_to(-.6, 4.5, .9, 4.5, 2.2, 3.1)
                ctx.stroke()
        if n == "EGO" and cara not in ("ko", "admira"):              # gafas
            ctx.set_source_rgb(*rgb("#1A1722"))
            ctx.rectangle(-5.2, -1.6, 4.6, 2.6)
            ctx.rectangle(.6, -1.6, 4.6, 2.6)
            ctx.rectangle(-.8, -1.2, 1.6, .8)
            ctx.fill()
            ctx.set_source_rgb(1, 1, 1)
            ctx.rectangle(-4.4, -1.2, 1, .8)
            ctx.rectangle(1.4, -1.2, 1, .8)
            ctx.fill()
        if extra.get("venda_cara"):
            ctx.set_source_rgb(*rgb("#F4F4F4"))
            ctx.rectangle(-5.4, 2.4, 10.8, 2.2)
            ctx.fill()
            ctx.rectangle(-1, -6, 2, 12)
            ctx.fill()
        if n == "ENOJO" and cara in ("enojo", "esfuerzo") and f % 20 < 10:   # vena
            ctx.set_source_rgb(*rgb("#7A1020"))
            ctx.set_line_width(.6)
            ctx.move_to(3, -4.6)
            ctx.line_to(4, -3.6)
            ctx.move_to(4, -4.6)
            ctx.line_to(3, -3.6)
            ctx.stroke()
        ctx.restore()

    # --------------------------------------------------------------- panel
    def fondo(self, ctx, n, f):
        amanece = n == "DISCIPLINA" and f >= 1490
        k = suave((f - 1490) / 40) if amanece else 0
        g = cairo.LinearGradient(0, 0, 0, PH)
        top = (.12 + .5 * k, .03 + .25 * k, .07 + .15 * k)
        mid = (.45 + .45 * k, .1 + .45 * k, .08 + .2 * k)
        g.add_color_stop_rgb(0, *top)
        g.add_color_stop_rgb(.7, *mid)
        g.add_color_stop_rgb(1, .9, .3, .08)
        ctx.set_source(g)
        ctx.rectangle(0, 0, PW, PH)
        ctx.fill()
        # volcan al fondo con humo
        brillo = 1 if f >= F_ERUPCION else .3
        poligono(ctx, [(10, 190), (68, 70), (84, 66), (100, 66), (118, 72), (175, 190)])
        ctx.set_source_rgb(.16, .06, .08)
        ctx.fill()
        ctx.set_source_rgba(1, .45, .1, .9 * brillo)
        ctx.rectangle(72, 66, 40, 4)
        ctx.fill()
        ctx.set_source_rgba(1, .5, .1, .65 * brillo)          # lava por las laderas
        ctx.set_line_width(2)
        for (x0, y0), (x1, y1) in (((76, 70), (40, 160)), ((108, 70), (146, 160)),
                                   ((92, 68), (100, 120))):
            ctx.move_to(x0, y0)
            for k in range(1, 7):
                t = k / 6
                ctx.line_to(x0 + (x1 - x0) * t + math.sin(t * 9 + x0) * 3, y0 + (y1 - y0) * t)
            ctx.stroke()
        if f >= F_ERUPCION and not amanece:
            for i in range(6):
                t = (f * .4 + i * 30) % 180
                ctx.set_source_rgba(.25, .2, .22, .5 * (1 - t / 180))
                circulo(ctx, (92 + math.sin(i + f / 40) * 18 * t / 180, 62 - t * .4), 8 + t * .18)
                ctx.fill()
        if amanece:
            ctx.set_source_rgba(1, .9, .6, k)
            circulo(ctx, (40, 120 - 30 * k), 16)
            ctx.fill()

    def lava(self, ctx, n, f):
        y = lava_y(n, f)
        olas = [(x, y + math.sin(x / 11 + f / 8) * 1.6) for x in range(0, PW + 6, 6)]
        ctx.new_path()
        ctx.move_to(0, PH)
        for p in olas:
            ctx.line_to(*p)
        ctx.line_to(PW, PH)
        ctx.close_path()
        g = cairo.LinearGradient(0, y, 0, PH)
        g.add_color_stop_rgb(0, 1, .85, .3)
        g.add_color_stop_rgb(.25, 1, .45, .08)
        g.add_color_stop_rgb(1, .55, .08, .04)
        ctx.set_source(g)
        ctx.fill()
        ctx.set_source_rgba(.35, .06, .04, .7)                       # costra
        for i in range(7):
            x = (i * 31 + f * .35) % (PW + 30) - 15
            ctx.save()
            ctx.translate(x, y + 9 + (i % 3) * 7)
            ctx.scale(1, .35)
            circulo(ctx, (0, 0), 9 + i % 3 * 3)
            ctx.restore()
            ctx.fill()
        rg = cairo.LinearGradient(0, y - 40, 0, y)                    # resplandor
        rg.add_color_stop_rgba(0, 1, .5, .1, 0)
        rg.add_color_stop_rgba(1, 1, .5, .1, .35)
        ctx.set_source(rg)
        ctx.rectangle(0, y - 40, PW, 40)
        ctx.fill()

    def plataforma(self, ctx, n, f):
        if n == "DISCIPLINA" and f >= 1330:
            self.piedras(ctx, n, f)
            return
        ang = math.radians(inclinacion(f)) if n == "DISCIPLINA" else 0
        ctx.save()
        ctx.translate(90, PLAT_Y)
        ctx.rotate(ang)
        poligono(ctx, [(PLAT_X0 - 90, 0), (PLAT_X1 - 90, 0), (PLAT_X1 - 96, 14), (60, 30),
                       (20, 40), (-30, 36), (-58, 22), (PLAT_X0 - 86, 12)])
        ctx.set_source_rgb(*CONT)
        ctx.set_line_width(2)
        ctx.stroke_preserve()
        g = cairo.LinearGradient(0, 0, 0, 40)
        g.add_color_stop_rgb(0, .32, .27, .3)
        g.add_color_stop_rgb(1, .12, .08, .1)
        ctx.set_source(g)
        ctx.fill()
        ctx.set_source_rgb(.45, .4, .42)
        ctx.rectangle(PLAT_X0 - 90, 0, PLAT_X1 - PLAT_X0, 2)
        ctx.fill()
        ctx.set_source_rgba(1, .5, .15, .8)                          # grietas brillantes
        ctx.set_line_width(1)
        grietas = [((-40, 3), (-30, 14), (-34, 24)), ((10, 4), (18, 16), (12, 30)),
                   ((44, 6), (36, 18))]
        if n == "DISCIPLINA" and f >= 1290:
            grietas += [((0, 0), (-6, 12), (4, 22), (0, 38))]
        for g_ in grietas:
            ctx.move_to(*g_[0])
            for q in g_[1:]:
                ctx.line_to(*q)
        ctx.stroke()
        ctx.restore()

    def piedras(self, ctx, n, f):
        for px, dy, fase in PIEDRAS:
            y = lava_y(n, f) - 4 + dy + math.sin(f / 9 + fase) * 1.5
            poligono(ctx, [(px - 11, y), (px + 11, y), (px + 8, y + 8), (px - 9, y + 9)])
            ctx.set_source_rgb(.3, .25, .27)
            ctx.fill_preserve()
            ctx.set_source_rgb(*CONT)
            ctx.set_line_width(1)
            ctx.stroke()
        # acantilado seguro
        poligono(ctx, [(ACANTILADO_X - 6, 168), (PW, 168), (PW, PH), (ACANTILADO_X + 4, PH)])
        ctx.set_source_rgb(.26, .2, .22)
        ctx.fill()
        ctx.set_source_rgb(.45, .38, .4)
        ctx.rectangle(ACANTILADO_X - 6, 168, PW, 2)
        ctx.fill()

    def rocas(self, ctx, n):
        for ro in self.m.rocas[n]:
            ctx.save()
            ctx.translate(ro.x, ro.y)
            ctx.rotate(ro.ang)
            poligono(ctx, ro.forma)
            ctx.set_source_rgb(*CONT)
            ctx.set_line_width(1.6)
            ctx.stroke_preserve()
            ctx.set_source_rgb(.3, .22, .22)
            ctx.fill()
            if ro.caliente and ro.r > 2.5:
                poligono(ctx, [(x * .5, y * .5) for x, y in ro.forma])
                ctx.set_source_rgba(1, .45 + .3 * ro.calor, .1, .55 * ro.calor + .2)
                ctx.fill()
            ctx.restore()
            if ro.r > 3 and ro.vy > 2:                                # estela de fuego
                ctx.set_source_rgba(1, .5, .1, .35)
                segmento(ctx, (ro.x, ro.y), (ro.x - ro.vx * 3, ro.y - ro.vy * 3), ro.r * 1.4, 1)
                ctx.fill()

    def particulas(self, ctx, n):
        for x, y, vx, vy, col, vida, g, tam, tipo in self.m.part[n]:
            if tipo == "brasa":
                ctx.set_source_rgba(*col, min(1, vida / 20))
                ctx.rectangle(round(x), round(y), 1, 1)
                ctx.fill()
            elif tipo == "burbuja":
                k = 1 - vida / 14
                ctx.set_source_rgba(*col, .9)
                ctx.set_line_width(1)
                ctx.new_path()
                ctx.arc(x, y - 1, tam * k + .5, math.pi, 2 * math.pi)
                ctx.stroke()
            elif tipo == "fuego":
                ctx.set_source_rgba(*col, min(1, vida / 6))
                circulo(ctx, (x, y), tam * vida / 8)
                ctx.fill()
            elif tipo == "estela":
                ctx.set_source_rgba(*col, vida / 12)
                circulo(ctx, (x, y), tam)
                ctx.fill()
            else:
                ctx.set_source_rgba(*col, min(1, vida / 8))
                ctx.rectangle(round(x), round(y), max(1, round(tam)), max(1, round(tam)))
                ctx.fill()

    def estado(self, n, f):
        """Cara y extras segun el momento."""
        extra = {"corona": n == "EGO" and f < 85}
        cara = "normal"
        if n == "ENOJO":
            cara = "enojo"
            if 940 <= f < 972:
                cara = "esfuerzo"
        if n == "MOTIVACION":
            cara = "normal" if f < 600 else "cansado"
            if any(abs(f - t) < 4 for t in ESQUIVAS):
                cara = "esfuerzo"
        if n == "DISCIPLINA":
            cara = "zen" if 60 <= f < 1255 else "normal"
            if any(abs(f - t) < 5 for t in DESVIOS) or 1330 <= f < 1490:
                cara = "esfuerzo"
        if n == "EGO":
            if 80 <= f < 100:
                cara = "sorpresa"
            if 1090 <= f < 1130:
                cara = "admira"
            if 1130 <= f < 1172:
                cara = "sorpresa"
        if n in T_KO and f >= T_KO[n]:
            cara = "ko"
        for t0, quien, _ in RX:
            if quien == n and t0 <= f < t0 + DRX + 4:
                cara = "golpe"
        return cara, extra

    def panel(self, ctx, n, f):
        self.fondo(ctx, n, f)
        self.lava(ctx, n, f)
        self.plataforma(ctx, n, f)
        J = self.m.J[n]
        cara, extra = self.estado(n, f)
        if n == "EGO" and ESCUDO[0] <= f < ESCUDO[1] and n not in self.m.rag:
            parpadea = f >= 1100 and (f // 3) % 2
            if not parpadea:
                c = (J["cabeza"][0], J["cabeza"][1] + 6)
                rg = cairo.RadialGradient(*c, 10, *c, 30)
                rg.add_color_stop_rgba(0, 1, .85, .3, 0)
                rg.add_color_stop_rgba(.85, 1, .85, .3, .18)
                rg.add_color_stop_rgba(1, 1, .9, .4, .65)
                ctx.set_source(rg)
                ctx.new_path()
                ctx.arc(*c, 30, math.pi, 2 * math.pi)
                ctx.close_path()
                ctx.fill()
        if n == "DISCIPLINA" and 560 <= f < 1255:                    # aura zen
            rg = cairo.RadialGradient(*J["P"], 4, *J["P"], 50)
            rg.add_color_stop_rgba(0, .4, .7, 1, .22)
            rg.add_color_stop_rgba(1, .4, .7, 1, 0)
            ctx.set_source(rg)
            circulo(ctx, J["P"], 50)
            ctx.fill()
        self.personaje(ctx, n, J, f, cara, extra)
        if n == "EGO" and self.m.corona:
            c = self.m.corona
            ctx.save()
            ctx.translate(c[0], c[1])
            ctx.rotate(c[4])
            ctx.scale(S, S)
            dibujar_corona(ctx, 0, 0, 1)
            ctx.restore()
        self.rocas(ctx, n)
        self.particulas(ctx, n)
        rx = next(((t0, h) for t0, p, h in RX if p == n and t0 <= f < t0 + DRX), None)
        if rx:
            self.rayos_x(ctx, J, f - rx[0], rx[1])

    # ------------------------------------------------------------ rayos X
    def rayos_x(self, ctx, J, k, hueso):
        ctx.set_source_rgba(.02, .06, .18, .88)
        ctx.rectangle(0, 0, PW, PH)
        ctx.fill()
        bl = (.86, .97, 1)
        ctx.set_line_width(2.4)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(.4, .8, 1, .35)                           # silueta
        for i in (0, 1):
            segmento(ctx, J["hombro"][i], J["codo"][i], 7, 6)
            ctx.fill()
            segmento(ctx, J["codo"][i], J["mano"][i], 6, 5)
            ctx.fill()
            segmento(ctx, J["cadera"][i], J["rodilla"][i], 9, 7)
            ctx.fill()
            segmento(ctx, J["rodilla"][i], J["pie"][i], 7, 5)
            ctx.fill()
        u = norm(vec(J["P"], J["cuello"]))
        r = (-u[1], u[0])
        punto = None

        def linea(a, b, roto=False):
            nonlocal punto
            ctx.set_source_rgb(*bl)
            if roto and k >= 5:
                sep = min(1, (k - 5) / 4) * 3
                m = lerp(a, b, .5)
                d_ = norm(vec(a, b))
                ctx.move_to(*a)
                ctx.line_to(m[0] - d_[0] * sep, m[1] - d_[1] * sep)
                ctx.move_to(m[0] + d_[0] * sep, m[1] + d_[1] * sep + sep * .4)
                ctx.line_to(*b)
                punto = m
            else:
                ctx.move_to(*a)
                ctx.line_to(*b)
            ctx.stroke()
        for i in (0, 1):
            linea(J["hombro"][i], J["codo"][i])
            linea(J["codo"][i], J["mano"][i], hueso == "brazo" and i == 1)
            linea(J["cadera"][i], J["rodilla"][i])
            linea(J["rodilla"][i], J["pie"][i])
        linea(J["P"], J["cuello"])
        linea(J["hombro"][0], J["hombro"][1])
        for kk, yy in enumerate((15, 12, 9, 6)):                       # costillas
            c = (J["P"][0] + u[0] * yy * S, J["P"][1] + u[1] * yy * S)
            a = (c[0] - r[0] * 8 * S, c[1] - r[1] * 8 * S)
            b = (c[0] + r[0] * 8 * S, c[1] + r[1] * 8 * S)
            linea(a, b, hueso == "costillas" and kk == 1)
        ctx.set_source_rgb(*bl)
        circulo(ctx, J["cabeza"], 6 * S)
        ctx.fill()
        ctx.set_source_rgb(.02, .06, .18)
        for x in (-2.4, 2.4):
            circulo(ctx, (J["cabeza"][0] + x * S, J["cabeza"][1]), 1.5 * S)
            ctx.fill()
        if hueso == "mandibula":
            cx, cy = J["cabeza"]
            sep = min(1, max(0, k - 5) / 4) * 2.5
            ctx.set_source_rgb(*bl)
            ctx.set_line_width(2)
            ctx.move_to(cx - 5 * S, cy + 4 * S)
            ctx.line_to(cx - 1 * S - sep, cy + 8 * S + sep)
            ctx.move_to(cx + 1 * S + sep, cy + 8 * S + sep * 1.5)
            ctx.line_to(cx + 5 * S, cy + 4 * S)
            ctx.stroke()
            if k >= 5:
                punto = (cx, cy + 8 * S)
        if punto and k < 11:
            rg = cairo.RadialGradient(*punto, 0, *punto, 14)
            rg.add_color_stop_rgba(0, 1, .3, .2, .9)
            rg.add_color_stop_rgba(1, 1, .3, .2, 0)
            ctx.set_source(rg)
            circulo(ctx, punto, 14)
            ctx.fill()
        if k >= 5:
            tam = 20 + 6 * suave((k - 5) / 3)
            texto(ctx, "¡CRACK!", PW / 2, 78, tam, "#FFE14A", borde="#8E1B1F")

    # ---------------------------------------------------------- interfaz
    def interfaz(self, ctx, n, f):
        acento = PJ[n]["acento"]
        e = max(0, kf(ENERGIA[n], f))
        ctx.set_source_rgba(.05, .03, .06, .78)
        ctx.rectangle(3, 3, 112, 30)
        ctx.fill()
        texto(ctx, n, 7, 15, 10, acento, centro=False)
        ctx.set_source_rgb(.08, .06, .1)
        ctx.rectangle(7, 20, 74, 8)
        ctx.fill()
        col = (.35, .95, .5) if e > 50 else ((1, .8, .25) if e > 20 else (1, .3, .3))
        if e > 0:
            ctx.set_source_rgb(*col)
            ctx.rectangle(8, 21, 72 * e / 100, 6)
            ctx.fill()
        texto(ctx, f"{e:.0f}%", 99, 28, 9, col if e > 0 else "#FF4D4D")
        if n == "MOTIVACION" and 160 <= f < 760:
            cuenta = sum(1 for t in ESQUIVAS if f >= t)
            if cuenta:
                texto(ctx, f"ESQUIVAS x{cuenta}", PW - 46, 50, 9, "#FFD84A")
        for t0, quien, txt in PODER:
            if quien == n and t0 <= f < t0 + 34:
                pop = max(0, 3 - (f - t0)) * 2
                ctx.set_source_rgba(.05, .03, .08, .85)
                ctx.rectangle(4, 92 - pop, PW - 8, 24 + pop * 2)
                ctx.fill()
                texto(ctx, txt, PW / 2, 109, (15 if len(txt) < 15 else 12) + pop, acento)
        ko = T_KO.get(n)
        if ko is not None and f >= ko + 8:
            ctx.set_source_rgba(.02, .01, .03, min(.4, (f - ko - 8) / 40))
            ctx.rectangle(0, 0, PW, PH)
            ctx.fill()
            crece = max(0, 6 - (f - ko - 8))
            ctx.set_source_rgb(*rgb("#B3121F"))
            ctx.rectangle(44 - crece * 2, 120 - crece, 92 + crece * 4, 30 + crece * 2)
            ctx.fill()
            texto(ctx, "K.O.", PW / 2, 143, 24 + crece, "#FFFFFF", borde="#5A0A10")
        if n == "DISCIPLINA" and T_KO["EGO"] <= f < F_FINAL and (f // 5) % 2:
            ctx.set_source_rgb(*rgb("#FFD84A"))
            ctx.set_line_width(2)
            ctx.rectangle(1, 1, PW - 2, PH - 2)
            ctx.stroke()

    def cabecera(self, ctx, f):
        ctx.set_source_rgb(*rgb("#140A14"))
        ctx.rectangle(0, 0, LW, HEAD)
        ctx.fill()
        texto(ctx, "¿QUIÉN AGUANTA MÁS?", LW / 2, 23, 19, "#FFD84A", borde="#5A2A10")
        en_pie = 4 - sum(1 for t in T_KO.values() if f >= t)
        txt = "EP.3: EL VOLCÁN" if f < 90 else (
            f"EN PIE: {en_pie}/4" if en_pie > 1 else "SOLO QUEDA UNO")
        reciente = any(0 <= f - t < 24 for t in T_KO.values())
        col = "#FF5A5A" if reciente and (f // 4) % 2 else "#FFC9A8"
        texto(ctx, txt, LW / 2, 45, 13, col)

    def subtitulo(self, ctx, f):
        ctx.set_source_rgb(*rgb("#140A14"))
        ctx.rectangle(0, LH - PIE, LW, PIE)
        ctx.fill()
        d_ = None
        for t, n, txt in DIALOGOS:
            if t <= f < t + 44:
                d_ = (t, n, txt)
        if not d_:
            return
        t0, quien, txt = d_
        vis = txt[:max(1, int((f - t0 + 1) * 1.5))]
        texto(ctx, quien, LW / 2, LH - PIE + 15, 9, PJ[quien]["acento"], borde=None)
        tam = 16 if len(txt) <= 24 else 13
        ctx.select_font_face("DejaVu Sans", 0, 1)
        ctx.set_font_size(tam)
        ancho = ctx.text_extents(txt).x_advance
        texto(ctx, vis, LW / 2 - ancho / 2, LH - 16, tam, "#FFFFFF", centro=False)

    # ------------------------------------------------------- grupo / CTA
    def grupo(self, ctx, f):
        t = f - F_GRUPO
        g = cairo.LinearGradient(0, 0, 0, LH)
        g.add_color_stop_rgb(0, .55, .35, .45)
        g.add_color_stop_rgb(.6, .98, .62, .38)
        g.add_color_stop_rgb(1, .4, .2, .15)
        ctx.set_source(g)
        ctx.paint()
        ctx.set_source_rgba(1, .92, .65, .9)
        circulo(ctx, (290, 200), 34)
        ctx.fill()
        poligono(ctx, [(0, 380), (80, 250), (110, 245), (140, 252), (230, 380)])
        ctx.set_source_rgb(.3, .18, .2)
        ctx.fill()
        ctx.set_source_rgb(.22, .16, .18)
        ctx.rectangle(0, 470, LW, LH - 470)
        ctx.fill()
        ctx.set_source_rgb(.38, .3, .32)
        ctx.rectangle(0, 470, LW, 3)
        ctx.fill()
        orden = [("MOTIVACION", 52), ("ENOJO", 128), ("DISCIPLINA", 206), ("EGO", 290)]
        for i, (n, x) in enumerate(orden):
            entra = suave((t - i * 5) / 12)
            if entra <= 0:
                continue
            extra = {}
            pose = "pie"
            cara = "normal"
            if n == "MOTIVACION":
                extra["venda_torso"] = True
                cara = "cansado"
            if n == "ENOJO":
                extra["cabestrillo"] = True
                cara = "enojo"
                pose = "guardia"
            if n == "EGO":
                extra["venda_cara"] = True
                pose = "flex"
            if n == "DISCIPLINA":
                pose = "victoria" if t > 25 else "pie"
            sc = 2.0
            J = esqueleto(x, 400, POSES[pose], s=sc, suelo=470)
            J = mover(J, 0, -(1 - entra) * 30)
            if n == "DISCIPLINA" and t > 25:
                J = mover(J, 0, -abs(math.sin(t / 7)) * 5)
            self.personaje(ctx, n, J, f, cara, extra, s=sc, telas=False)
            if n == "EGO":                                         # corona abollada
                ctx.save()
                ctx.translate(J["cabeza"][0] + 2, J["cabeza"][1] - 15 * sc)
                ctx.rotate(.4)
                ctx.scale(sc, sc)
                dibujar_corona(ctx, 0, 0, 1, abollada=True)
                ctx.restore()
        if t > 30:
            a = suave((t - 30) / 12)
            texto(ctx, "EL TALENTO TE DA", LW / 2, 96, 17, "#FFFFFF", alfa=a)
            texto(ctx, "VENTAJA.", LW / 2, 120, 17, "#FFD84A", alfa=a)
        if t > 62:
            a = suave((t - 62) / 12)
            texto(ctx, "LA CONSTANCIA", LW / 2, 160, 22, "#FFFFFF", alfa=a)
            texto(ctx, "TE DA LA VICTORIA.", LW / 2, 188, 22, "#4C8DFF", alfa=a)
        texto(ctx, "DISCIPLINA GANA", LW / 2, 520, 20, "#4C8DFF")
        if t < 3:
            ctx.set_source_rgba(1, 1, 1, (3 - t) / 3)
            ctx.paint()

    def cta(self, ctx, f):
        t = f - F_CTA
        ctx.set_source_rgb(*rgb("#140A14"))
        ctx.paint()
        texto(ctx, "¿QUÉ ESCENARIO QUIERES", LW / 2, 90, 18, "#FFFFFF")
        texto(ctx, "PARA EL EP.4?", LW / 2, 116, 22, "#FFD84A")
        ideas = [("TORNADO", "#9BE7FF"), ("ESPACIO", "#C77DFF"), ("HIELO", "#E8F4FF"),
                 ("SELVA", "#7ED957")]
        for i, (txt, col) in enumerate(ideas):
            a = suave((t - 8 - i * 6) / 8)
            if a <= 0:
                continue
            y = 180 + i * 46
            ctx.set_source_rgba(1, 1, 1, .08 * a)
            ctx.rectangle(70, y - 26, 220, 36)
            ctx.fill()
            texto(ctx, f"{i + 1}. {txt}", LW / 2, y, 18, col, alfa=a)
        if (t // 8) % 2 == 0:
            texto(ctx, "¡COMENTA ABAJO!", LW / 2, 420, 22, "#FFFFFF")
        texto(ctx, "Sígueme para el EP.4", LW / 2, 470, 13, "#A79AB8", borde=None)
        for i, n in enumerate(ORDEN):
            J = esqueleto(55 + i * 83, 540, POSES["pie" if n != "EGO" else "flex"], s=1.5, suelo=610)
            self.personaje(ctx, n, J, f, "normal" if n != "ENOJO" else "enojo", {"corona": n == "EGO"},
                           s=1.5, telas=False)

    # ------------------------------------------------------------ fotograma
    def fotograma(self, ctx, f):
        pixel(ctx)
        if f >= F_CTA:
            self.cta(ctx, f)
            return
        if f >= F_GRUPO:
            self.grupo(ctx, f)
            return
        ctx.set_source_rgb(*rgb("#0B060B"))
        ctx.paint()
        n = None
        for a, b, q in PLANOS:
            if a <= f < b:
                n = q
        if n:
            ctx.save()
            ctx.translate(0, HEAD)
            ctx.rectangle(0, 0, LW, LH - HEAD - PIE)
            ctx.clip()
            ctx.scale(2, 2)
            self.panel(ctx, n, f)
            self.interfaz(ctx, n, f)
            ctx.restore()
        else:
            for q in ORDEN:
                x, y = PANEL[q]
                ctx.save()
                ctx.translate(x, y)
                ctx.rectangle(0, 0, PW, PH)
                ctx.clip()
                self.panel(ctx, q, f)
                self.interfaz(ctx, q, f)
                ctx.restore()
            ctx.set_source_rgb(*rgb("#0B060B"))
            ctx.rectangle(LW / 2 - 1, HEAD, 2, 2 * PH)
            ctx.rectangle(0, HEAD + PH - 1, LW, 2)
            ctx.fill()
        self.cabecera(ctx, f)
        self.subtitulo(ctx, f)
        if F_ERUPCION <= f < F_ERUPCION + 3 or F_FINAL <= f < F_FINAL + 2:
            ctx.set_source_rgba(1, .8, .5, .7)
            ctx.paint()


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def dibujar_corona(ctx, x, y, s, abollada=False):
    pts = [(-4.6, 0), (-4.6, -5), (-2.3, -2.4), (0, -6), (2.3, -2.4), (4.6, -5), (4.6, 0)]
    if abollada:
        pts[3] = (0.8, -3.6)
        pts[5] = (4.2, -3.2)
    poligono(ctx, [(x + a * s, y + b * s) for a, b in pts])
    ctx.set_source_rgb(*CONT)
    ctx.set_line_width(1)
    ctx.stroke_preserve()
    ctx.set_source_rgb(*rgb("#FFD84A"))
    ctx.fill()
    ctx.set_source_rgb(*rgb("#E2382D"))
    ctx.rectangle(x - .6 * s, y - 2 * s, 1.2 * s, 1.2 * s)
    ctx.fill()


# ================================================================= AUDIO
def lp(x, k):
    return np.convolve(x, np.ones(k) / k, mode="same")


def generar_audio(ruta, eventos):
    n = int(F_FIN / FPS * SR) + SR
    L, R = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(12)
    PAN = {"ENOJO": -.6, "MOTIVACION": -.6, "DISCIPLINA": .6, "EGO": .6}

    def poner(f, sig, p=0.0, vol=1.0):
        i = int(f / FPS * SR)
        if i >= n or i < 0:
            return
        s = sig[:n - i] * vol
        L[i:i + len(s)] += s * (1 - p) * .7
        R[i:i + len(s)] += s * (1 + p) * .7

    def crack():
        s = ruido(.12, .9, .015, agudo=True, rnd=rng)
        for k in range(5):
            c = ruido(.03, .5, .006, agudo=True, rnd=rng)
            i = int((.02 + k * .018) * SR)
            s[i:i + len(c)] += c[:len(s) - i]
        return s

    def campana(v=.12):
        return (onda(1250, .9, "sin", v, decay=.35) + onda(2510, .9, "sin", v * .5, decay=.2)
                + onda(3780, .9, "sin", v * .25, decay=.1))

    # --- musica (La menor, epica) en secciones
    acordes = [57, 53, 60, 55]
    mel = [[69, None, 72, None, 76, None, 74, 72], [69, None, 72, None, 77, None, 76, 74],
           [72, None, 76, None, 79, None, 77, 76], [74, None, 71, None, 67, None, 71, 74]]
    paso = 7
    for f in range(F_ERUPCION, F_GRUPO, paso):
        k = (f - F_ERUPCION) // paso
        comp, tiempo = (k // 8) % 4, k % 8
        raiz = acordes[comp] - 24
        poner(f, onda(hz(raiz + (12 if tiempo % 2 else 0)), .2, "tri", .2))
        if tiempo in (0, 4):
            poner(f, bombo(.42))
        if tiempo in (2, 6):
            poner(f, caja(.17))
        poner(f, hihat(.045))
        if f > T_KO["ENOJO"]:
            poner(f + 3, hihat(.035))
        nota = mel[comp][tiempo]
        if nota and f > 60:
            sube = 12 if f >= T_KO["EGO"] else 0
            poner(f, onda(hz(nota + sube), .18, "sq", .065, .25))
    # rumor de lava
    m = int(F_GRUPO / FPS * SR)
    rum = lp(rng.uniform(-1, 1, m), 150) * 3
    rum *= 1 + .4 * np.sin(np.arange(m) / SR * 2 * np.pi * .7)
    L[:m] += rum * .35
    R[:m] += rum * .35

    # --- eventos de la fisica
    for f, tipo, quien, fu in eventos:
        p = PAN.get(quien, 0)
        if tipo == "erupcion":
            if quien == "ENOJO":
                poner(f, bombo(1.0))
                poner(f, onda(38, 2.5, "sin", .9, decay=1.0))
                poner(f, ruido(2.0, .5, .8, rnd=rng))
        elif tipo == "roca_suelo":
            poner(f, onda(110 + 60 * (1 - fu), .12, "sin", .25 * fu + .05, hasta=50, decay=.05), p)
            poner(f, ruido(.08, .1 * fu + .03, .03, rnd=rng), p)
        elif tipo == "lava":
            poner(f, ruido(.35, .06 * fu + .02, .15, agudo=True, rnd=rng), p)
        elif tipo == "romper":
            poner(f, bombo(.8), p)
            poner(f, ruido(.35, .4, .1, rnd=rng), p)
            for k in range(4):
                poner(f + k, onda(rng.uniform(300, 800), .08, "sq", .05, decay=.04), p)
        elif tipo == "escudo":
            poner(f, onda(1600, .5, "sin", .08 + .06 * fu, decay=.25) +
                  onda(2400, .5, "sin", .04, decay=.15), p)
        elif tipo == "desviar":
            poner(f, bombo(.5), p)
            poner(f, onda(800, .15, "sq", .06, .5, hasta=1600), p)
        elif tipo == "corona":
            poner(f, bombo(.6), p)
            poner(f, onda(2000, .4, "sin", .1, decay=.2), p)
        elif tipo == "tink":
            poner(f, onda(2600, .3, "sin", .07 * fu + .02, decay=.12), p)
        elif tipo == "golpe_cuerpo":
            poner(f, bombo(.9), p)
            poner(f, ruido(.2, .3, .06, rnd=rng), p)
        elif tipo == "gigante":
            poner(f, bombo(1.0), p)
            poner(f, onda(50, 1.4, "sin", .8, decay=.6), p)
            poner(f, ruido(1.0, .5, .3, rnd=rng), p)
        elif tipo == "ko":
            for k in range(3):
                poner(f + 8 + k * 6, campana(), p)
        elif tipo == "golpe_suelo":
            poner(f, onda(90, .2, "sin", .5 * fu + .1, hasta=45, decay=.08), p)
            poner(f, ruido(.1, .12 * fu, .04, rnd=rng), p)
        elif tipo == "salta":
            poner(f, onda(300, .2, "sq", .06, .5, hasta=900), p)
        elif tipo == "aterriza":
            poner(f, bombo(.6), p)
    # esquivas (zumbido)
    for t in ESQUIVAS:
        poner(t - 3, onda(600, .14, "sq", .045, .5, hasta=1500), PAN["MOTIVACION"])
    # rayos X + crujido
    for t0, quien, _ in RX:
        poner(t0, onda(2200, .5, "sq", .03, .5), PAN[quien])
        poner(t0 + 5, crack() * .85, PAN[quien])
        poner(t0 + 5, onda(90, .3, "sin", .5, hasta=45, decay=.1), PAN[quien])
        poner(t0 + 11, lp(onda(700, .35, "sq", .07, .5, hasta=300), 4), PAN[quien])
    # poderes
    for t0, quien, _ in PODER:
        for i, nota in enumerate((72, 76, 79, 84)):
            poner(t0 + i * 2, onda(hz(nota), .2, "sq", .06, .25), PAN[quien])
    # voces 8 bits
    base = {"ENOJO": 130, "DISCIPLINA": 260, "MOTIVACION": 480, "EGO": 190}
    for t0, quien, txt in DIALOGOS:
        forma = "tri" if quien == "DISCIPLINA" else "sq"
        for i, ch in enumerate(txt):
            if ch.isalpha() and i % 2 == 0:
                fr = base[quien] * (1 + .12 * math.sin(i * 1.9))
                poner(t0 + i / 1.5, onda(fr, .045, forma, .06, .5, decay=.03), PAN[quien])
    # Disciplina: corazon calmado
    for f in range(560, 1250, 45):
        poner(f, onda(55, .12, "sin", .28, hasta=40, decay=.06), PAN["DISCIPLINA"])
    # final: subida, plataforma que cruje, fanfarria
    poner(1290, crack() * .5)
    poner(1290, onda(70, .8, "sin", .4, decay=.4))
    m = int((1478 - 1330) / FPS * SR)
    sub = ruido(m / SR, .2, 99, agudo=True, rnd=rng) * np.linspace(0, 1, m) ** 2
    poner(1330, sub)
    t0 = 1495
    for nota, du in ((69, .12), (73, .12), (76, .12), (81, .5), (78, .15), (81, .15), (85, 1.3)):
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
    est = np.tanh(est * 1.05)
    est = est / np.max(np.abs(est)) * .8
    est = est[:int(F_FIN / FPS * SR)]
    with wave.open(ruta, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((est * 32767).astype(np.int16).tobytes())


# ================================================================== main
def main():
    a = argparse.ArgumentParser(description="Quien aguanta mas? Ep.3 El volcan")
    a.add_argument("--salida", default="quien_aguanta_mas_ep3")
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

    # pasada 1: simular todo para obtener los eventos de sonido
    m = Mundo()
    for f in range(F_FIN):
        m.paso(f)
    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    generar_audio(audio, m.eventos)
    # pasada 2: simular de nuevo (determinista) y dibujar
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
    print(f"Video guardado: {salida}.mp4")


if __name__ == "__main__":
    main()
