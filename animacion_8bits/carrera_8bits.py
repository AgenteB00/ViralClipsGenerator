"""
"¿CUAL GANARA?" - Carrera 8 bits de 4 personajes con musica y efectos.

El publico apuesta en los comentarios por el 1, 2, 3 o 4.
- Intro con redoble de tambores y cuenta regresiva.
- Carrera con musica chiptune, saltos de vallas, una caida y publico.
- Fanfarria para el ganador, confeti y llamada a comentar.

El audio se sintetiza (ondas cuadradas, triangulares y ruido, como en
las consolas de 8 bits) y cada efecto se coloca en el fotograma exacto
en que ocurre en la animacion.

Uso:
    python carrera_8bits.py                    # ganador aleatorio
    python carrera_8bits.py --ganador 3        # elige quien gana
    python carrera_8bits.py --semilla 42 --salida carrera_42

Sin pantalla (servidor / nube):
    xvfb-run -a python carrera_8bits.py

Requiere: pyxel, numpy y ffmpeg.
"""

import argparse
import math
import os
import random
import subprocess
import tempfile
import wave

import numpy as np
import pyxel

# ---------------------------------------------------------------------------
# Configuracion general
# ---------------------------------------------------------------------------
W, H = 108, 192            # resolucion 8 bits (se escala x10 -> 1080x1920)
FPS = 30
SR = 44100                 # frecuencia de muestreo del audio

F_SALIDA = 180             # fotograma del "YA!"
F_GANADOR = 570            # fotograma en que el ganador cruza la meta
F_FIN = 735                # duracion total (24,5 s)
META = 600                 # distancia de la carrera en pixeles
VALLAS = (150, 300, 450)   # posiciones de las vallas
OFFSET = 14                # x en pantalla de la linea de salida

CORREDORES = [             # (numero, nombre, color de la paleta de Pyxel)
    (1, "ROJO", 8),
    (2, "AZUL", 12),
    (3, "VERDE", 11),
    (4, "AMARILLO", 10),
]

# Sprite del corredor: X = color del equipo, f = piel, 0 = ojos,
# 5 = pantalon, 4 = zapatillas, . = transparente
SPRITE = [
    [  # zancada
        "..XXXX..",
        ".XXXXXX.",
        ".XffffX.",
        ".Xf0f0X.",
        "..ffff..",
        "..XXXX..",
        ".fXXXXf.",
        "f.XXXX.f",
        "..5555..",
        ".55..55.",
        ".4....4.",
    ],
    [  # piernas juntas
        "..XXXX..",
        ".XXXXXX.",
        ".XffffX.",
        ".Xf0f0X.",
        "..ffff..",
        "..XXXX..",
        "..XXXX..",
        ".fXXXXf.",
        "..5555..",
        "...55...",
        "...44...",
    ],
]
SPR_W, SPR_H = 8, 11


# ---------------------------------------------------------------------------
# Simulacion de la carrera (se calcula entera antes de dibujar)
# ---------------------------------------------------------------------------
def simular(ganador, rnd):
    """Devuelve posiciones por fotograma, orden de llegada, caidas y saltos."""
    otros = [i for i in range(4) if i != ganador]
    rnd.shuffle(otros)
    orden = [ganador] + otros                 # orden de llegada
    llegada = {c: F_GANADOR + d for c, d in zip(orden, (0, 9, 21, 34))}
    caido = rnd.choice(otros)                 # alguien tropieza en la valla 2

    n = F_FIN - F_SALIDA
    t = np.arange(n)
    pos = np.zeros((4, F_FIN))
    for c in range(4):
        # velocidad con "rachas" para que haya adelantamientos
        v = np.ones(n)
        for _ in range(3):
            v += rnd.uniform(0.15, 0.35) * np.sin(
                t / rnd.uniform(18, 45) + rnd.uniform(0, 6.28))
        if c == ganador:                      # remontada final
            v *= np.linspace(0.8, 1.25, n)
        v = np.clip(v, 0.25, None)
        fin = llegada[c] - F_SALIDA
        v[fin:] *= np.exp(-np.arange(n - fin) / 10)   # frena tras la meta

        ventana = None
        if c == caido:                        # se queda en el suelo 26 fps
            for _ in range(6):
                acum = np.cumsum(v) * META / np.cumsum(v)[fin]
                tc = int(np.argmax(acum >= VALLAS[1] - 6))
                v2 = v.copy()
                v2[tc:tc + 26] = 0
                ventana = (tc + F_SALIDA, tc + 26 + F_SALIDA)
                acum = np.cumsum(v2) * META / np.cumsum(v2)[fin]
                if abs(np.argmax(acum >= VALLAS[1] - 6) - tc) <= 1:
                    break
            v = v2
        acum = np.cumsum(v)
        pos[c, F_SALIDA:] = acum * META / acum[fin]
        if c == caido:
            caida = ventana

    # Saltos: momento en que cada corredor llega a cada valla
    saltos = []
    for c in range(4):
        for h in VALLAS:
            if c == caido and h == VALLAS[1]:
                continue
            f = int(np.argmax(pos[c] >= h - 10))
            saltos.append(f)
    return pos, orden, llegada, caido, caida, sorted(saltos)


def altura_salto(p):
    """Altura del salto segun la distancia a la valla mas cercana."""
    for h in VALLAS:
        d = p - (h - 10)
        if 0 <= d <= 20:
            return int(9 * math.sin(math.pi * d / 20))
    return 0


# ---------------------------------------------------------------------------
# Audio chiptune
# ---------------------------------------------------------------------------
def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def onda(freq, dur, tipo="sq", vol=0.2, duty=0.5, hasta=None, decay=None):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq * (hasta / freq) ** (t / dur) if hasta else np.full(n, freq)
    fase = np.cumsum(f) / SR % 1.0
    if tipo == "sq":
        s = np.where(fase < duty, 1.0, -1.0)
    elif tipo == "tri":
        s = 2 * np.abs(2 * fase - 1) - 1
    else:  # seno
        s = np.sin(2 * np.pi * fase)
    env = np.ones(n)
    a, r = min(n, int(0.004 * SR)), min(n, int(0.02 * SR))
    env[:a] = np.linspace(0, 1, a)
    env[n - r:] *= np.linspace(1, 0, r)
    if decay:
        env *= np.exp(-t / decay)
    return s * env * vol


def ruido(dur, vol=0.2, decay=0.05, agudo=False, rnd=np.random.default_rng(8)):
    n = int(dur * SR)
    s = rnd.uniform(-1, 1, n)
    if agudo:
        s = np.diff(s, prepend=0) * 0.6
    return s * np.exp(-np.arange(n) / SR / decay) * vol


def bombo(vol=0.5):
    return onda(140, 0.22, "sin", vol, hasta=40, decay=0.08)


def caja(vol=0.3):
    s = ruido(0.15, vol, 0.04)
    tono = onda(190, 0.08, "tri", vol * 0.5, decay=0.03)
    s[:len(tono)] += tono
    return s


def hihat(vol=0.08):
    return ruido(0.05, vol, 0.012, agudo=True)


def generar_audio(sim, ruta):
    pos, orden, llegada, caido, caida, saltos = sim
    buf = np.zeros(int(F_FIN / FPS * SR) + SR)

    def poner(seg, sig):
        i = int(seg * SR)
        buf[i:i + len(sig)] += sig[:len(buf) - i]

    s_salida = F_SALIDA / FPS
    s_ganador = F_GANADOR / FPS

    # 1) Redoble de tambores de la intro (acelera y crece)
    t = 0.0
    while t < s_salida - 0.05:
        k = t / s_salida
        poner(t, caja(0.12 + 0.3 * k))
        t += 1 / (7 + 13 * k)
    # Cuenta regresiva: 3, 2, 1 (bombo + pitido) y YA! (agudo + platillo)
    for f in (90, 120, 150):
        poner(f / FPS, bombo(0.6))
        poner(f / FPS, onda(hz(72), 0.14, "sq", 0.18, 0.5))
    poner(s_salida, bombo(0.7))
    poner(s_salida, onda(hz(84), 0.4, "sq", 0.2, 0.5, decay=0.3))
    poner(s_salida, ruido(1.3, 0.25, 0.4, agudo=True))

    # 2) Musica de la carrera (150 bpm, original)
    corchea = 0.2
    acordes = [60, 57, 53, 55]                      # Do, Lam, Fa, Sol
    melodia = [
        [72, None, 76, 79, 76, None, 72, 74],
        [76, None, 72, 69, 72, None, 76, None],
        [77, None, 76, 74, 72, None, 69, 72],
        [74, None, 79, None, 77, 76, 74, 71],
    ]
    tension = s_ganador - 3.0                       # ultimo tramo
    paso, t = 0, s_salida + 0.4
    while t < s_ganador - 0.05:
        compas = (paso // 8) % 4
        tiempo = paso % 8
        raiz = acordes[compas] - 24
        final = t >= tension
        # bajo (triangular)
        poner(t, onda(hz(raiz + (12 if tiempo % 2 else 0)), 0.18, "tri", 0.25))
        # bateria
        if tiempo in (0, 4):
            poner(t, bombo(0.45))
        if tiempo in (2, 6):
            poner(t, caja(0.22))
        poner(t, hihat(0.07))
        if final:
            poner(t + corchea / 2, hihat(0.07))
        # melodia (cuadrada); en el tramo final sube una octava
        nota = melodia[compas][tiempo]
        if nota:
            poner(t, onda(hz(nota + (12 if final else 0)), 0.17, "sq",
                          0.1, 0.25))
        # arpegio de fondo
        arp = acordes[compas] + (0, 4 if compas % 2 == 0 else 3, 7, 12)[tiempo % 4]
        poner(t + 0.1, onda(hz(arp), 0.08, "sq", 0.04, 0.125))
        t += corchea
        paso += 1

    # 3) Publico de fondo (ruido suave) que estalla en la meta
    n = len(buf)
    publico = np.random.default_rng(3).uniform(-1, 1, n)
    publico = np.convolve(publico, np.ones(40) / 40, mode="same")
    tt = np.arange(n) / SR
    env = np.where((tt > s_salida) & (tt < s_ganador), 0.25, 0.0)
    env += np.where(tt >= s_ganador, 1.2 * np.exp(-(tt - s_ganador) / 2.5), 0)
    buf += publico * env

    # 4) Efectos: saltos y caida
    for f in saltos:
        poner(f / FPS, onda(320, 0.12, "sq", 0.07, 0.5, hasta=900))
    poner(caida[0] / FPS, onda(420, 0.3, "sq", 0.2, 0.5, hasta=70))
    poner(caida[0] / FPS, ruido(0.25, 0.25, 0.06))
    poner(caida[0] / FPS + 0.3, onda(hz(64), 0.15, "sq", 0.1, 0.5))  # "ouch"
    poner(caida[0] / FPS + 0.45, onda(hz(60), 0.3, "sq", 0.1, 0.5))
    for c in orden[1:]:                                  # resto llega
        poner(llegada[c] / FPS, onda(hz(79), 0.1, "sq", 0.08, 0.25))

    # 5) Fanfarria del ganador (original)
    t = s_ganador
    poner(t, ruido(1.6, 0.3, 0.5, agudo=True))
    poner(t, bombo(0.7))
    frases = [(67, 0.1), (72, 0.1), (76, 0.1), (79, 0.45),
              (76, 0.15), (79, 0.15), (84, 1.3)]
    for nota, dur in frases:
        poner(t, onda(hz(nota), dur, "sq", 0.16, 0.5))
        poner(t, onda(hz(nota - 5), dur, "sq", 0.07, 0.25))
        t += dur
    poner(t - 1.3, onda(hz(48), 1.3, "tri", 0.3))
    poner(t - 1.3, bombo(0.6))
    poner(t - 1.3, ruido(1.5, 0.25, 0.5, agudo=True))
    # redoble corto antes de la nota larga
    for k in range(6):
        poner(t - 1.6 + k * 0.05, caja(0.15))

    # 6) "ACERTASTE?" (pregunta: dos notas que suben) y cierre
    t = (F_GANADOR + 105) / FPS
    poner(t, onda(hz(72), 0.12, "sq", 0.14, 0.5))
    poner(t + 0.14, onda(hz(79), 0.3, "sq", 0.14, 0.5, decay=0.3))
    t = (F_FIN - 25) / FPS
    for nota in (60, 64, 67, 72):
        poner(t, onda(hz(nota), 0.8, "sq", 0.06, 0.25, decay=0.5))

    # Mezcla final
    buf = np.tanh(buf * 1.2)
    buf = buf / np.max(np.abs(buf)) * 0.9
    datos = (buf[:int(F_FIN / FPS * SR)] * 32767).astype(np.int16)
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(datos.tobytes())


# ---------------------------------------------------------------------------
# Animacion
# ---------------------------------------------------------------------------
class Carrera:
    def __init__(self, sim, salida, rnd):
        (self.pos, self.orden, self.llegada, self.caido, self.caida,
         _) = sim
        self.salida = salida
        self.f = 0
        self.rnd = rnd
        self.confeti = []

        pyxel.init(W, H, title="Cual ganara?", fps=FPS)
        self._cargar_sprites()
        self.paleta = np.array([((c >> 16) & 255, (c >> 8) & 255, c & 255)
                                for c in pyxel.colors], dtype=np.uint8)
        # Publico de la grada (cabeza + cuerpo de colores)
        r = random.Random(5)
        self.publico = [(x, y, r.choice([8, 9, 10, 11, 12, 14, 7]),
                         r.choice([15, 4, 15]))
                        for y in (50, 57, 64) for x in range(0, 2 * W, 4)]
        self.ffmpeg = None
        self._fuente = {}

    def _cargar_sprites(self):
        img = pyxel.images[0]
        for i, (_, _, color) in enumerate(CORREDORES):
            for k, frame in enumerate(SPRITE):
                for y, fila in enumerate(frame):
                    for x, ch in enumerate(fila):
                        c = 0 if ch == "." else (color if ch == "X"
                                                 else int(ch, 16))
                        img.pset(i * 10 + x, k * 12 + y, c)

    # ----------------------------- utilidades -----------------------------
    def texto(self, s, cx, y, col, escala=1, sombra=1):
        """Texto centrado; con escala > 1 se agranda usando el banco 1."""
        w = len(s) * 4
        if escala == 1:
            x = cx - w // 2
            if sombra is not None:
                pyxel.text(x + 1, y + 1, s, sombra)
            pyxel.text(x, y, s, col)
            return
        # Texto grande: cada pixel de la fuente se dibuja como un bloque
        if s not in self._fuente:
            img = pyxel.images[1]
            img.rect(0, 0, 256, 8, 0)
            img.text(0, 0, s, 7)
            self._fuente[s] = [(x, yy) for yy in range(6) for x in range(w)
                               if img.pget(x, yy)]
        x0 = cx - (w - 1) * escala // 2
        for dx, color in ((max(1, escala // 2), sombra), (0, col)):
            if color is None:
                continue
            for px, py in self._fuente[s]:
                pyxel.rect(x0 + px * escala + dx, y + py * escala + dx,
                           escala, escala, color)

    def camara(self):
        lider = self.pos[:, self.f].max()
        return max(0, min(lider - 66, META - 66))

    # ------------------------------- dibujo -------------------------------
    def draw(self):
        f = self.f
        cam = self.camara()
        pyxel.cls(6)

        # Nubes
        for i, (x, y) in enumerate(((10, 12), (60, 22), (95, 8))):
            xx = int((x - cam * 0.1 - f * 0.1) % (W + 30)) - 15
            pyxel.elli(xx, y, 16, 5, 7)

        # Grada con publico (salta mas cuando hay emocion)
        pyxel.rect(0, 44, W, 32, 5)
        emocion = f >= F_SALIDA and (f >= F_GANADOR - 60 or
                                     self.caida[0] <= f < self.caida[1])
        for i, (x, y, cuerpo, cara) in enumerate(self.publico):
            px = int((x - cam * 0.5) % (2 * W)) - 4
            if -4 < px < W:
                salto = -1 if (emocion and (f // 4 + i) % 3 == 0) else 0
                pyxel.rect(px, y + 2 + salto, 3, 3, cuerpo)
                pyxel.rect(px + 1, y + salto, 1, 2, cara)
        pyxel.rect(0, 73, W, 3, 13)

        # Pista: 4 carriles
        pyxel.rect(0, 76, W, 70, 9)
        for i in range(5):
            pyxel.line(0, 76 + 17 * i, W, 76 + 17 * i, 7)
        for xw in range(0, META + 100, 25):          # marcas en el suelo
            x = OFFSET + xw - cam
            if 0 <= x < W:
                for i in range(4):
                    pyxel.pset(x, 84 + 17 * i, 4)
        # Linea de salida y meta (cuadros)
        for xw, ancho in ((0, 2), (META, 4)):
            x = int(OFFSET + xw - cam)
            if -4 < x < W:
                for yy in range(76, 145, 2):
                    for dx in range(ancho):
                        pyxel.pset(x + dx, yy + dx % 2, 7 if dx % 2 == 0 else 0)
                        pyxel.pset(x + dx, yy + 1 - dx % 2, 0 if dx % 2 == 0 else 7)
        if -10 < OFFSET + META - cam < W:               # banderin de meta
            x = int(OFFSET + META - cam)
            pyxel.line(x, 62, x, 76, 13)
            pyxel.rect(x + 1, 62, 8, 5, 7)
            pyxel.text(x + 2, 62, "M", 0)

        # Vallas
        for i in range(4):
            base = 76 + 17 * i + 15
            for h in VALLAS:
                x = int(OFFSET + h - cam)
                if -4 < x < W:
                    tirada = (i == self.caido and h == VALLAS[1]
                              and f >= self.caida[0])
                    if tirada:
                        pyxel.line(x - 3, base, x + 3, base - 1, 7)
                        pyxel.pset(x, base - 1, 8)
                    else:
                        pyxel.line(x - 1, base, x - 1, base - 6, 13)
                        pyxel.line(x + 1, base, x + 1, base - 6, 13)
                        pyxel.line(x - 2, base - 6, x + 2, base - 6, 7)
                        pyxel.pset(x, base - 6, 8)

        # Corredores
        for i, (num, _, color) in enumerate(CORREDORES):
            p = self.pos[i, f]
            x = int(OFFSET + p - cam) - SPR_W // 2
            base = 76 + 17 * i + 15
            corriendo = F_SALIDA <= f and self.pos[i, min(f + 1, F_FIN - 1)] - p > 0.3
            en_suelo = self.caida[0] <= f < self.caida[1] and i == self.caido
            if f < F_SALIDA:                        # calentando en la salida
                y = base - SPR_H - (1 if (f // 8 + i) % 2 else 0)
                pyxel.blt(x, y, 0, i * 10, 0, SPR_W, SPR_H, 0)
            elif en_suelo:
                pyxel.blt(x, base - 9, 0, i * 10, 0, SPR_W, SPR_H, 0, rotate=90)
                if (f // 4) % 2 == 0:                # estrellitas de mareo
                    pyxel.pset(x + 2, base - 12, 10)
                    pyxel.pset(x + 7, base - 14, 10)
            else:
                cuadro = (f // 4) % 2 if corriendo else 1
                y = base - SPR_H - altura_salto(p)
                pyxel.blt(x, y, 0, i * 10, cuadro * 12, SPR_W, SPR_H, 0)
            pyxel.text(x + 2, base - SPR_H - 7 - (altura_salto(p) if f >= F_SALIDA else 0),
                       str(num), color)

        self.hud()
        self.cuenta_atras()
        self.final()
        self.grabar()
        self.f += 1
        if self.f >= F_FIN:
            self.cerrar()
            pyxel.quit()

    def hud(self):
        f = self.f
        if f < F_SALIDA:                               # titulo
            rebote = int(math.sin(f / 5) * 2)
            self.texto("CUAL", W // 2, 4 + rebote, 10, 2, 0)
            self.texto("GANARA?", W // 2, 21 + rebote, 10, 2, 0)
            if f > 30 and (f // 10) % 2 == 0:
                self.texto("APUESTA EN LOS COMENTARIOS", W // 2, 36, 7, sombra=0)
        elif f < F_GANADOR:                            # clasificacion en vivo
            self.texto("EN VIVO", W // 2, 4, 8 if (f // 8) % 2 else 7, sombra=0)
            ranking = sorted(range(4), key=lambda c: -self.pos[c, f])
            for k, c in enumerate(ranking):
                x = 10 + k * 24
                pyxel.rect(x, 12, 16, 13, CORREDORES[c][2])
                pyxel.rectb(x, 12, 16, 13, 0)
                self.texto(str(CORREDORES[c][0]), x + 8, 13, 0, 2, None)
                if k == 0:                         # corona para el lider
                    pyxel.tri(x + 4, 11, x + 12, 11, x + 8, 7, 10)
            # barra de progreso
            pyxel.rect(8, 30, W - 16, 3, 1)
            xm = 8 + W - 16
            pyxel.line(xm, 28, xm, 34, 7)
            for c in range(4):
                x = 8 + int((W - 16) * min(1, self.pos[c, f] / META))
                pyxel.rect(x - 1, 30, 3, 3, CORREDORES[c][2])

        # Leyenda inferior
        if f < F_GANADOR + 30:
            pyxel.rect(0, 146, W, H - 146, 3)
            for k, (num, nombre, color) in enumerate(CORREDORES):
                x = 4 + (k % 2) * 54
                y = 152 + (k // 2) * 9
                pyxel.rect(x, y, 5, 5, color)
                pyxel.text(x + 8, y, f"{num} {nombre}", 7)
            if (f // 12) % 2 == 0:
                self.texto("COMENTA TU NUMERO!", W // 2, 176, 10, sombra=0)

    def cuenta_atras(self):
        f = self.f
        for inicio, txt, col in ((90, "3", 7), (120, "2", 7), (150, "1", 7),
                                 (F_SALIDA, "YA!", 10)):
            if inicio <= f < inicio + (30 if txt != "YA!" else 25):
                k = f - inicio
                escala = (5 if k < 3 else 4) if txt != "YA!" else 4
                self.texto(txt, W // 2, 98, col, escala, 0)

    def final(self):
        f = self.f
        if f < F_GANADOR:
            return
        ganador = self.orden[0]
        num, nombre, color = CORREDORES[ganador]
        # confeti
        if f < F_GANADOR + 90:
            for _ in range(4):
                self.confeti.append([self.rnd.uniform(0, W), -2,
                                     self.rnd.uniform(-0.4, 0.4),
                                     self.rnd.uniform(0.8, 1.8),
                                     self.rnd.choice([8, 10, 11, 12, 14, 7])])
        for c in self.confeti:
            c[0] += c[2] + math.sin((f + c[1]) / 6) * 0.3
            c[1] += c[3]
            pyxel.pset(int(c[0]), int(c[1]), c[4])
        self.confeti = [c for c in self.confeti if c[1] < H]

        if f >= F_GANADOR + 30:                       # panel del ganador
            k = f - (F_GANADOR + 30)
            y0 = max(146, H - k * 6)
            pyxel.rect(0, y0, W, H - y0, 1)
            pyxel.line(0, y0, W, y0, color)
            pyxel.rect(0, 0, W, 44, 1)
            self.texto("GANADOR!", W // 2, 6, 10 if (f // 6) % 2 else 9, 2, 0)
            self.texto(f"#{num} {nombre}", W // 2, 28, color, sombra=0)
            rebote = abs(int(math.sin(f / 5) * 4))
            pyxel.blt(W // 2 - 4, 164 - rebote, 0, ganador * 10, 0,
                      SPR_W, SPR_H, 0, scale=2)
            # podio en miniatura
            for k2, c in enumerate(self.orden[1:]):
                pyxel.text(6 + k2 * 36, 186, f"{k2 + 2}.#{CORREDORES[c][0]}",
                           CORREDORES[c][2])
        if f >= F_GANADOR + 105:
            pyxel.rect(10, 96, W - 20, 26, 0)
            pyxel.rectb(10, 96, W - 20, 26, 10)
            self.texto("ACERTASTE?", W // 2, 100, 10, sombra=None)
            if (f // 8) % 2 == 0:
                self.texto("COMENTA ABAJO!", W // 2, 111, 7, sombra=None)

    # ------------------------------- video --------------------------------
    def grabar(self):
        if self.ffmpeg is None:
            return
        indices = np.frombuffer(pyxel.screen.data_ptr(), dtype=np.uint8,
                                count=W * H)
        self.ffmpeg.stdin.write(self.paleta[indices].tobytes())

    def cerrar(self):
        if self.ffmpeg:
            self.ffmpeg.stdin.close()
            self.ffmpeg.wait()
            print(f"Video guardado: {self.salida}.mp4")

    def run(self, audio):
        self.ffmpeg = subprocess.Popen([
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
            "-r", str(FPS), "-i", "-", "-i", audio,
            "-vf", "scale=1080:1920:flags=neighbor,format=yuv420p",
            "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", self.salida + ".mp4",
        ], stdin=subprocess.PIPE)
        pyxel.run(lambda: None, self.draw)


def main():
    p = argparse.ArgumentParser(description="Carrera 8 bits: Cual ganara?")
    p.add_argument("--ganador", type=int, choices=[1, 2, 3, 4],
                   help="numero del ganador (por defecto, al azar)")
    p.add_argument("--semilla", type=int, help="para repetir la misma carrera")
    p.add_argument("--salida", default="carrera_8bits")
    a = p.parse_args()

    semilla = a.semilla if a.semilla is not None else random.randrange(10**6)
    rnd = random.Random(semilla)
    ganador = (a.ganador - 1) if a.ganador else rnd.randrange(4)
    sim = simular(ganador, rnd)

    salida = os.path.abspath(a.salida)   # antes de pyxel.init
    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    generar_audio(sim, audio)
    print(f"Semilla {semilla} - gana el #{ganador + 1} "
          f"({CORREDORES[ganador][1]})")
    Carrera(sim, salida, rnd).run(audio)


if __name__ == "__main__":
    main()
