"""
"AGUA vs FUEGO 2: LA REVANCHA" - pelea de stickman muy fluida (estilo liso).

Tecnicas de animacion (tomadas de las peleas de stickman tipo "frame a frame"):
  * Golpes de 2-4 fotogramas: anticipacion -> impacto (easing de salida) ->
    recuperacion. Poses extremas.
  * Estelas curvas (smears) en manos y pies cuando se mueven rapido, e
    imagenes fantasma en los desplazamientos.
  * Rotacion de todo el cuerpo (volteretas, patadas giratorias).
  * Retroceso fisico: el golpeado sale en parabola girando, rebota, rueda y
    se levanta (trayectoria simulada con gravedad).
  * Impactos: micro-congelado (hit-stop), destello, onda de choque, lineas de
    velocidad, polvo y temblor de camara. Camara que sigue con inercia.
  * Huesos rotos: flash de rayos X de pocos fotogramas (dibujos animados).

Uso:
    python revancha.py
    python revancha.py --fotograma 120
    python revancha.py --tira 100 140     # tira de fotogramas seguidos (PNG)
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
SUELO = 1280
G = 1.25                                    # gravedad (px/fotograma^2)
LARGO = dict(cabeza=17, cuello=10, torso=62, brazo=36, antebrazo=34, muslo=46, pierna=44)
GROSOR = 15
COLOR = {"AGUA": ((.36, .8, 1), (.18, .55, .85), (.75, .95, 1)),
         "FUEGO": ((1, .48, .24), (.78, .29, .12), (1, .85, .4))}


def ease(t, tipo):
    t = max(0.0, min(1.0, t))
    if tipo == "out":
        return 1 - (1 - t) ** 3
    if tipo == "in":
        return t ** 3
    if tipo == "lin":
        return t
    if tipo == "snap":
        return 1.0 if t > 0 else 0.0
    return t * t * (3 - 2 * t)


def d(a):
    r = math.radians(a)
    return math.sin(r), math.cos(r)


# ----------------------------------------------------------------- poses
# Mirando a la derecha. brazos/piernas: ((arriba, abajo) trasero, (..) delantero)
# angulos absolutos: 0 abajo, 90 derecha, 180 arriba, -90 izquierda
POSES = {
    "guardia": dict(torso=6, brazos=((-15, 155), (35, 165)), piernas=((-25, -8), (25, 10))),
    "guardia2": dict(torso=10, brazos=((-5, 150), (45, 160)), piernas=((-30, -12), (28, 12))),
    "correr1": dict(torso=24, brazos=((-60, -10), (70, 160)), piernas=((-50, -105), (60, 10))),
    "correr2": dict(torso=24, brazos=((60, 150), (-60, -20)), piernas=((45, -30), (-45, -90))),
    "puno_ant": dict(torso=-8, brazos=((-10, 150), (-35, 110)), piernas=((-28, -8), (28, 8))),
    "puno": dict(torso=18, brazos=((-35, 160), (90, 90)), piernas=((-40, -15), (34, 10))),
    "patada_ant": dict(torso=10, brazos=((-60, -110), (40, 150)), piernas=((-10, -2), (60, -40))),
    "patada": dict(torso=-25, brazos=((-120, -150), (30, 150)), piernas=((-8, -2), (95, 92))),
    "patada_alta": dict(torso=-40, brazos=((-130, -160), (20, 160)), piernas=((-5, 0), (130, 125))),
    "rodilla": dict(torso=10, brazos=((-60, -120), (50, 150)), piernas=((-10, -5), (120, 10))),
    "uppercut_ant": dict(torso=30, brazos=((-30, 40), (20, 60)), piernas=((-50, 10), (50, -10))),
    "uppercut": dict(torso=-12, brazos=((-40, -80), (155, 180)), piernas=((-30, -10), (15, 5))),
    "agacha": dict(torso=32, brazos=((-30, 40), (45, 120)), piernas=((-65, 15), (65, -15))),
    "barrida": dict(torso=55, brazos=((-100, -60), (60, 20)), piernas=((-70, -10), (90, 92))),
    "tuck": dict(torso=0, brazos=((60, 150), (80, 170)), piernas=((115, 15), (125, 25))),
    "bloqueo": dict(torso=-6, brazos=((40, 175), (60, 190)), piernas=((-26, -8), (22, 8))),
    "golpeado": dict(torso=-30, brazos=((-130, -170), (-40, -100)), piernas=((-30, -10), (22, 30))),
    "vuela": dict(torso=-55, brazos=((-150, -200), (-100, -150)), piernas=((40, 80), (-10, 40))),
    "rodilla_suelo": dict(torso=22, brazos=((10, 0), (40, 20)), piernas=((-15, -95), (70, 0))),
    "carga": dict(torso=18, brazos=((-80, -110), (-60, -100)), piernas=((-48, -15), (42, 15))),
    "tajo": dict(torso=28, brazos=((-120, -140), (95, 95)), piernas=((-72, -85), (66, 10))),
    "latigo": dict(torso=18, brazos=((-60, -100), (95, 80)), piernas=((-35, -12), (30, 10))),
    "lanzar": dict(torso=20, brazos=((80, 90), (95, 92)), piernas=((-38, -12), (30, 10))),
    "axe_arriba": dict(torso=-15, brazos=((-100, -140), (40, 150)), piernas=((0, 0), (172, 168))),
    "axe_abajo": dict(torso=25, brazos=((-80, -120), (30, 120)), piernas=((-10, -5), (60, 5))),
    "victoria": dict(torso=-4, brazos=((-35, -20), (140, 165)), piernas=((-12, 0), (12, 0))),
    "pie": dict(torso=0, brazos=((-12, -6), (12, 6)), piernas=((-8, 0), (8, 0))),
    "giro": dict(torso=45, brazos=((-140, -100), (-60, -20)), piernas=((10, -10), (-60, -110))),
}


def espejo(p):
    return dict(torso=-p["torso"],
                brazos=tuple((-a, -b) for a, b in p["brazos"]),
                piernas=tuple((-a, -b) for a, b in p["piernas"]))


def mezcla(a, b, t):
    def m(x, y):
        return x + (y - x) * t
    return dict(torso=m(a["torso"], b["torso"]),
                brazos=tuple((m(a["brazos"][i][0], b["brazos"][i][0]),
                              m(a["brazos"][i][1], b["brazos"][i][1])) for i in (0, 1)),
                piernas=tuple((m(a["piernas"][i][0], b["piernas"][i][0]),
                               m(a["piernas"][i][1], b["piernas"][i][1])) for i in (0, 1)))


def esqueleto(x, y, pose, rot=0.0, esc=1.0):
    """Articulaciones del stickman (pelvis en x,y; todo el cuerpo girado `rot`)."""
    L = {k: v * esc for k, v in LARGO.items()}
    to = math.radians(pose["torso"])
    u = (math.sin(to), -math.cos(to))
    P = (0.0, 0.0)
    hombro = (u[0] * L["torso"], u[1] * L["torso"])
    cuello = (u[0] * (L["torso"] + L["cuello"]), u[1] * (L["torso"] + L["cuello"]))
    cabeza = (u[0] * (L["torso"] + L["cuello"] + L["cabeza"]),
              u[1] * (L["torso"] + L["cuello"] + L["cabeza"]))
    J = {"P": P, "hombro": hombro, "cuello": cuello, "cabeza": cabeza,
         "codo": [], "mano": [], "rodilla": [], "pie": []}
    for i in (0, 1):
        a1, a2 = pose["brazos"][i]
        e = (hombro[0] + d(a1)[0] * L["brazo"], hombro[1] + d(a1)[1] * L["brazo"])
        J["codo"].append(e)
        J["mano"].append((e[0] + d(a2)[0] * L["antebrazo"], e[1] + d(a2)[1] * L["antebrazo"]))
        l1, l2 = pose["piernas"][i]
        k = (d(l1)[0] * L["muslo"], d(l1)[1] * L["muslo"])
        J["rodilla"].append(k)
        J["pie"].append((k[0] + d(l2)[0] * L["pierna"], k[1] + d(l2)[1] * L["pierna"]))
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))

    def tr(p):
        return (x + p[0] * c - p[1] * s, y + p[0] * s + p[1] * c)
    out = {}
    for k_, v in J.items():
        out[k_] = [tr(p) for p in v] if isinstance(v, list) else tr(v)
    return out


def puntos(J):
    return [J["P"], J["hombro"], J["cuello"], J["cabeza"]] + J["codo"] + J["mano"] + \
        J["rodilla"] + J["pie"]


def y_suelo(pose, rot, x=0):
    """Altura de pelvis para que el punto mas bajo toque el suelo."""
    J = esqueleto(0, 0, pose, rot)
    bajo = max(p[1] for p in puntos(J))
    bajo = max(bajo, J["cabeza"][1] + LARGO["cabeza"])
    return SUELO - bajo - GROSOR / 2


# =============================================================== COREOGRAFIA
class Coreo:
    def __init__(self, nombre, mira_derecha):
        self.n = nombre
        self.der = mira_derecha
        self.k = []                       # (f, pose, x, y, rot, ease)
        self.golpes_aire = []             # aterrizajes (para sonido)

    def pose(self, nombre):
        p = POSES[nombre]
        return p if self.der else espejo(p)

    def key(self, f, pose, x, y=None, rot=0.0, e="io"):
        p = self.pose(pose) if isinstance(pose, str) else pose
        r = rot if self.der else -rot
        if y is None:
            y = y_suelo(p, r)
        self.k.append((f, p, x, y, r, e))
        self.k.sort(key=lambda q: q[0])

    def en(self, f):
        ks = self.k
        if f <= ks[0][0]:
            a = b = ks[0]
        elif f >= ks[-1][0]:
            a = b = ks[-1]
        else:
            for i in range(len(ks) - 1):
                if ks[i][0] <= f < ks[i + 1][0]:
                    a, b = ks[i], ks[i + 1]
                    break
        t = 0 if b[0] == a[0] else ease((f - a[0]) / (b[0] - a[0]), a[5])
        pose = mezcla(a[1], b[1], t)
        x = a[2] + (b[2] - a[2]) * t
        y = a[3] + (b[3] - a[3]) * t
        rot = a[4] + (b[4] - a[4]) * t
        return pose, x, y, rot

    def J(self, f):
        pose, x, y, rot = self.en(f)
        return esqueleto(x, y, pose, rot)

    def lanzar(self, f0, vx, vy, spin, pose="vuela"):
        """Salir despedido: parabola + giro, rebote y deslizamiento. Devuelve (f, x)."""
        _, x, y, rot = self.en(f0)
        rot = rot if self.der else -rot
        p = self.pose(pose)
        f = f0
        rebotes = 0
        while True:
            f += 1
            x += vx
            y += vy
            vy += G
            rot += spin
            yl = SUELO - 18                            # pelvis tumbado
            if y >= yl and vy > 0:
                y = yl
                rebotes += 1
                self.golpes_aire.append((f, min(1.0, abs(vy) / 25)))
                if rebotes >= 2 or abs(vy) < 6:
                    break
                vy = -vy * .35
                vx *= .55
                spin *= .4
            self.key(f, p, x, y, rot, "lin")
        tumb = -90 if (self.der and vx < 0) or (not self.der and vx > 0) else 90
        tumb = tumb if self.der else -tumb
        for _ in range(7):                              # se arrastra por el suelo
            f += 1
            vx *= .72
            x += vx
            rot += (tumb - rot) * .45
            self.key(f, p, x, SUELO - 18, rot, "lin")
        return f, x

    def levantar(self, f, x, rapido=False):
        dt = 6 if rapido else 9
        self.key(f + dt, "agacha", x, None, 0, "out")
        self.key(f + dt * 2, "guardia", x, None, 0, "io")
        return f + dt * 2


# Golpes: (escena, atacante, victima, articulacion de contacto, fuerza, elemento, rayosX)
GOLPES = []
RX = {}                                     # escena -> (victima, hueso)
F_FIN_PELEA = 0


def coreografia():
    global F_FIN_PELEA
    A = Coreo("AGUA", True)
    B = Coreo("FUEGO", False)

    def golpe(f, at, vic, punto, fuerza, elem, rx=None):
        GOLPES.append((f, at, vic, punto, fuerza, elem))
        if rx:
            RX[f] = (vic, rx)

    # ---- 0: presentacion
    A.key(0, "guardia", 330)
    B.key(0, "guardia", 750)
    A.key(18, "guardia2", 330)
    B.key(18, "guardia2", 750)
    # ---- E1: corren y chocan punos (38)
    for i, f in enumerate(range(20, 36, 4)):
        A.key(f, "correr1" if i % 2 == 0 else "correr2", 330 + (f - 18) * 11, None, 0, "lin")
        B.key(f, "correr1" if i % 2 == 0 else "correr2", 750 - (f - 18) * 11, None, 0, "lin")
    A.key(36, "puno_ant", 505, None, 0, "out")
    B.key(36, "puno_ant", 575, None, 0, "out")
    A.key(38, "puno", 488, None, 0, "out")
    B.key(38, "puno", 592, None, 0, "out")
    golpe(38, "AGUA", "FUEGO", "choque", 1.0, "choque")
    A.key(44, "golpeado", 430, None, 0, "out")
    B.key(44, "golpeado", 650, None, 0, "out")
    A.key(52, "guardia", 420)
    B.key(52, "guardia", 660)
    # ---- E2: patada giratoria de FUEGO (62)
    B.key(55, "patada_ant", 625, None, 0, "out")
    B.key(58, "giro", 600, None, 0, "out")                 # de espaldas, pierna atras
    B.key(62, "patada_alta", 575, None, 0, "out")          # la pierna barre en arco
    B.key(70, "guardia", 565, None, 0)
    B.key(80, "guardia2", 560, None, 0)
    A.key(58, "guardia", 425)
    A.key(60, "bloqueo", 428, None, 0, "out")
    A.key(62, "golpeado", 420, None, 0, "lin")
    golpe(62, "FUEGO", "AGUA", "cabeza", .9, "fuego")
    fa, xa = A.lanzar(62, -11, -14, -22)
    fa = A.levantar(fa, xa, rapido=True)
    # ---- E3: AGUA contraataca: carrera + rodillazo volador (fa+8)
    xb = B.en(80)[1]
    A.key(fa + 2, "correr1", xa + 40, None, 0, "lin")
    A.key(fa + 5, "correr2", xb - 140, None, 0, "lin")
    fk = fa + 9
    A.key(fk, "rodilla", xb - 95, SUELO - 190, 0, "out")
    B.key(fk - 1, "guardia2", xb)
    B.key(fk, "golpeado", xb + 4, None, 0, "lin")
    golpe(fk, "AGUA", "FUEGO", "cuello", 1.0, "agua")
    # FUEGO sale hacia arriba; AGUA salta detras y le pega en el aire
    _, x0, y0, _ = B.en(fk)
    pb = B.pose("vuela")
    traj = []
    x, y, vx, vy, rot = x0, y0, 4.0, -26.0, 0.0
    for i in range(1, 26):
        x += vx
        y += vy
        vy += G
        rot += 14
        traj.append((fk + i, x, y, rot))
    for f, x, y, rot in traj[:9]:
        B.key(f, pb, x, y, rot if B.der else -rot, "lin")
    A.key(fk + 4, "tuck", xb - 50, SUELO - 330, -180, "lin")
    fp = fk + 9                                     # puno aereo
    _, bx, by, _ = B.en(fp)
    A.key(fp - 2, "puno_ant", bx - 140, by + 10, -340, "out")
    A.key(fp, "puno", bx - 118, by + 15, -360, "out")
    golpe(fp, "AGUA", "FUEGO", "cuello", .9, "agua")
    # el golpe lo frena: sube un poco mas despacio
    x, y = bx, by
    vx, vy, rot = 6.0, -6.0, traj[8][3]
    for i in range(1, 7):
        x += vx
        y += vy
        vy += G
        rot += 10
        B.key(fp + i, pb, x, y, -rot, "lin")
    fpat = fp + 6                                   # patada de remate -> RAYOS X costillas
    _, bx, by, _ = B.en(fpat)
    A.key(fpat - 3, "patada_ant", bx - 150, by + 30, -360, "out")
    A.key(fpat, "patada", bx - 140, by + 10, -360, "out")
    golpe(fpat, "AGUA", "FUEGO", "cuello", 1.3, "agua", "costillas")
    # FUEGO cae en picado al suelo
    x, y, vx, vy, rot = bx, by, 7.0, 18.0, -rot
    f = fpat
    while y < SUELO - 18:
        f += 1
        x += vx
        y = min(SUELO - 18, y + vy)
        vy += G * 1.5
        rot -= 12
        B.key(f, pb, x, y, rot, "lin")
    B.golpes_aire.append((f, 1.0))
    golpe(f, "AGUA", "FUEGO", "suelo", 1.0, "crater")
    for i in range(6):
        f += 1
        x += 3 * (6 - i) / 6
        B.key(f, pb, x, SUELO - 18, -90 if not B.der else 90, "lin")
    fb_suelo, xb_suelo = f, x
    # AGUA aterriza
    A.key(fpat + 7, "tuck", bx - 60, SUELO - 160, -360, "lin")
    A.key(fpat + 11, "agacha", bx - 70, None, -360, "out")
    A.key(fpat + 20, "guardia", bx - 80, None, -360)
    ax_guardia = bx - 80
    # ---- E4: FUEGO se levanta con explosion de fuego + uppercut llameante
    f = fb_suelo + 6
    B.key(f, "agacha", xb_suelo, None, 0, "out")
    B.key(f + 6, "carga", xb_suelo, None, 0, "io")
    fexp = f + 8
    golpe(fexp, "FUEGO", "AGUA", "explosion", .8, "explosion")
    A.key(fexp - 1, "guardia", ax_guardia, None, -360)
    A.key(fexp + 5, "golpeado", ax_guardia - 60, None, -360, "out")
    A.key(fexp + 12, "guardia", ax_guardia - 70, None, -360)
    fu = fexp + 16
    xa2 = ax_guardia - 70
    B.key(fu - 6, "uppercut_ant", xa2 + 120, None, 0, "out")
    B.key(fu, "uppercut", xa2 + 50, SUELO - 200, 0, "out")
    golpe(fu, "FUEGO", "AGUA", "cabeza", 1.1, "fuego")
    A.key(fu - 1, "guardia", xa2, None, -360)
    fa, xa = A.lanzar(fu, -3, -30, -18)
    # en el aire FUEGO remata con patada de hacha... AGUA cae de pie (girando)
    B.key(fu + 6, "axe_arriba", xa2 + 30, SUELO - 300, 0, "out")
    B.key(fu + 12, "axe_abajo", xa2 + 10, SUELO - 260, 0, "out")
    B.key(fu + 22, "agacha", xa2 + 40, None, 0, "out")
    B.key(fu + 30, "guardia", xa2 + 60, None, 0)
    fa = A.levantar(fa, xa, rapido=True)
    # ---- E5: intercambio rapido en el suelo
    xa, xb = A.en(fa)[1], B.en(fa)[1]
    gap = xb - xa
    f = max(fa, fu + 30) + 2
    A.key(f, "guardia2", xa)
    B.key(f, "guardia2", xb)
    xa += gap * .35
    A.key(f + 5, "puno_ant", xa, None, 0, "out")             # puno -> bloqueo
    A.key(f + 7, "puno", xa + 30, None, 0, "out")
    B.key(f + 7, "bloqueo", xb, None, 0, "out")
    golpe(f + 7, "AGUA", "FUEGO", "manos", .5, "bloqueo")
    B.key(f + 11, "patada_ant", xb, None, 0, "out")          # patada -> AGUA se agacha
    B.key(f + 14, "patada_alta", xb - 20, None, 0, "out")
    A.key(f + 13, "agacha", xa + 10, None, 0, "out")
    A.key(f + 18, "barrida", xa + 50, SUELO - 70, 0, "out")    # barrida -> FUEGO salta
    B.key(f + 17, "agacha", xb - 10, None, 0, "out")
    B.key(f + 20, "tuck", xb - 30, SUELO - 260, -180, "lin")
    B.key(f + 24, "tuck", xb - 70, SUELO - 300, -330, "lin")
    fv = f + 27                                               # patada en voltereta
    B.key(fv - 1, "patada_ant", xb - 110, SUELO - 240, -340, "out")
    B.key(fv, "patada", xb - 140, SUELO - 230, -360, "out")
    A.key(f + 22, "guardia", xa + 40, None, 0, "out")
    A.key(fv - 1, "bloqueo", xa + 40, None, 0, "out")
    golpe(fv, "FUEGO", "AGUA", "codo", 1.2, "fuego", "brazo")  # RAYOS X brazo
    A.key(fv + 2, "golpeado", xa + 30, None, 0, "out")
    fa, xa = A.lanzar(fv + 2, -9, -12, -15)
    B.key(fv + 7, "agacha", xb - 150, None, -360, "out")
    B.key(fv + 15, "guardia", xb - 150, None, -360)
    fa = A.levantar(fa, xa)
    # ---- E6: latigo de agua: agarra a FUEGO y lo estrella
    xb = B.en(fa)[1]
    fl = fa + 4
    A.key(fl - 3, "carga", xa, None, 0, "out")
    A.key(fl, "latigo", xa + 10, None, 0, "out")
    A.key(fl + 18, "latigo", xa + 10, None, 0)
    golpe(fl + 3, "AGUA", "FUEGO", "pie", .6, "latigo")
    B.key(fl + 2, "guardia", xb, None, -360)
    _, bx, by, _ = B.en(fl + 3)
    cx = (xa + bx) / 2
    for i in range(1, 15):                                    # arco por encima de AGUA
        t = i / 14
        ang = math.pi * t
        x = cx + (bx - cx) * math.cos(ang) - (60 * t)
        y = by - 340 * math.sin(ang)
        B.key(fl + 3 + i, "vuela", x, min(y, SUELO - 18), -360 - 200 * t, "lin")
    fsl = fl + 18
    B.key(fsl, "vuela", x - 20, SUELO - 18, -560, "out")
    golpe(fsl, "AGUA", "FUEGO", "suelo", 1.2, "crater")
    B.golpes_aire.append((fsl, 1.0))
    fb, xb2 = B.lanzar(fsl, -5, -12, -10)
    fb = B.levantar(fb, xb2)
    A.key(fsl + 6, "guardia", xa + 10, None, 0)
    # ---- E7: bolas de fuego; AGUA las esquiva con volteretas y corta la ultima
    xa = A.en(fb)[1]
    xb = B.en(fb)[1]
    fbolas = [fb + 6, fb + 14, fb + 22]
    for i, t in enumerate(fbolas):
        B.key(t - 3, "carga", xb, None, 0, "out")
        B.key(t, "lanzar", xb, None, 0, "out")
    B.key(fbolas[-1] + 8, "guardia", xb)
    A.key(fbolas[0] + 4, "agacha", xa, None, 0, "out")
    A.key(fbolas[0] + 7, "tuck", xa - 30, SUELO - 260, 180, "lin")     # mortal atras
    A.key(fbolas[0] + 11, "tuck", xa - 60, SUELO - 220, 360, "lin")
    A.key(fbolas[1] + 3, "agacha", xa - 70, None, 360, "out")
    A.key(fbolas[1] + 7, "tuck", xa - 20, SUELO - 220, 540, "lin")      # mortal lateral
    A.key(fbolas[1] + 11, "agacha", xa + 30, None, 720, "out")
    A.key(fbolas[2] + 9, "tajo", xa + 60, None, 720, "out")             # corta la bola
    A.key(fbolas[2] + 16, "guardia2", xa + 60, None, 720)
    golpe(fbolas[2] + 9, "AGUA", "FUEGO", "vapor", .7, "vapor")
    # ---- E8: cargan y se cruzan (tajo final)
    f = fbolas[2] + 18
    xa, xb = A.en(f)[1], B.en(f)[1]
    A.key(f, "carga", xa, None, 720)
    B.key(f, "carga", xb, None, 0)
    A.key(f + 24, "carga", xa, None, 720)
    B.key(f + 24, "carga", xb, None, 0)
    fc = f + 28
    mid = (xa + xb) / 2
    A.key(fc, "tajo", mid + 170, None, 720, "out")
    B.key(fc, "tajo", mid - 170, None, 0, "out")
    golpe(fc, "AGUA", "FUEGO", "cruce", 1.4, "cruce")
    A.key(fc + 30, "tajo", mid + 175, None, 720)
    B.key(fc + 30, "tajo", mid - 175, None, 0)
    # AGUA cae de rodilla... pero FUEGO se desploma
    A.key(fc + 40, "rodilla_suelo", mid + 175, None, 720, "out")
    B.key(fc + 46, "golpeado", mid - 175, None, 0, "out")
    fko, xko = B.lanzar(fc + 46, 3, -6, 8)
    A.key(fc + 66, "rodilla_suelo", mid + 175, None, 720)
    A.key(fc + 76, "guardia", mid + 175, None, 720)
    A.key(fc + 90, "victoria", mid + 175, None, 720)
    F_FIN_PELEA = fc + 110
    A.key(F_FIN_PELEA + 200, "victoria", mid + 175, None, 720)
    B.key(F_FIN_PELEA + 200, "vuela", xko, SUELO - 18, B.k[-1][4] if B.der else -B.k[-1][4], "lin")
    return {"AGUA": A, "FUEGO": B}


COREO = coreografia()
F_KO = F_FIN_PELEA - 64
PARADA = {}                                   # escena -> fotogramas de micro-congelado
for g in GOLPES:
    PARADA[g[0]] = 8 if g[0] in RX else (4 if g[4] >= 1.0 else 2)


def escena(f):
    """Tiempo real -> (escena, congelado_en, progreso)."""
    s = f
    for t in sorted(PARADA):
        if s > t:
            if s <= t + PARADA[t]:
                return t, t, s - t
            s -= PARADA[t]
    return s, None, 0


def real(s):
    return s + sum(PARADA[t] for t in PARADA if t < s)


F_TITULO = 46                                 # titulo antes de la pelea
F_PELEA_FIN = F_TITULO + real(F_FIN_PELEA)
F_FIN = F_PELEA_FIN + 150


# ================================================================= ESCENA
class Escena:
    def __init__(self):
        self.rnd = random.Random(2)
        self.hist = {"AGUA": [], "FUEGO": []}
        self.part = []
        self.ondas = []
        self.cam = [540.0, SUELO - 260.0, 1.0]
        self.eventos = []
        self.bolas = []

    def J(self, n, s):
        return COREO[n].J(s)

    # -------------------------------------------------------- simulacion
    def paso(self, f):
        if f < F_TITULO or f >= F_PELEA_FIN:
            return
        s, cong, k = escena(f - F_TITULO)
        self.s, self.cong, self.kcong = s, cong, k
        for n in ("AGUA", "FUEGO"):
            J = self.J(n, s)
            if cong is None:
                self.hist[n].append(J)
                self.hist[n] = self.hist[n][-7:]
            # particulas del elemento en manos y pies rapidos
            if cong is None and len(self.hist[n]) > 2:
                for parte in ("mano", "pie"):
                    for i in (0, 1):
                        a, b = self.hist[n][-2][parte][i], J[parte][i]
                        v = math.dist(a, b)
                        if v > 26 and self.rnd.random() < .5:
                            col = COLOR[n][2]
                            self.part.append([b[0], b[1], (b[0] - a[0]) * .15, (b[1] - a[1]) * .15,
                                              col, 14, .4 if n == "AGUA" else -.3,
                                              self.rnd.uniform(3, 7), "gota" if n == "AGUA" else "llama"])
            if n == "FUEGO" and f % 2 == 0:
                c = J["cabeza"]
                self.part.append([c[0] + self.rnd.uniform(-8, 8), c[1] - 14, self.rnd.uniform(-.6, .6),
                                  self.rnd.uniform(-3, -1.5), (1, .6, .2), 12, -.05, 6, "llama"])
        if cong is None:
            for g in GOLPES:
                if g[0] == s:
                    self.impacto(f, g, s)
            for n in ("AGUA", "FUEGO"):
                for fa, fu in COREO[n].golpes_aire:
                    if fa == s:
                        J = self.J(n, s)
                        self.polvo(J["P"][0], fu)
                        self.eventos.append((f, "suelo", n, fu))
            # golpes de aire (whoosh) en anticipaciones de ataque
            for n, c in COREO.items():
                for kk in c.k:
                    if kk[0] == s and kk[5] == "out":
                        self.eventos.append((f, "whoosh", n, 1))
            self.mover()
        self.camara(f)

    def impacto(self, f, g, s):
        t, at, vic, punto, fuerza, elem = g
        Jv, Ja = self.J(vic, s), self.J(at, s)
        if punto == "choque":
            p = ((Ja["mano"][1][0] + Jv["mano"][1][0]) / 2, (Ja["mano"][1][1] + Jv["mano"][1][1]) / 2)
        elif punto in ("cabeza", "cuello", "codo"):
            p = Jv["cabeza"] if punto == "cabeza" else (Jv["cuello"] if punto == "cuello" else Jv["codo"][1])
        elif punto == "suelo":
            p = (Jv["P"][0], SUELO)
        elif punto == "explosion":
            p = Ja["P"]
        elif punto == "cruce":
            p = ((Ja["P"][0] + Jv["P"][0]) / 2, Ja["hombro"][1])
        else:
            p = Jv["hombro"]
        self.ondas.append([p[0], p[1], 10, fuerza, elem])
        cols = {"agua": [(.7, .95, 1), (1, 1, 1)], "fuego": [(1, .8, .3), (1, .5, .15)],
                "choque": [(1, 1, 1), (.7, .95, 1), (1, .7, .3)], "crater": [(.6, .55, .6)],
                "bloqueo": [(1, 1, .8)], "explosion": [(1, .7, .2), (1, .4, .1)],
                "latigo": [(.6, .9, 1)], "vapor": [(1, 1, 1)], "cruce": [(1, 1, 1), (.7, .95, 1), (1, .7, .3)]}[elem]
        for _ in range(int(8 + 12 * fuerza)):
            a = self.rnd.uniform(0, 6.28)
            v = self.rnd.uniform(5, 16) * fuerza
            self.part.append([p[0], p[1], math.cos(a) * v, math.sin(a) * v, self.rnd.choice(cols),
                              self.rnd.randint(8, 18), .6, self.rnd.uniform(3, 7), "chispa"])
        if elem in ("crater", "explosion", "vapor", "cruce") or punto == "suelo":
            self.polvo(p[0], fuerza, vapor=elem in ("vapor", "explosion", "cruce"))
        self.eventos.append((f, elem, vic, fuerza))
        if s in RX:
            self.eventos.append((f, "crack", vic, 1))

    def polvo(self, x, fuerza, vapor=False):
        for _ in range(int(10 + 16 * fuerza)):
            lado = self.rnd.choice((-1, 1))
            col = (1, 1, 1) if vapor else (.55, .55, .65)
            self.part.append([x + self.rnd.uniform(-20, 20), SUELO - 6, lado * self.rnd.uniform(3, 10) * fuerza,
                              -self.rnd.uniform(1, 4), col, self.rnd.randint(16, 30), -.02,
                              self.rnd.uniform(8, 16) * min(1.0, fuerza), "humo"])

    def mover(self):
        vivas = []
        for p in self.part:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += p[6]
            if p[8] == "humo":
                p[2] *= .9
                p[3] *= .92
            if p[1] > SUELO and p[8] in ("chispa", "gota"):
                p[1] = SUELO
                p[3] *= -.3
            p[5] -= 1
            if p[5] > 0:
                vivas.append(p)
        self.part = vivas
        for o in self.ondas:
            o[2] += 14 * o[3]
        self.ondas = [o for o in self.ondas if o[2] < 140 * o[3]]

    def camara(self, f):
        s = self.s
        Ja, Jf = self.J("AGUA", s), self.J("FUEGO", s)
        cx = (Ja["P"][0] + Jf["P"][0]) / 2
        cy = min(Ja["P"][1], Jf["P"][1], SUELO - 90) - 20
        dist = abs(Ja["P"][0] - Jf["P"][0]) + abs(Ja["P"][1] - Jf["P"][1]) * .6
        z = max(1.7, min(2.8, 1050 / (dist + 180)))
        if self.cong is not None and self.cong in RX:
            v, _ = RX[self.cong]
            Jv = self.J(v, s)
            cx, cy, z = Jv["hombro"][0], Jv["hombro"][1], 3.2
        k = .22 if self.cong is None else .3
        self.cam[0] += (cx - self.cam[0]) * k
        self.cam[1] += (cy - self.cam[1]) * k
        self.cam[2] += (z - self.cam[2]) * k


# ================================================================ DIBUJO
def linea(ctx, a, b, w, col, alfa=1.0):
    ctx.set_source_rgba(*col, alfa)
    ctx.set_line_width(w)
    ctx.move_to(*a)
    ctx.line_to(*b)
    ctx.stroke()


def stickman(ctx, J, n, alfa=1.0, esc=1.0, brillo=True):
    claro, oscuro, _ = COLOR[n]
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    w = GROSOR * esc
    if brillo and alfa > .9:                                  # halo de color
        rg = cairo.RadialGradient(*J["hombro"], 10, *J["hombro"], 140 * esc)
        rg.add_color_stop_rgba(0, *claro, .18)
        rg.add_color_stop_rgba(1, *claro, 0)
        ctx.set_source(rg)
        ctx.arc(*J["hombro"], 140 * esc, 0, 2 * math.pi)
        ctx.fill()
    for i, col in ((0, oscuro),):                              # miembros traseros
        for a, b, c in ((J["hombro"], J["codo"][i], J["mano"][i]), (J["P"], J["rodilla"][i], J["pie"][i])):
            ctx.set_source_rgba(*col, alfa)
            ctx.set_line_width(w)
            ctx.move_to(*a)
            ctx.line_to(*b)
            ctx.line_to(*c)
            ctx.stroke()
    ctx.set_source_rgba(*claro, alfa)
    ctx.set_line_width(w)
    ctx.move_to(*J["P"])
    ctx.line_to(*J["cuello"])
    ctx.stroke()
    ctx.arc(*J["cabeza"], LARGO["cabeza"] * esc, 0, 2 * math.pi)
    ctx.fill()
    for a, b, c in ((J["P"], J["rodilla"][1], J["pie"][1]), (J["hombro"], J["codo"][1], J["mano"][1])):
        ctx.move_to(*a)
        ctx.line_to(*b)
        ctx.line_to(*c)
        ctx.stroke()


def estela(ctx, pts, w, col, alfa):
    """Smear: cinta curva que se afina hacia atras."""
    if len(pts) < 3:
        return
    izq, der = [], []
    n = len(pts)
    for i, p in enumerate(pts):
        q = pts[min(i + 1, n - 1)]
        r = pts[max(i - 1, 0)]
        dx, dy = q[0] - r[0], q[1] - r[1]
        dd = math.hypot(dx, dy) or 1
        nx, ny = -dy / dd, dx / dd
        ancho = w * (i / (n - 1)) ** 1.3
        izq.append((p[0] + nx * ancho, p[1] + ny * ancho))
        der.append((p[0] - nx * ancho, p[1] - ny * ancho))
    ctx.new_path()
    ctx.move_to(*izq[0])
    for p in izq[1:]:
        ctx.line_to(*p)
    for p in reversed(der):
        ctx.line_to(*p)
    ctx.close_path()
    g = cairo.LinearGradient(*pts[0], *pts[-1])
    g.add_color_stop_rgba(0, *col, 0)
    g.add_color_stop_rgba(1, *col, alfa)
    ctx.set_source(g)
    ctx.fill()


def curva(pts, k=4):
    """Suaviza una lista de puntos (Catmull-Rom)."""
    if len(pts) < 3:
        return pts
    out = []
    for i in range(len(pts) - 1):
        p0 = pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        for j in range(k):
            t = j / k
            t2, t3 = t * t, t * t * t
            out.append(tuple(.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * t +
                                   (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2 +
                                   (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3) for c in (0, 1)))
    out.append(pts[-1])
    return out


class Dibujo:
    def __init__(self, esc):
        self.e = esc

    def fondo(self, ctx, f):
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, .03, .05, .14)
        g.add_color_stop_rgb(.55, .1, .22, .45)
        g.add_color_stop_rgb(.72, .28, .45, .7)
        g.add_color_stop_rgb(1, .06, .08, .14)
        ctx.set_source(g)
        ctx.paint()

    def mundo(self, ctx, f):
        cx, cy, z = self.e.cam
        # montanas con paralaje
        for capa, (alto, col, par) in enumerate(((330, (.12, .2, .38), .3), (210, (.08, .13, .26), .55))):
            ctx.save()
            ctx.translate(-cx * par * z, 0)
            ctx.set_source_rgb(*col)
            ctx.move_to(-2000, SUELO)
            for x in range(-2000, 3000, 60):
                y = SUELO - alto - 70 * math.sin(x / 260 + capa * 2) - 40 * math.sin(x / 97 + capa)
                ctx.line_to(x, y)
            ctx.line_to(3000, SUELO)
            ctx.close_path()
            ctx.fill()
            ctx.restore()
        ctx.set_source_rgb(.07, .1, .18)                          # suelo
        ctx.rectangle(-3000, SUELO, 7000, 1400)
        ctx.fill()
        ctx.set_source_rgba(.5, .7, 1, .35)
        ctx.rectangle(-3000, SUELO, 7000, 4)
        ctx.fill()
        ctx.set_source_rgba(.4, .6, 1, .08)                       # lineas de perspectiva
        ctx.set_line_width(2)
        for x in range(-2000, 3000, 120):
            ctx.move_to(x, SUELO)
            ctx.line_to(540 + (x - 540) * 2.2, SUELO + 600)
        ctx.stroke()

    def personajes(self, ctx, s, cong):
        for n in ("FUEGO", "AGUA"):
            hist = self.e.hist[n]
            J = self.e.J(n, s)
            claro, _, efecto = COLOR[n]
            # imagenes fantasma si el cuerpo va rapido
            if len(hist) >= 3:
                v = math.dist(hist[-3]["P"], hist[-1]["P"])
                if v > 40:
                    for i, alfa in ((-3, .18), (-2, .3)):
                        stickman(ctx, hist[i], n, alfa, brillo=False)
            # estelas (smears) de manos y pies
            if len(hist) >= 4:
                for parte in ("mano", "pie"):
                    for i in (0, 1):
                        pts = [h[parte][i] for h in hist[-6:]]
                        rec = sum(math.dist(pts[j], pts[j + 1]) for j in range(len(pts) - 1))
                        if rec > 90:
                            estela(ctx, curva(pts[-5:]), GROSOR * .85, efecto, min(.7, rec / 320))
            stickman(ctx, J, n)
            if n == "AGUA":                                      # gotas que cuelgan
                for k, p in enumerate((J["mano"][1], J["pie"][1])):
                    ctx.set_source_rgba(.75, .95, 1, .8)
                    ctx.arc(p[0] + 3, p[1] + 12 + 3 * math.sin(s / 3 + k), 4, 0, 2 * math.pi)
                    ctx.fill()

    def efectos(self, ctx, s):
        A, B = self.e.J("AGUA", s), self.e.J("FUEGO", s)
        for g in GOLPES:                                        # latigo de agua
            if g[5] == "latigo" and g[0] - 3 <= s <= g[0] + 15:
                m = A["mano"][1]
                obj = B["pie"][0]
                ctx.set_source_rgba(.55, .9, 1, .9)
                ctx.set_line_width(9)
                ctx.move_to(*m)
                for j in range(1, 13):
                    t = j / 12
                    p = (m[0] + (obj[0] - m[0]) * t, m[1] + (obj[1] - m[1]) * t)
                    ctx.line_to(p[0] + math.sin(t * 10 + s) * 6, p[1] - math.sin(t * math.pi) * 60)
                ctx.stroke()
        # bolas de fuego
        c = COREO["FUEGO"]
        lanzadas = [kk[0] for kk in c.k if kk[1] == c.pose("lanzar") and kk[5] == "out"]
        for t0 in lanzadas:
            k = s - t0
            if 0 <= k < 14:
                J0 = self.e.J("FUEGO", t0)
                x = J0["mano"][1][0] - k * 34
                y = J0["mano"][1][1] + math.sin(k / 2) * 4
                if k > 11 and t0 == lanzadas[-1]:
                    continue
                rg = cairo.RadialGradient(x, y, 2, x, y, 46)
                rg.add_color_stop_rgba(0, 1, 1, .85, 1)
                rg.add_color_stop_rgba(.4, 1, .55, .15, .9)
                rg.add_color_stop_rgba(1, 1, .4, .1, 0)
                ctx.set_source(rg)
                ctx.arc(x, y, 46, 0, 2 * math.pi)
                ctx.fill()
                estela(ctx, [(x + 140, y), (x + 90, y + 4), (x + 40, y - 3), (x, y)], 26, (1, .5, .15), .7)
        # aura de carga final
        for n, J in (("AGUA", A), ("FUEGO", B)):
            for g in GOLPES:
                if g[5] == "cruce" and g[0] - 28 <= s < g[0]:
                    k = (s - (g[0] - 28)) / 28
                    rg = cairo.RadialGradient(*J["hombro"], 10, *J["hombro"], 120 + 60 * k)
                    rg.add_color_stop_rgba(0, *COLOR[n][2], .5 * k)
                    rg.add_color_stop_rgba(1, *COLOR[n][2], 0)
                    ctx.set_source(rg)
                    ctx.arc(*J["hombro"], 120 + 60 * k, 0, 2 * math.pi)
                    ctx.fill()
                if g[5] == "cruce" and g[0] <= s < g[0] + 6:         # lineas del cruce
                    ctx.set_source_rgba(1, 1, 1, 1 - (s - g[0]) / 6)
                    ctx.set_line_width(10)
                    ctx.move_to(A["P"][0] - 400, A["hombro"][1])
                    ctx.line_to(B["P"][0] + 400, B["hombro"][1])
                    ctx.stroke()

    def particulas(self, ctx):
        for x, y, vx, vy, col, vida, g, tam, tipo in self.e.part:
            a = min(1, vida / 10)
            if tipo == "humo":
                ctx.set_source_rgba(*col, a * .22)
                ctx.arc(x, y, tam * (1 + (30 - vida) / 25), 0, 2 * math.pi)
                ctx.fill()
            elif tipo == "llama":
                ctx.set_source_rgba(*col, a * .9)
                ctx.arc(x, y, tam * vida / 14, 0, 2 * math.pi)
                ctx.fill()
            else:
                ctx.set_source_rgba(*col, a)
                ctx.set_line_width(tam * .8)
                ctx.move_to(x, y)
                ctx.line_to(x - vx * .7, y - vy * .7)
                ctx.stroke()
        for x, y, r, fu, elem in self.e.ondas:
            col = {"agua": (.7, .95, 1), "fuego": (1, .7, .3)}.get(elem, (1, 1, 1))
            ctx.set_source_rgba(*col, max(0, 1 - r / (140 * fu)) * .6)
            ctx.set_line_width(6 * fu)
            ctx.arc(x, y, r, 0, 2 * math.pi)
            ctx.stroke()

    def impacto_estrella(self, ctx, s, cong, k):
        for g in GOLPES:
            if g[0] == s and cong == s:
                Jv = self.e.J(g[2], s)
                p = Jv["cabeza"] if g[3] == "cabeza" else Jv["hombro"]
                r = 70 + 40 * g[4]
                ctx.save()
                ctx.translate(*p)
                ctx.rotate(s)
                ctx.new_path()
                for j in range(16):
                    a = j * math.pi / 8
                    rr = r if j % 2 == 0 else r * .35
                    ctx.line_to(rr * math.cos(a), rr * math.sin(a))
                ctx.close_path()
                ctx.set_source_rgba(1, 1, 1, .95 if k < 2 else .6)
                ctx.fill()
                ctx.restore()

    def rayos_x(self, ctx, J, k, hueso):
        ctx.set_source_rgba(.02, .05, .16, .82)
        ctx.paint()
        bl = (.88, .97, 1)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(.4, .8, 1, .25)                      # silueta
        stickman(ctx, J, "AGUA", .25, brillo=False)

        def hueso_l(a, b, roto=False):
            ctx.set_source_rgb(*bl)
            ctx.set_line_width(6)
            if roto and k >= 2:
                sep = min(1, (k - 2) / 3) * 10
                m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                dd = math.dist(a, b) or 1
                ux, uy = (b[0] - a[0]) / dd, (b[1] - a[1]) / dd
                ctx.move_to(*a)
                ctx.line_to(m[0] - ux * sep, m[1] - uy * sep)
                ctx.move_to(m[0] + ux * sep, m[1] + uy * sep + sep * .4)
                ctx.line_to(*b)
                ctx.stroke()
                rg = cairo.RadialGradient(*m, 0, *m, 50)
                rg.add_color_stop_rgba(0, 1, .3, .2, .9)
                rg.add_color_stop_rgba(1, 1, .3, .2, 0)
                ctx.set_source(rg)
                ctx.arc(*m, 50, 0, 2 * math.pi)
                ctx.fill()
            else:
                ctx.move_to(*a)
                ctx.line_to(*b)
                ctx.stroke()
            for p in (a, b):
                ctx.set_source_rgb(*bl)
                ctx.arc(*p, 6, 0, 2 * math.pi)
                ctx.fill()
        for i in (0, 1):
            hueso_l(J["hombro"], J["codo"][i])
            hueso_l(J["codo"][i], J["mano"][i], hueso == "brazo" and i == 1)
            hueso_l(J["P"], J["rodilla"][i])
            hueso_l(J["rodilla"][i], J["pie"][i])
        hueso_l(J["P"], J["cuello"])
        u = ((J["cuello"][0] - J["P"][0]) / LARGO["torso"], (J["cuello"][1] - J["P"][1]) / LARGO["torso"])
        r = (-u[1], u[0])
        for j, t in enumerate((.85, .7, .55)):
            c = (J["P"][0] + (J["cuello"][0] - J["P"][0]) * t, J["P"][1] + (J["cuello"][1] - J["P"][1]) * t)
            hueso_l((c[0] - r[0] * 22, c[1] - r[1] * 22), (c[0] + r[0] * 22, c[1] + r[1] * 22),
                    hueso == "costillas" and j == 1)
        ctx.set_source_rgb(*bl)
        ctx.arc(*J["cabeza"], LARGO["cabeza"], 0, 2 * math.pi)
        ctx.fill()

    def texto(self, ctx, s, x, y, tam, col, borde=(.05, .05, .1), alfa=1.0, rot=0):
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(rot)
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(tam)
        ext = ctx.text_extents(s)
        ctx.move_to(-ext.x_advance / 2, 0)
        ctx.text_path(s)
        if borde is not None:
            ctx.set_source_rgba(*borde, alfa)
            ctx.set_line_width(tam * .16)
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.stroke_preserve()
        ctx.set_source_rgba(*col, alfa)
        ctx.fill()
        ctx.restore()

    def fotograma(self, ctx, f):
        self.fondo(ctx, f)
        if f < F_TITULO:
            self.titulo(ctx, f)
            return
        if f >= F_PELEA_FIN:
            self.final(ctx, f)
            return
        s, cong, k = self.e.s, self.e.cong, self.e.kcong
        cx, cy, z = self.e.cam
        temb = 0
        if cong is not None:
            g = next(g for g in GOLPES if g[0] == cong)
            temb = 14 * g[4]
        ox = random.Random(f).uniform(-temb, temb)
        oy = random.Random(f + 7).uniform(-temb, temb)
        ctx.save()
        ctx.translate(W / 2 + ox, H * .5 + oy)
        ctx.scale(z, z)
        ctx.translate(-cx, -cy)
        self.mundo(ctx, f)
        self.efectos(ctx, s)
        self.personajes(ctx, s, cong)
        self.particulas(ctx)
        if cong is not None and cong not in RX:
            self.impacto_estrella(ctx, s, cong, k)
        if cong is not None and cong in RX:
            v, hueso = RX[cong]
            self.rayos_x(ctx, self.e.J(v, s), k, hueso)
        ctx.restore()
        if cong is not None and cong in RX and k >= 2:
            tam = 120 + 40 * min(1, (k - 2) / 2)
            self.texto(ctx, "¡CRACK!", W / 2, 520, tam, (1, .88, .3), borde=(.55, .08, .08), rot=-.12)
            self.texto(ctx, {"costillas": "COSTILLAS", "brazo": "ANTEBRAZO"}[RX[cong][1]], W / 2, 620,
                       54, (1, 1, 1))
        if cong is not None and cong not in RX and k == 0:          # destello de impacto
            ctx.set_source_rgba(1, 1, 1, .35)
            ctx.paint()
        if F_KO <= s:
            kk = s - F_KO
            if kk > 20:
                self.texto(ctx, "K.O.", W / 2, 560, 200 + max(0, 30 - kk) * 6, (1, 1, 1),
                           borde=(.6, .05, .1))
        self.texto(ctx, "AGUA vs FUEGO", W / 2, 170, 62, (1, 1, 1))
        self.texto(ctx, "LA REVANCHA", W / 2, 240, 44, (1, .82, .35))

    def titulo(self, ctx, f):
        k = min(1, f / 10)
        ctx.set_source_rgba(.25, .6, 1, .35)
        ctx.rectangle(0, 0, W / 2, H)
        ctx.fill()
        ctx.set_source_rgba(1, .45, .2, .35)
        ctx.rectangle(W / 2, 0, W / 2, H)
        ctx.fill()
        JA = esqueleto(-200 + 500 * k, 1000, POSES["guardia"], 0, 2.2)
        JB = esqueleto(W + 200 - 500 * k, 1000, espejo(POSES["guardia"]), 0, 2.2)
        stickman(ctx, JA, "AGUA", esc=2.2)
        stickman(ctx, JB, "FUEGO", esc=2.2)
        self.texto(ctx, "AGUA", 300, 1420, 90, COLOR["AGUA"][0])
        self.texto(ctx, "FUEGO", 780, 1420, 90, COLOR["FUEGO"][0])
        if f > 12:
            e = 1 + max(0, 18 - f) * .25
            self.texto(ctx, "VS", W / 2, 900, 160 * e, (1, 1, 1), borde=(.5, .05, .1))
        if f > 20:
            self.texto(ctx, "LA REVANCHA", W / 2, 420, 100, (1, .82, .35))
            self.texto(ctx, "PARTE 2", W / 2, 300, 60, (1, 1, 1))

    def final(self, ctx, f):
        t = f - F_PELEA_FIN
        JA = esqueleto(W / 2, 1050, POSES["victoria"], 0, 2.4)
        JA = {k: ([(p[0], p[1] - abs(math.sin(t / 7)) * 20) for p in v] if isinstance(v, list)
                  else (v[0], v[1] - abs(math.sin(t / 7)) * 20)) for k, v in JA.items()}
        stickman(ctx, JA, "AGUA", esc=2.4)
        self.texto(ctx, "¡AGUA GANA", W / 2, 360, 104, COLOR["AGUA"][2])
        self.texto(ctx, "LA REVANCHA!", W / 2, 480, 104, COLOR["AGUA"][2])
        if t > 30:
            self.texto(ctx, "¿Fue justo?", W / 2, 1500, 80, (1, 1, 1))
        if t > 50 and (t // 8) % 2 == 0:
            self.texto(ctx, "COMENTA: AGUA o FUEGO", W / 2, 1620, 64, (1, .82, .35))
        if t > 70:
            self.texto(ctx, "¿Parte 3? Sígueme", W / 2, 1740, 54, (.8, .85, 1), borde=None)


# ================================================================ AUDIO
def lp(x, k):
    return np.convolve(x, np.ones(k) / k, mode="same")


def mezclar(*sigs):
    n = max(len(s) for s in sigs)
    out = np.zeros(n)
    for s in sigs:
        out[:len(s)] += s
    return out


def generar_audio(ruta, eventos):
    n = int(F_FIN / FPS * SR) + SR
    L, R = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(4)
    PAN = {"AGUA": -.4, "FUEGO": .4}

    def poner(f, sig, p=0.0, vol=1.0):
        i = int(f / FPS * SR)
        if i >= n or i < 0:
            return
        s_ = sig[:n - i] * vol
        L[i:i + len(s_)] += s_ * (1 - p) * .7
        R[i:i + len(s_)] += s_ * (1 + p) * .7

    def whoosh(v=.25):
        s_ = ruido(.16, v, 9, agudo=True, rnd=rng)
        return s_ * np.sin(np.linspace(0, np.pi, len(s_))) ** 2

    def golpe(v=1.0):
        return mezclar(bombo(.9 * v), ruido(.09, .45 * v, .025, rnd=rng),
                       onda(160, .1, "sin", .3 * v, hasta=70, decay=.04))

    def crack():
        s_ = ruido(.16, .9, .018, agudo=True, rnd=rng)
        for k in range(6):
            c = ruido(.03, .55, .006, agudo=True, rnd=rng)
            i = int((.02 + k * .018) * SR)
            s_[i:i + len(c)] += c[:len(s_) - i]
        return s_

    # musica: ritmo rapido (Re menor, 170 bpm aprox.)
    raices = [50, 46, 48, 45]
    for f in range(F_TITULO - 10, F_PELEA_FIN, 5):
        k = (f - F_TITULO + 10) // 5
        r = raices[(k // 16) % 4] - 12
        poner(f, onda(hz(r + (12 if k % 2 else 0)), .15, "tri", .2))
        if k % 4 in (0, 3):
            poner(f, bombo(.4))
        if k % 4 == 2:
            poner(f, caja(.17))
        poner(f, hihat(.04))
        if k % 8 in (0, 3, 6):
            poner(f, onda(hz(r + 36 + (0, 3, 7)[k % 3]), .12, "sq", .045, .25))
    poner(14, golpe(1.3))
    poner(14, onda(45, 1.4, "sin", .7, decay=.6))
    for f, tipo, quien, fu in eventos:
        p = PAN.get(quien, 0)
        if tipo == "whoosh":
            poner(f, whoosh(.18), p)
        elif tipo in ("agua", "fuego", "choque", "bloqueo", "latigo", "cruce"):
            poner(f, golpe(.6 + .6 * fu), p)
            if tipo == "agua":
                poner(f, lp(ruido(.3, .3, .12, rnd=rng), 3), p)
            if tipo == "fuego":
                poner(f, lp(ruido(.35, .3, .18, rnd=rng), 8) * 2, p)
            if tipo == "choque":
                poner(f, onda(45, 1.0, "sin", .6, decay=.4))
            if tipo == "cruce":
                poner(f, onda(3000, .6, "sin", .12, decay=.3) + onda(4500, .6, "sin", .08, decay=.2))
                poner(f, onda(40, 1.6, "sin", .8, decay=.7))
        elif tipo in ("crater", "suelo"):
            poner(f, golpe(.7 * fu + .3), p)
            poner(f, lp(ruido(.4, .25 * fu, .15, rnd=rng), 12), p)
        elif tipo == "explosion":
            poner(f, golpe(1.0), p)
            poner(f, lp(ruido(.8, .4, .4, rnd=rng), 8) * 2, p)
        elif tipo == "vapor":
            poner(f, ruido(.7, .3, .4, agudo=True, rnd=rng), p)
        elif tipo == "crack":
            poner(f + 2, crack() * .9, p)
            poner(f, onda(2200, .25, "sq", .035, .5), p)
            poner(f + 6, lp(onda(700, .35, "sq", .07, .5, hasta=280), 4), p)
    # final
    t0 = F_PELEA_FIN
    for nota, du in ((62, .12), (65, .12), (69, .12), (74, .5), (72, .15), (74, .15), (77, 1.2)):
        poner(t0, onda(hz(nota), du, "sq", .11, .5))
        poner(t0, onda(hz(nota - 5), du, "sq", .05, .25))
        t0 += du * FPS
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
    a = argparse.ArgumentParser(description="Agua vs Fuego 2: la revancha")
    a.add_argument("--salida", default="agua_vs_fuego_revancha")
    a.add_argument("--fotograma", type=int)
    a.add_argument("--tira", type=int, nargs=2, metavar=("DESDE", "HASTA"))
    args = a.parse_args()
    salida = os.path.abspath(args.salida)
    sup = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(sup)
    if args.fotograma is not None or args.tira:
        desde, hasta = (args.fotograma, args.fotograma) if args.tira is None else args.tira
        esc = Escena()
        dib = Dibujo(esc)
        cuadros = []
        for f in range(hasta + 1):
            esc.paso(f)
            if f >= desde:
                dib.fotograma(ctx, f)
                sup.flush()
                arr = np.frombuffer(bytes(sup.get_data()), np.uint8).reshape(H, W, 4)[:, :, 2::-1]
                cuadros.append(arr[::4, ::4].copy())
        from PIL import Image
        cols = min(8, len(cuadros))
        filas = (len(cuadros) + cols - 1) // cols
        hoja = Image.new("RGB", (cols * 270, filas * 480))
        for i, c in enumerate(cuadros):
            hoja.paste(Image.fromarray(c), ((i % cols) * 270, (i // cols) * 480))
        hoja.save(salida + ".png")
        print(salida + ".png", "F_FIN", F_FIN)
        return
    esc = Escena()
    for f in range(F_FIN):
        esc.paso(f)
    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    generar_audio(audio, esc.eventos)
    esc = Escena()
    dib = Dibujo(esc)
    ff = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", audio,
        "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", salida + ".mp4"], stdin=subprocess.PIPE)
    for f in range(F_FIN):
        esc.paso(f)
        dib.fotograma(ctx, f)
        sup.flush()
        ff.stdin.write(bytes(sup.get_data()))
    ff.stdin.close()
    ff.wait()
    print(f"Video guardado: {salida}.mp4 ({F_FIN / FPS:.1f} s)")


if __name__ == "__main__":
    main()
