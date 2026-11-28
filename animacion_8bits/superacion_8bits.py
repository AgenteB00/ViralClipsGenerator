"""
"¿QUIEN AGUANTA MAS?" - video de superacion 8 bits (sin narracion).

ENOJO, DISCIPLINA, MOTIVACION y EGO empujan contra una bola de demolicion.
- ENOJO explota con fuerza... y se agota.
- EGO cede poco a poco... y pierde la corona.
- MOTIVACION empieza con todo... y se apaga.
- DISCIPLINA avanza paso a paso (al ritmo de la musica) y gana.

Final: "LA MOTIVACION TE HACE EMPEZAR. LA DISCIPLINA TE HACE LLEGAR."

Uso:
    python superacion_8bits.py [--salida nombre]
Sin pantalla:
    xvfb-run -a python superacion_8bits.py

Requiere pyxel, numpy y ffmpeg. Los personajes estan en personajes.py.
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

import personajes as P
from carrera_8bits import bombo, caja, hihat, hz, onda, ruido

W, H = 135, 240                     # x8 -> 1080x1920
FPS = 30
SR = 44100

# ----------------------------- linea de tiempo -----------------------------
T0 = 130                            # impacto de las bolas
CAE = {"ENOJO": T0 + 220, "EGO": T0 + 285, "MOTIVACION": T0 + 400}
F_FINAL = T0 + 500                  # pantalla completa de Disciplina
F_LANZA = F_FINAL + 70              # empujon final
F_ROMPE = F_LANZA + 12              # se rompe la cadena
F_BOOM = F_LANZA + 30               # la bola se estrella
F_VICTORIA = F_BOOM + 5
F_FRASE = F_VICTORIA + 70
F_CTA = F_FRASE + 110
F_FIN = F_CTA + 85
BEAT = 15                           # 120 bpm
PASO = 30                           # Disciplina da un paso cada 2 tiempos

# ----------------------------- escenario -----------------------------------
PW, PH = 66, 96
PANEL = {"ENOJO": (1, 38), "DISCIPLINA": (68, 38),
         "MOTIVACION": (1, 135), "EGO": (68, 135)}
ACENTO = {"ENOJO": 5, "DISCIPLINA": 14, "MOTIVACION": 7, "EGO": 19}
TAG = {"ENOJO": "PURA FURIA", "DISCIPLINA": "PASO A PASO",
       "MOTIVACION": "TODO ENERGIA", "EGO": "EL MEJOR (CREE)"}
SELLO = {"ENOJO": "SE AGOTO", "EGO": "SE QUEBRO", "MOTIVACION": "SE APAGO"}
SUELO = 86                          # y local del suelo en cada panel
CHAR_Y = SUELO - 33
PIVOTE = (50, 4)
R = 10                              # radio de la bola en paneles
L_CADENA = (CHAR_Y + 18) - PIVOTE[1]

# Guion de cada personaje: (fotograma relativo a T0, posicion -1..1)
GUION = {
    "ENOJO": [(0, 0), (40, .4), (100, .75), (130, .7), (160, .35),
              (190, -.2), (210, -.75), (220, -1)],
    "EGO": [(0, 0), (50, .12), (110, .05), (170, -.2), (230, -.5),
            (270, -.85), (285, -1)],
    "MOTIVACION": [(0, 0), (30, .5), (80, .62), (150, .5), (230, .25),
                   (300, -.05), (360, -.5), (390, -.85), (400, -1)],
    "DISCIPLINA": [(0, 0), (40, -.15), (100, -.22), (160, -.12), (220, 0),
                   (280, .15), (340, .3), (400, .45), (460, .62), (500, .72)],
}
ENERGIA = {
    "ENOJO": [(0, 100), (100, 100), (220, 0)],
    "EGO": [(0, 85), (150, 70), (285, 0)],
    "MOTIVACION": [(0, 100), (80, 92), (400, 0)],
    "DISCIPLINA": [(0, 72), (500, 72)],
}

FRASE = [("LA MOTIVACION", 7), ("TE HACE EMPEZAR.", 2),
         ("LA DISCIPLINA", 14), ("TE HACE LLEGAR.", 8)]


def tiempos_frase():
    """Fotograma en que aparece cada letra de la frase (efecto maquina)."""
    t, salida = F_FRASE + 8, []
    for i, (linea, _) in enumerate(FRASE):
        if i == 2:
            t += 14
        salida.append([t + 2 * k for k in range(len(linea))])
        t += 2 * len(linea) + 4
    return salida


def interp(puntos, n_total, desde=T0):
    xs = [desde + a for a, _ in puntos]
    ys = [b for _, b in puntos]
    return np.interp(np.arange(n_total), xs, ys)


# ===========================================================================
class Video:
    def __init__(self, salida):
        self.salida = os.path.abspath(salida)
        self.f = 0
        self.rnd = random.Random(7)
        self.part = []                       # particulas
        self._fuente = {}
        self.temblor = np.zeros(F_FIN + 40, dtype=int)
        self.pos = {}
        self.energia = {}
        for n in P.ORDEN:
            p = interp(GUION[n], F_FIN)
            if n == "DISCIPLINA":            # avanza a pasos, no de golpe
                q = p.copy()
                for f in range(T0, F_FIN):
                    k0 = T0 + ((f - T0) // PASO) * PASO
                    k1 = min(k0 + PASO, F_FIN - 1)
                    s = min(1.0, (f - k0) / 8)
                    s = s * s * (3 - 2 * s)
                    q[f] = p[k0] + (p[k1] - p[k0]) * s
                p = q
            else:
                p = np.convolve(np.pad(p, 4, mode="edge"),
                                np.ones(9) / 9, mode="valid")
            self.pos[n] = p
            self.energia[n] = interp(ENERGIA[n], F_FIN)
        for n, fc in CAE.items():
            self.temblor[fc:fc + 6] = 1
        self.temblor[T0:T0 + 8] = 2
        self.temblor[F_BOOM:F_BOOM + 18] = 3
        self.letras = tiempos_frase()

    # ------------------------------------------------------------- sprites
    def cargar_sprites(self):
        self.celdas = {}
        poses = ["frente", "victoria", "empuje_a", "empuje_b", "derrota"]
        k = 0
        for n in P.ORDEN:
            for pose in poses + (["derrota_sin"] if n == "EGO" else []):
                m = P.sprite(n, "derrota" if pose == "derrota_sin" else pose)
                if pose == "derrota_sin":    # sin la corona en el suelo
                    for y in range(30, 34):
                        for x in range(17, 30):
                            m[y][x] = 0
                u, v = (k % 8) * 32, (k // 8) * 36
                self._volcar(0, m, u, v)
                self.celdas[(n, pose)] = (0, u, v, len(m[0]), len(m))
                k += 1
        # Disciplina grande (x2) para el final
        grandes = [("DISCIPLINA", "empuje_a"), ("DISCIPLINA", "empuje_b"),
                   ("DISCIPLINA", "victoria")] + [(n, "frente") for n in P.ORDEN]
        for k, (n, pose) in enumerate(grandes):
            m = P.sprite(n, pose)
            m2 = [[c for c in fila for _ in (0, 1)] for fila in m for _ in (0, 1)]
            u, v = (k % 4) * 64, (k // 4) * 72
            self._volcar(1, m2, u, v)
            self.celdas[(n + "2", pose)] = (1, u, v, len(m2[0]), len(m2))

    @staticmethod
    def _volcar(banco, m, u, v):
        img = pyxel.images[banco]
        for y, fila in enumerate(m):
            for x, c in enumerate(fila):
                img.pset(u + x, v + y, c)

    def blt(self, clave, x, y):
        b, u, v, w, h = self.celdas[clave]
        pyxel.blt(int(x), int(y), b, u, v, w, h, 0)

    # --------------------------------------------------------------- texto
    def texto(self, s, cx, y, col, escala=1, sombra=1):
        w = len(s) * 4
        if escala == 1:
            x = cx - w // 2
            if sombra is not None:
                pyxel.text(x + 1, y + 1, s, sombra)
            pyxel.text(x, y, s, col)
            return
        if s not in self._fuente:
            img = pyxel.images[2]
            img.rect(0, 0, 256, 8, 0)
            img.text(0, 0, s, 2)
            self._fuente[s] = [(x, yy) for yy in range(6) for x in range(w)
                               if img.pget(x, yy)]
        x0 = cx - (w - 1) * escala // 2
        for dx, color in ((max(1, escala // 2), sombra), (0, col)):
            if color is None:
                continue
            for px, py in self._fuente[s]:
                pyxel.rect(x0 + px * escala + dx, y + py * escala + dx,
                           escala, escala, color)

    # ----------------------------------------------------------- particulas
    def emitir(self, x, y, n, colores, vx=(-1, 1), vy=(-1.5, -.3), g=.12,
               vida=(10, 25), caja=None):
        for _ in range(n):
            self.part.append([x, y, self.rnd.uniform(*vx), self.rnd.uniform(*vy),
                              self.rnd.choice(colores), self.rnd.randint(*vida),
                              g, caja])

    def dibujar_particulas(self):
        vivas = []
        for p in self.part:
            p[0] += p[2]
            p[1] += p[3]
            p[3] += p[6]
            p[5] -= 1
            caja = p[7]
            if p[5] > 0:
                vivas.append(p)
                if caja is None or (caja[0] <= p[0] < caja[0] + caja[2] and
                                    caja[1] <= p[1] < caja[1] + caja[3]):
                    pyxel.pset(int(p[0]), int(p[1]), p[4])
        self.part = vivas

    # ------------------------------------------------------------ escenario
    def fondo_panel(self, ox, oy, acento):
        bandas = [(0, 25), (22, 26), (44, 27), (64, 28)]
        for y0, c in bandas:
            pyxel.rect(ox, oy + y0, PW, PH - y0, c)
        pyxel.circ(ox + 14, oy + 62, 7, 8)                  # sol poniente
        for i, (x, w, h) in enumerate(((0, 10, 30), (11, 8, 22), (20, 12, 36),
                                       (34, 9, 18), (45, 13, 28), (59, 7, 20))):
            pyxel.rect(ox + x, oy + SUELO - h, w, h, 26 if i % 2 else 24)
            for wy in range(SUELO - h + 3, SUELO - 3, 5):
                for wx in range(x + 2, x + w - 1, 3):
                    if (wx * 3 + wy + i) % 4 == 0:
                        pyxel.pset(ox + wx, oy + wy, 8)
        pyxel.rect(ox, oy + SUELO, PW, PH - SUELO, 22)
        pyxel.line(ox, oy + SUELO, ox + PW - 1, oy + SUELO, 23)
        for k in range(0, PW, 5):
            pyxel.pset(ox + k + (k // 5) % 3, oy + SUELO + 3 + k % 4, 23)
        # brazo de la grua
        pyxel.rect(ox + 20, oy, PW - 20, 4, 8)
        for k in range(20, PW, 4):
            pyxel.line(ox + k, oy, ox + k + 3, oy + 3, 9)
        pyxel.rect(ox + PIVOTE[0] - 2, oy + PIVOTE[1] - 1, 5, 3, 4)
        pyxel.rectb(ox, oy, PW, PH, acento)

    def bola(self, cx, cy, r, piv):
        """Cadena desde el pivote + bola de demolicion con brillo."""
        px, py = piv
        tx, ty = cx, cy - r - 3
        n = max(1, int(math.hypot(tx - px, ty - py) / 2))
        for i in range(n + 1):
            x = px + (tx - px) * i / n
            y = py + (ty - py) * i / n
            pyxel.pset(int(x), int(y), 3 if i % 2 else 4)
            pyxel.pset(int(x) + 1, int(y), 1 if i % 2 else 30)
        pyxel.rect(cx - 2, cy - r - 3, 5, 4, 4)
        pyxel.rectb(cx - 2, cy - r - 3, 5, 4, 1)
        pyxel.circ(cx, cy, r, 1)
        pyxel.circ(cx, cy, r - 1, 24)
        pyxel.circ(cx - 1, cy - 1, r - 2, 4)
        pyxel.circ(cx - r // 3, cy - r // 3, max(1, r // 3), 30)
        pyxel.rect(cx - r // 2, cy - r // 2, 2, 2, 3)
        for a in range(0, 360, 60):                         # remaches
            rx = cx + int((r - 3) * math.cos(math.radians(a + 20)))
            ry = cy + int((r - 3) * math.sin(math.radians(a + 20)))
            pyxel.pset(rx, ry, 1)

    def pos_bola(self, cx):
        """Altura de la bola segun la cadena (circulo alrededor del pivote)."""
        dx = cx - PIVOTE[0]
        return PIVOTE[1] + math.sqrt(max(0, L_CADENA ** 2 - dx * dx))

    # -------------------------------------------------------------- paneles
    def panel(self, n):
        f = self.f
        ox, oy = PANEL[n]
        acento = ACENTO[n]
        self.fondo_panel(ox, oy, acento)
        pyxel.clip(ox + 1, oy + 1, PW - 2, PH - 2)
        p = self.pos[n][f]
        cae = CAE.get(n)
        caja = (ox + 1, oy + 1, PW - 2, PH - 2)
        jit = 1 if (f >= T0 and self.rnd.random() < .35
                    and (cae is None or f < cae)) else 0

        if f < T0 - 20:                          # presentacion de frente
            cx = 10
            if f >= 10 + 20 * P.ORDEN.index(n):
                salto = max(0, 6 - (f - 10 - 20 * P.ORDEN.index(n))) // 2
                self.blt((n, "frente"), ox + cx, oy + CHAR_Y - salto)
            bx = 200
        elif cae is not None and f >= cae:       # derrotado
            t = f - cae
            cx = -2 - min(t, 10) * .4
            clave = (n, "derrota")
            if n == "EGO" and t < 16:
                clave = (n, "derrota_sin")
            self.blt(clave, ox + cx, oy + CHAR_Y)
            if n == "EGO" and t < 16:            # la corona sale volando
                k = t / 16
                x = ox + cx + 24 + 2 * k
                y = oy + CHAR_Y + 8 + (31 - 8) * k - 18 * math.sin(math.pi * k)
                pyxel.rect(int(x) - 2, int(y), 5, 2, 8)
                pyxel.pset(int(x) - 2, int(y) - 1, 8)
                pyxel.pset(int(x) + 2, int(y) - 1, 8)
                pyxel.pset(int(x), int(y) - 1, 8)
            if n == "ENOJO" and f % 6 == 0:      # humo
                self.emitir(ox + cx + 18, oy + CHAR_Y + 14, 1, [3, 30, 4],
                            vx=(-.2, .2), vy=(-.7, -.3), g=-.005, vida=(20, 35),
                            caja=caja)
            x0 = -2 + 30 + R                     # balanceo de la bola
            amp = x0 - PIVOTE[0]
            bx = PIVOTE[0] + amp * math.cos(t / 9) * math.exp(-t / 50)
        else:                                    # empujando
            cx = 10 + p * 12 + jit
            antes = self.pos[n][max(0, f - 1)]
            avanza = p - antes > .002
            if n == "DISCIPLINA":
                cuadro = "empuje_b" if ((f - T0) // PASO) % 2 else "empuje_a"
            elif avanza:
                cuadro = "empuje_b" if (f // 6) % 2 else "empuje_a"
            else:
                cuadro = "empuje_a"
            if f < T0:                           # se prepara
                cuadro = "empuje_a"
                cx = 10
            self.blt((n, cuadro), ox + cx, oy + CHAR_Y)
            pies = (ox + cx + 6, oy + SUELO - 1)
            if f >= T0 and p - antes < -.004 and f % 3 == 0:   # resbala
                self.emitir(*pies, 2, [23, 22, 28], vx=(-.8, .2), caja=caja)
            if n == "DISCIPLINA" and f >= T0 and (f - T0) % PASO == 0:
                self.emitir(ox + cx + 16, oy + SUELO - 1, 4, [23, 28],
                            vx=(-.6, .6), caja=caja)
            self.efectos(n, ox + cx, oy + CHAR_Y, f, caja)
            bx = cx + 30 + R
            if f < T0:                           # la bola entra balanceandose
                if f < 95:
                    bx = 200
                else:
                    s = (f - 95) / (T0 - 95)
                    bx = 10 + 30 + R + (95 - 50) * (1 - s * s)
            if T0 - 20 <= f < T0:                # alerta
                if (f // 3) % 2 == 0:
                    pyxel.rect(ox + cx + 19, oy + CHAR_Y - 6, 3, 6, 5)
                    pyxel.rect(ox + cx + 19, oy + CHAR_Y + 1, 3, 2, 5)
        if bx < 150:
            by = self.pos_bola(bx)
            self.bola(ox + int(bx), oy + int(by), R,
                      (ox + PIVOTE[0], oy + PIVOTE[1]))
            if f == T0:
                self.emitir(ox + int(bx) - R, oy + int(by), 10, [2, 8, 3],
                            vx=(-1.5, 1.5), vy=(-1.5, 1.5), g=0, vida=(5, 10),
                            caja=caja)
        else:                                    # cadena saliendo del panel
            pyxel.line(ox + PIVOTE[0], oy + PIVOTE[1], ox + PW, oy + 30, 4)
        pyxel.clip()
        if cae is not None and f >= cae + 25:    # panel apagado
            pyxel.dither(.5)
            pyxel.rect(ox + 1, oy + 1, PW - 2, PH - 2, 25)
            pyxel.dither(1)

        # Interfaz del panel
        pyxel.rect(ox + 2, oy + 6, len(n) * 4 + 3, 8, 1)
        pyxel.text(ox + 4, oy + 7, n, acento if acento != 19 else 21)
        if f < T0:
            if f >= 10 + 20 * P.ORDEN.index(n):
                pyxel.text(ox + 4, oy + 16, TAG[n], 2)
        else:
            e = self.energia[n][f] if (cae is None or f < cae) else 0
            pyxel.rect(ox + 3, oy + 16, 32, 4, 1)
            col = 17 if e > 50 else (8 if e > 25 else 5)
            if e > 0:
                pyxel.rect(ox + 4, oy + 17, int(30 * e / 100), 2, col)
        if cae is not None and f >= cae + 5:     # sello de derrota
            crece = max(0, 4 - (f - cae - 5))      # aparece de golpe
            pyxel.rect(ox + 4 - crece, oy + 36 - crece, PW - 8 + 2 * crece,
                       16 + 2 * crece, 6)
            pyxel.rectb(ox + 4 - crece, oy + 36 - crece, PW - 8 + 2 * crece,
                        16 + 2 * crece, 5)
            self.texto(SELLO[n], ox + PW // 2, oy + 41, 2, 1, 1)
        if n == "DISCIPLINA" and T0 + 410 <= f < F_FINAL and (f // 6) % 2:
            pyxel.rectb(ox, oy, PW, PH, 8)
            pyxel.rectb(ox + 1, oy + 1, PW - 2, PH - 2, 8)

    def efectos(self, n, x, y, f, caja):
        """Detalles de personalidad mientras empujan."""
        if f < T0:
            return
        t = f - T0
        if n == "ENOJO":
            if f % 2 == 0:                       # llamas vivas
                self.emitir(x + 19 + self.rnd.randint(0, 8), y + 3, 1, [7, 8, 5],
                            vx=(-.5, .1), vy=(-1, -.4), g=0, vida=(3, 7),
                            caja=caja)
            if 40 < t < 190 and f % 4 == 0:      # vapor de rabia
                self.emitir(x + 22, y + 2, 2, [2, 3], vx=(-.6, .6),
                            vy=(-1.2, -.6), g=-.01, vida=(8, 16), caja=caja)
        elif n == "MOTIVACION":
            if t < 120 and f % 5 == 0:           # destellos
                self.emitir(x + self.rnd.randint(8, 28), y + self.rnd.randint(4, 30),
                            1, [8, 2], vx=(-.1, .1), vy=(-.3, 0), g=0,
                            vida=(4, 8), caja=caja)
            if t > 200 and f % 12 == 0:          # sudor
                self.emitir(x + 24, y + 9, 1, [16], vx=(-.3, .3), vy=(-.6, 0),
                            g=.15, vida=(10, 16), caja=caja)
        elif n == "EGO":
            if t > 150 and f % 14 == 0:
                self.emitir(x + 24, y + 9, 1, [16], vx=(-.3, .3), vy=(-.6, 0),
                            g=.15, vida=(10, 16), caja=caja)
        elif n == "DISCIPLINA":
            if f % 40 == 0:
                self.emitir(x + 24, y + 9, 1, [16], vx=(-.2, .2), vy=(-.5, 0),
                            g=.15, vida=(10, 16), caja=caja)

    # ------------------------------------------------------------- cabecera
    def cabecera(self):
        f = self.f
        pyxel.rect(0, 0, W, 37, 1)
        pyxel.line(0, 36, W, 36, 26)
        if f < T0:
            r = int(math.sin(f / 5) * 1.5)
            self.texto("QUIEN", W // 2, 3 + r, 2, 2, 25)
            self.texto("AGUANTA MAS?", W // 2, 19 + r, 8, 2, 25)
        else:
            self.texto("QUIEN AGUANTA MAS?", W // 2, 4, 3, sombra=None)
            en_pie = 4 - sum(1 for c in CAE.values() if f >= c)
            reciente = any(0 <= f - c < 20 for c in CAE.values())
            col = 5 if (reciente and (f // 3) % 2) else 2
            if T0 + 405 <= f:
                self.texto("SOLO QUEDA UNO", W // 2, 16, 8, sombra=None)
                self.texto("NO PARA. NUNCA.", W // 2, 26, 14, sombra=None)
            else:
                self.texto(f"EN PIE: {en_pie}/4", W // 2, 16, col, 2, 25)

    # --------------------------------------------------------------- final
    def final(self):
        f = self.f
        amanece = f >= F_VICTORIA
        k = min(1, (f - F_VICTORIA) / 30) if amanece else 0
        bandas = ([(0, 25), (60, 26), (120, 27), (165, 28)] if not amanece else
                  [(0, 26), (50, 27), (100, 28), (150, 8)])
        for y0, c in bandas:
            pyxel.rect(0, y0, W, H - y0, c)
        sol_y = 175 - int(40 * k)
        pyxel.circ(30, sol_y, 14 if amanece else 11, 8 if amanece else 7)
        if amanece:
            for a in range(12):
                ang = a * math.pi / 6 + f / 30
                pyxel.line(30 + int(18 * math.cos(ang)), sol_y + int(18 * math.sin(ang)),
                           30 + int(24 * math.cos(ang)), sol_y + int(24 * math.sin(ang)), 8)
        for i, (x, w, h) in enumerate(((0, 18, 70), (20, 14, 50), (36, 20, 85),
                                       (60, 14, 40), (77, 22, 65), (102, 12, 45),
                                       (116, 19, 75))):
            pyxel.rect(x, 205 - h, w, h, 26 if i % 2 else 24)
            for wy in range(205 - h + 4, 200, 6):
                for wx in range(x + 2, x + w - 2, 4):
                    if (wx * 5 + wy + i) % 3 == 0:
                        pyxel.rect(wx, wy, 2, 2, 8)
        pyxel.rect(0, 205, W, H - 205, 22)
        pyxel.line(0, 205, W, 205, 23)
        pyxel.rect(40, 0, W - 40, 7, 8)                      # grua
        for kx in range(40, W, 6):
            pyxel.line(kx, 0, kx + 5, 6, 9)
        piv = (100, 8)
        pyxel.rect(97, 6, 7, 4, 4)

        cy0 = 138
        if f < F_LANZA:                                      # ultimo esfuerzo
            s = (f - F_FINAL) / (F_LANZA - F_FINAL)
            paso = ((f - F_FINAL) // PASO) % 2
            cx = 2 + 14 * s + (1 if self.rnd.random() < .3 else 0)
            self.blt(("DISCIPLINA2", "empuje_b" if paso else "empuje_a"), cx, cy0)
            bx, by = cx + 80, cy0 + 37
            self.bola(int(bx), int(by), 20, piv)
            if (f - F_FINAL) % PASO == 0:
                self.emitir(cx + 30, 204, 6, [23, 28], vx=(-.8, .8))
            if f % 5 == 0:
                self.emitir(cx + 48, cy0 + 18, 1, [16], vx=(-.3, .3),
                            vy=(-.6, 0), g=.15, vida=(10, 16))
            self.texto("PASO A PASO...", W // 2, 30, 2, 2, 1)
        elif f < F_VICTORIA:                                 # lanza la bola
            t = f - F_LANZA
            cx = 16 + min(t, 4) * 3
            self.blt(("DISCIPLINA2", "empuje_b"), cx, cy0)
            L = math.hypot(96 - piv[0], cy0 + 37 - piv[1])
            th0 = math.asin((96 - piv[0]) / L)
            th = th0 + (1 - math.exp(-t / 6)) * 1.1
            if f < F_ROMPE:
                bx = piv[0] + L * math.sin(th)
                by = piv[1] + L * math.cos(th)
                self.bola(int(bx), int(by), 20, piv)
            else:                                            # cadena rota
                for i in range(10):
                    pyxel.pset(piv[0] + int(i * math.sin(f / 3) * .6),
                               piv[1] + i * 2, 3 if i % 2 else 4)
                if f < F_ROMPE + 6:
                    self.emitir(piv[0], piv[1] + 4, 6, [8, 2, 7], vx=(-2, 2),
                                vy=(-2, 1), vida=(5, 12))
            if f == F_LANZA:
                self.emitir(cx + 58, cy0 + 37, 14, [2, 8], vx=(-.5, 2.5),
                            vy=(-2, 2), g=0, vida=(6, 12))
            if f >= F_BOOM - 2:
                self.emitir(W - 5, 204, 25, [3, 30, 23, 28], vx=(-3, -.3),
                            vy=(-3.5, -.5), g=.08, vida=(20, 45))
            if F_LANZA <= f < F_LANZA + 20:
                self.texto("HAAA!", 40, 60, 8, 3, 1)
        else:                                                # victoria
            t = f - F_VICTORIA
            salto = int(abs(math.sin(t / 6)) * 6) if t < 60 else 0
            self.blt(("DISCIPLINA2", "victoria"), W // 2 - 24, cy0 - salto)
            if t < 70 and f % 2 == 0:
                for _ in range(3):
                    self.part.append([self.rnd.uniform(0, W), -2,
                                      self.rnd.uniform(-.4, .4),
                                      self.rnd.uniform(.8, 1.8),
                                      self.rnd.choice([5, 8, 14, 17, 21, 2]),
                                      140, 0, None])
            self.texto("DISCIPLINA", W // 2, 40, 14, 2, 1)
            self.texto("GANA!", W // 2, 60, 8, 4, 1)
            if F_BOOM <= f < F_BOOM + 40 and f % 3 == 0:
                self.emitir(W - 8, 204, 4, [3, 30, 28], vx=(-2, -.2),
                            vy=(-2, -.3), g=.05, vida=(20, 40))

    def frase(self):
        f = self.f
        pyxel.cls(25)
        for i in range(30):                                 # estrellas
            if (f // 8 + i) % 4:
                pyxel.pset((i * 37) % W, (i * 53) % 230, 3)
        self.blt(("MOTIVACION2", "frente"), W // 2 - 24, 4)
        self.blt(("DISCIPLINA2", "victoria"), W // 2 - 24, 118)
        ys = [76, 93, 190, 207]
        for (linea, col), y, tiempos in zip(FRASE, ys, self.letras):
            visibles = sum(1 for t in tiempos if f >= t)
            if visibles:
                txt = linea[:visibles]
                # alinear como si la linea estuviera completa
                w = len(linea) * 8
                x0 = (W - w) // 2 + len(txt) * 4
                self.texto(txt, x0, y, col, 2, 1)
        if f > self.letras[3][-1] + 10 and (f // 8) % 2:
            pyxel.rect(8, 222, W - 16, 2, 8)

    def cta(self):
        f = self.f
        pyxel.cls(25)
        self.texto("CON CUAL", W // 2, 5, 2, 2, 1)
        self.texto("TE IDENTIFICAS?", W // 2, 21, 8, 2, 1)
        for k, n in enumerate(P.ORDEN):
            x = 2 + (k % 2) * 67
            y = 39 + (k // 2) * 86
            r = int(abs(math.sin((f + k * 7) / 6)) * 2)
            pyxel.rectb(x, y, 64, 84, ACENTO[n])
            self.blt((n + "2", "frente"), x + 8, y + 3 - r)
            self.texto(f"{k + 1}. {n}", x + 32, y + 75,
                       ACENTO[n] if n != "EGO" else 21, sombra=0)
        if (f // 8) % 2 == 0:
            self.texto("COMENTA ABAJO!", W // 2, 214, 8, sombra=0)
        self.texto("SIGUEME PARA MAS", W // 2, 226, 3, sombra=None)

    # ---------------------------------------------------------------- draw
    def draw(self):
        f = self.f
        if f < F_FINAL:
            pyxel.cls(1)
            for n in P.ORDEN:
                self.panel(n)
            self.cabecera()
            self.dibujar_particulas()
            if f == F_FINAL - 1:
                self.part = []
        elif f < F_FRASE:
            if f == F_FINAL:
                self.part = []
            self.final()
            self.dibujar_particulas()
            if f < F_FINAL + 3:                              # destello
                pyxel.rect(0, 0, W, H, 2)
        elif f < F_CTA:
            if f == F_FRASE:
                self.part = []
            self.frase()
        else:
            self.cta()
        self.grabar()
        self.f += 1
        if self.f >= F_FIN:
            self.ffmpeg.stdin.close()
            self.ffmpeg.wait()
            print(f"Video guardado: {self.salida}.mp4")
            pyxel.quit()

    def grabar(self):
        idx = np.frombuffer(pyxel.screen.data_ptr(), dtype=np.uint8,
                            count=W * H).reshape(H, W)
        t = self.temblor[self.f]
        if t:
            idx = np.roll(idx, (self.rnd.randint(-t, t), self.rnd.randint(-t, t)),
                          axis=(0, 1))
        self.ffmpeg.stdin.write(self.rgb[idx].tobytes())

    # ================================================================ AUDIO
    def audio(self, ruta):
        n = int(F_FIN / FPS * SR) + SR
        izq, der = np.zeros(n), np.zeros(n)
        PAN = {"ENOJO": -.6, "MOTIVACION": -.6, "DISCIPLINA": .6, "EGO": .6}

        def poner(f, sig, p=0.0, seg=None):
            i = int((seg if seg is not None else f / FPS) * SR)
            if i >= n:
                return
            s = sig[:n - i]
            izq[i:i + len(s)] += s * (1 - p) * .7
            der[i:i + len(s)] += s * (1 + p) * .7

        def tom(vol=.5, f0=130):
            return onda(f0, .35, "sin", vol, hasta=f0 / 2.2, decay=.15)

        def metal(vol=.15):
            s = onda(1180, .25, "sq", vol, .3, decay=.06)
            s += onda(1710, .25, "sq", vol * .7, .3, decay=.05)
            return s

        def grito(f0, f1, dur, vol):
            s = onda(f0, dur, "sq", vol, .4, hasta=f1)
            s *= 1 + .5 * np.sin(np.arange(len(s)) / SR * 2 * np.pi * 28)
            return s

        # --- Gancho y presentacion
        poner(0, bombo(.8))
        poner(0, onda(55, 1.2, "sin", .5, decay=.5))
        for k in range(3):
            poner(0, onda(hz(57 + (0, 3, 7)[k]), .5, "sq", .07, .5, decay=.3))
        for k, nombre in enumerate(P.ORDEN):
            f = 10 + 20 * k
            poner(f, onda(hz((57, 60, 64, 69)[k]), .25, "sq", .14, .25, decay=.2),
                  PAN[nombre])
            poner(f, ruido(.15, .1, .05, agudo=True), PAN[nombre])
            poner(f, tom(.35, 110 + 15 * k), PAN[nombre])
        drone = onda(hz(33), 3.2, "tri", .18)
        poner(0, drone * np.minimum(1, np.arange(len(drone)) / SR))
        # --- Cadenas y entrada de las bolas
        for f in range(90, T0, 3):
            poner(f, onda(2000 + 300 * (f % 2), .03, "sq", .03 + .05 * (f - 90) / 40,
                          .5, decay=.01))
        whoosh = ruido(1.2, .25, 5)
        whoosh *= np.linspace(0, 1, len(whoosh)) ** 2
        poner(T0 - 36, whoosh)
        poner(T0 - 20, onda(hz(81), .1, "sq", .1))
        poner(T0 - 14, onda(hz(81), .1, "sq", .1))
        # --- Impacto
        poner(T0, bombo(1.0))
        poner(T0, ruido(.8, .5, .25))
        poner(T0, onda(48, 1.5, "sin", .7, decay=.6))
        poner(T0, metal(.2))

        # --- Musica de la lucha (La menor, epica, original)
        acordes = [57, 53, 60, 55]
        melodia = [[69, None, 72, None, 76, None, 74, 72],
                   [69, None, 72, None, 77, None, 76, 74],
                   [72, None, 76, None, 79, None, 77, 76],
                   [74, None, 71, None, 67, None, 71, 74]]
        ultimo = CAE["MOTIVACION"]
        for f in range(T0, F_FINAL, BEAT // 2):
            k = (f - T0) // (BEAT // 2)           # corchea
            compas = (k // 8) % 4
            tiempo = k % 8
            solo = f >= ultimo                     # solo queda Disciplina
            raiz = acordes[compas] - 24
            poner(f, onda(hz(raiz + (12 if tiempo % 2 else 0)), .22, "tri",
                          .22 if not solo else .16))
            if not solo:
                if tiempo in (0, 4):
                    poner(f, bombo(.4))
                if tiempo in (2, 6):
                    poner(f, caja(.18))
                poner(f, hihat(.05))
                nota = melodia[compas][tiempo]
                if nota and f >= T0 + 60:
                    poner(f, onda(hz(nota), .2, "sq", .07, .25))
                if tiempo == 7 and compas == 3:
                    poner(f, tom(.3, 150))
            elif tiempo in (0, 4):                 # latido
                poner(f, onda(55, .15, "sin", .35, hasta=40, decay=.08))
                poner(f + 4, onda(55, .12, "sin", .25, hasta=40, decay=.06))
        # Redoble antes del final
        t = (F_FINAL - 45) / FPS
        while t < F_FINAL / FPS:
            poner(0, caja(.08 + .25 * (t - (F_FINAL - 45) / FPS) / 1.5), seg=t)
            t += 1 / 18
        # Rumor de la bola contra todos
        m = int((F_FINAL - T0) / FPS * SR)
        rum = np.convolve(np.random.default_rng(1).uniform(-1, 1, m),
                          np.ones(60) / 60, mode="same") * .5
        poner(T0, rum)

        # --- Pasos de Disciplina (sincronizados con la musica)
        for f in range(T0 + PASO, F_FINAL, PASO):
            poner(f, tom(.22, 95), PAN["DISCIPLINA"])
            poner(f, ruido(.06, .06, .02), PAN["DISCIPLINA"])

        # --- Personalidades
        poner(T0 + 20, grito(210, 120, .6, .1), PAN["ENOJO"])        # rugido
        for f in range(T0 + 60, T0 + 190, 26):                       # vapor
            poner(f, ruido(.35, .08, .2, agudo=True), PAN["ENOJO"])
        poner(T0 + 12, onda(hz(76), .1, "sq", .1), PAN["MOTIVACION"])  # vamos!
        poner(T0 + 17, onda(hz(81), .2, "sq", .1), PAN["MOTIVACION"])
        for f in (T0 + 40, T0 + 75):                                 # destellos
            for i, nota in enumerate((88, 91, 96)):
                poner(f + i * 2, onda(hz(nota), .08, "sq", .04, .25, decay=.05),
                      PAN["MOTIVACION"])
        poner(T0 + 10, onda(hz(62), .12, "sq", .08), PAN["EGO"])     # "pff"
        poner(T0 + 14, onda(hz(58), .25, "sq", .08, decay=.2), PAN["EGO"])

        # --- Caidas
        for nombre, f in CAE.items():
            p = PAN[nombre]
            poner(f, bombo(.8), p)
            poner(f, ruido(.5, .35, .15), p)
            poner(f, metal(.08), p)
            for i, nota in enumerate((67, 66, 65, 64)):              # "wah wah"
                d = .22 if i < 3 else .6
                poner(f + 10 + i * 7, grito(hz(nota) / 2, hz(nota) / 2 * .97, d,
                                            .05), p)
            poner(f + 5, bombo(.4), p)                              # sello
            poner(f + 5, ruido(.1, .15, .03, agudo=True), p)
            if nombre == "EGO":                                     # corona
                poner(f + 16, onda(hz(96), .3, "sq", .06, .25, decay=.12), p)
                poner(f + 20, onda(hz(100), .3, "sq", .05, .25, decay=.12), p)
                poner(f + 24, onda(hz(96), .2, "sq", .03, .25, decay=.08), p)

        # --- Final a pantalla completa
        poner(F_FINAL, ruido(1.5, .3, .6, agudo=True))
        poner(F_FINAL, bombo(.8))
        for f in range(F_FINAL, F_LANZA, BEAT // 2):
            k = (f - F_FINAL) // (BEAT // 2)
            poner(f, onda(hz(45 + (12 if k % 2 else 0)), .2, "tri", .25))
            poner(f, hihat(.06))
            if k % 2 == 0:
                poner(f, bombo(.45))
            nota = (69, 72, 76, 81, 72, 76, 81, 84)[k % 8] + (12 if k >= 8 else 0)
            poner(f, onda(hz(nota), .15, "sq", .06 + .04 * k / 16, .25))
        for f in range(F_FINAL, F_LANZA, PASO):
            poner(f, tom(.35, 90))
        t = (F_LANZA - 30) / FPS
        while t < F_LANZA / FPS:
            poner(0, caja(.1 + .3 * (t - (F_LANZA - 30) / FPS)), seg=t)
            t += 1 / 22
        poner(F_LANZA, grito(150, 420, .5, .12))                     # HAAA
        poner(F_LANZA, ruido(.6, .3, .4))
        poner(F_LANZA, bombo(.9))
        poner(F_ROMPE, metal(.3))                                    # cadena
        poner(F_ROMPE, ruido(.3, .25, .08, agudo=True))
        poner(F_ROMPE + 2, onda(1400, .55, "sq", .06, .5, hasta=200))  # cae
        poner(F_BOOM, bombo(1.0))                                    # BOOM
        poner(F_BOOM, ruido(2.0, .6, .7))
        poner(F_BOOM, onda(40, 2.2, "sin", .8, decay=.9))

        # --- Victoria: fanfarria original (La mayor)
        t = F_VICTORIA / FPS + .15
        for nota, d in ((69, .12), (73, .12), (76, .12), (81, .5),
                        (78, .15), (81, .15), (85, 1.4)):
            poner(0, onda(hz(nota), d, "sq", .14, .5), seg=t)
            poner(0, onda(hz(nota - 4), d, "sq", .06, .25), seg=t)
            t += d
        poner(0, onda(hz(45), 1.4, "tri", .3), seg=t - 1.4)
        poner(0, bombo(.7), seg=t - 1.4)
        poner(0, ruido(1.8, .25, .6, agudo=True), seg=t - 1.4)
        for k in range(8):
            poner(0, caja(.12), seg=t - 1.8 + k * .05)

        # --- Frase: arpegio suave + teclas de maquina de escribir
        for f in range(F_FRASE, F_CTA, 8):
            k = (f - F_FRASE) // 8
            acorde = (57, 53, 60, 55)[(k // 8) % 4]
            nota = acorde + (12, 16, 19, 24, 19, 16, 12, 7)[k % 8]
            poner(f, onda(hz(nota), .3, "tri", .08, decay=.3))
        for tiempos in self.letras:
            for f in tiempos:
                poner(f, onda(2400, .015, "sq", .025))
        fin_frase = self.letras[3][-1]
        poner(fin_frase + 4, onda(hz(81), .6, "sq", .1, .25, decay=.4))
        poner(fin_frase + 4, onda(hz(69), .9, "tri", .2, decay=.6))

        # --- Llamada a comentar
        poner(F_CTA, onda(hz(72), .12, "sq", .12))
        poner(F_CTA + 5, onda(hz(79), .3, "sq", .12, decay=.3))
        for i, nota in enumerate((57, 61, 64, 69)):
            poner(F_FIN - 35, onda(hz(nota), 1.0, "sq", .05, .25, decay=.6),
                  -.6 + .4 * i)

        est = np.stack([izq, der], axis=1)
        est = np.tanh(est * 1.2)
        est = est / np.max(np.abs(est)) * .9
        est = est[:int(F_FIN / FPS * SR)]
        with wave.open(ruta, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((est * 32767).astype(np.int16).tobytes())

    # ---------------------------------------------------------------- run
    def run(self):
        audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
        self.audio(audio)
        pyxel.init(W, H, title="Quien aguanta mas", fps=FPS)
        pyxel.colors[:] = P.PALETA
        self.rgb = np.array([((c >> 16) & 255, (c >> 8) & 255, c & 255)
                             for c in P.PALETA], dtype=np.uint8)
        self.cargar_sprites()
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
    p = argparse.ArgumentParser(description="Video de superacion 8 bits")
    p.add_argument("--salida", default="quien_aguanta_mas")
    a = p.parse_args()
    Video(a.salida).run()


if __name__ == "__main__":
    main()
