"""
"¿QUIEN AGUANTA MAS?" v2 - mas ritmo, primeros planos, porcentajes y frases.

Misma historia y personajes que superacion_8bits.py (gana DISCIPLINA), con
tecnicas de ritmo para redes:
  - accion desde el primer segundo y gancho a los 3 s (EGO cae primero)
  - cortes: vista 2x2 <-> primeros planos a pantalla completa
  - porcentaje de energia en pantalla
  - bocadillos cortos con una "voz" 8 bits distinta por personaje
  - giros: ENOJO agrieta la bola a punetazos... y aun asi se agota;
           MOTIVACION se despide con un "MANANA SIGO..."

Uso:
    python superacion_v2.py [--salida quien_aguanta_mas_v2]
Sin pantalla: xvfb-run -a python superacion_v2.py
"""

import argparse
import math
import os

import numpy as np
import pyxel

import personajes as P
import superacion_8bits as S
from carrera_8bits import bombo, caja, hihat, hz, onda, ruido

W, H, FPS, SR = S.W, S.H, S.FPS, S.SR
PW, PH = S.PW, S.PH

# ------------------------------------------------------------------ tiempos
# Se ajustan los tiempos del motor base (superacion_8bits) para esta version.
S.T0 = T0 = 20                                   # las bolas golpean
S.CAE = CAE = {"EGO": T0 + 75, "ENOJO": T0 + 390, "MOTIVACION": T0 + 600}
S.F_FINAL = F_FINAL = T0 + 650
S.F_LANZA = F_LANZA = F_FINAL + 70
S.F_ROMPE = F_ROMPE = F_LANZA + 12
S.F_BOOM = F_BOOM = F_LANZA + 30
S.F_VICTORIA = F_VICTORIA = F_BOOM + 5
S.F_FRASE = F_FRASE = F_VICTORIA + 70
S.F_CTA = F_CTA = F_FRASE + 110
S.F_FIN = F_FIN = F_CTA + 85
PASO = S.PASO
BEAT = S.BEAT

S.GUION = GUION = {
    "EGO": [(0, 0), (20, .1), (45, .05), (60, -.4), (70, -.85), (75, -1)],
    "ENOJO": [(0, 0), (60, .2), (150, .4), (230, .75), (300, .7), (340, .3),
              (370, -.3), (385, -.8), (390, -1)],
    "MOTIVACION": [(0, 0), (40, .45), (160, .55), (300, .4), (450, .2),
                   (540, -.1), (580, -.6), (595, -.9), (600, -1)],
    "DISCIPLINA": [(0, 0), (60, -.15), (150, -.2), (250, -.05), (350, .1),
                   (450, .3), (550, .5), (650, .72)],
}
S.ENERGIA = ENERGIA = {
    "EGO": [(0, 99), (45, 95), (75, 0)],
    "ENOJO": [(0, 100), (250, 100), (390, 0)],
    "MOTIVACION": [(0, 100), (160, 97), (600, 0)],
    "DISCIPLINA": [(0, 64), (650, 64)],          # constante: ese es el mensaje
}

# Primeros planos: (inicio, fin, personaje)
PLANOS = [(45, 118, "EGO"), (160, 215, "MOTIVACION"), (255, 335, "ENOJO"),
          (372, 432, "ENOJO"), (470, 530, "DISCIPLINA"),
          (565, 642, "MOTIVACION")]

# Frases: (fotograma, personaje, texto)
DIALOGOS = [
    (25, "EGO", "ESTO ES FACIL"),
    (68, "EGO", "ESPERA... QUE?"),
    (122, "ENOJO", "QUITATE!"),
    (138, "MOTIVACION", "VAMOS CON TODO!"),
    (170, "MOTIVACION", "HOY SI!!"),
    (222, "DISCIPLINA", "UN PASO MAS."),
    (262, "ENOJO", "NADIE ME GANA!"),
    (305, "ENOJO", "GRRRAAAH!"),
    (378, "ENOJO", "NO... PUEDO..."),
    (482, "DISCIPLINA", "OTRO MAS."),
    (578, "MOTIVACION", "MANANA SIGO..."),
    (652, "DISCIPLINA", "NO PARO."),
]
DUR_DIALOGO = 48
VOZ = {  # tono, forma de onda: cada personaje "habla" distinto
    "EGO": (190, "sq"), "ENOJO": (130, "sq"),
    "MOTIVACION": (520, "sq"), "DISCIPLINA": (260, "tri"),
}
GOLPES_ENOJO = list(range(T0 + 250, T0 + 330, 10))   # punetazos a la bola


def plano_en(f):
    for a, b, n in PLANOS:
        if a <= f < b:
            return n
    return None


def dialogo_en(f, nombre=None):
    activo = None
    for t, n, txt in DIALOGOS:
        if t <= f < t + DUR_DIALOGO and (nombre is None or n == nombre):
            activo = (t, n, txt)
    return activo


class VideoV2(S.Video):
    def __init__(self, salida):
        self.salida = os.path.abspath(salida)
        self.f = 0
        self.rnd = S.random.Random(11)
        self.part = []
        self._fuente = {}
        self.temblor = np.zeros(F_FIN + 40, dtype=int)
        self.pos, self.energia = {}, {}
        for n in P.ORDEN:
            p = S.interp(GUION[n], F_FIN, desde=T0)
            if n == "DISCIPLINA":                # avanza a pasos
                q = p.copy()
                for f in range(T0, F_FIN):
                    k0 = T0 + ((f - T0) // PASO) * PASO
                    k1 = min(k0 + PASO, F_FIN - 1)
                    s = min(1.0, (f - k0) / 8)
                    q[f] = p[k0] + (p[k1] - p[k0]) * s * s * (3 - 2 * s)
                p = q
            else:
                p = np.convolve(np.pad(p, 4, mode="edge"), np.ones(9) / 9,
                                mode="valid")
            self.pos[n] = p
            self.energia[n] = S.interp(ENERGIA[n], F_FIN, desde=T0)
        for fc in CAE.values():
            self.temblor[fc:fc + 6] = 1
        self.temblor[T0:T0 + 8] = 2
        for g in GOLPES_ENOJO:
            self.temblor[g:g + 2] = 1
        self.temblor[F_BOOM:F_BOOM + 18] = 3
        self.letras = S.tiempos_frase()
        self._mascaras = {}

    # ------------------------------------------------------------ bola rota
    def bola(self, cx, cy, r, piv, grieta=0):
        super().bola(cx, cy, r, piv)
        grietas = [((-2, -4), (1, -1)), ((1, -1), (-1, 3)), ((1, -1), (5, 0)),
                   ((-1, 3), (2, 6)), ((-2, -4), (-5, -3)), ((5, 0), (7, 3))]
        for (x0, y0), (x1, y1) in grietas[:grieta * 2]:
            pyxel.line(cx + x0, cy + y0, cx + x1, cy + y1, 1)

    # --------------------------------------------------------------- panel
    def panel(self, n):
        f = self.f
        ox, oy = S.PANEL[n]
        acento = S.ACENTO[n]
        self.fondo_panel(ox, oy, acento)
        pyxel.clip(ox + 1, oy + 1, PW - 2, PH - 2)
        p = self.pos[n][f]
        cae = CAE.get(n)
        caja_p = (ox + 1, oy + 1, PW - 2, PH - 2)
        golpe = n == "ENOJO" and any(0 <= f - g < 3 for g in GOLPES_ENOJO)
        jit = 1 if (f >= T0 and (cae is None or f < cae)
                    and (self.rnd.random() < .35 or golpe)) else 0
        grieta = 0
        if n == "ENOJO" and f >= GOLPES_ENOJO[0]:
            grieta = min(3, 1 + sum(1 for g in GOLPES_ENOJO if f >= g) // 3)

        if cae is not None and f >= cae:                   # derrotado
            t = f - cae
            cx = -2 - min(t, 10) * .4
            clave = (n, "derrota_sin") if (n == "EGO" and t < 16) else (n, "derrota")
            self.blt(clave, ox + cx, oy + S.CHAR_Y)
            if n == "EGO" and t < 16:                      # vuela la corona
                k = t / 16
                x = ox + cx + 24 + 2 * k
                y = oy + S.CHAR_Y + 8 + 23 * k - 18 * math.sin(math.pi * k)
                pyxel.rect(int(x) - 2, int(y), 5, 2, 8)
                for dx in (-2, 0, 2):
                    pyxel.pset(int(x) + dx, int(y) - 1, 8)
            if n == "ENOJO" and f % 6 == 0:
                self.emitir(ox + cx + 18, oy + S.CHAR_Y + 14, 1, [3, 30, 4],
                            vx=(-.2, .2), vy=(-.7, -.3), g=-.005,
                            vida=(20, 35), caja=caja_p)
            x0 = -2 + 30 + S.R
            bx = S.PIVOTE[0] + (x0 - S.PIVOTE[0]) * math.cos(t / 9) * math.exp(-t / 50)
        else:                                              # empujando
            cx = 10 + p * 12 + jit
            antes = self.pos[n][max(0, f - 1)]
            if n == "DISCIPLINA":
                cuadro = "empuje_b" if ((f - T0) // PASO) % 2 else "empuje_a"
            elif p - antes > .002 or golpe:
                cuadro = "empuje_b" if (f // 6) % 2 else "empuje_a"
            else:
                cuadro = "empuje_a"
            if f < T0:
                cx, cuadro = 10, "empuje_a"
            self.blt((n, cuadro), ox + cx, oy + S.CHAR_Y)
            if f >= T0 and p - antes < -.004 and f % 3 == 0:
                self.emitir(ox + cx + 6, oy + S.SUELO - 1, 2, [23, 22, 28],
                            vx=(-.8, .2), caja=caja_p)
            if n == "DISCIPLINA" and f >= T0 and (f - T0) % PASO == 0:
                self.emitir(ox + cx + 16, oy + S.SUELO - 1, 4, [23, 28],
                            vx=(-.6, .6), caja=caja_p)
            self.efectos(n, ox + cx, oy + S.CHAR_Y, f, caja_p)
            bx = cx + 30 + S.R
            if f < T0:                                     # entra la bola
                s = f / T0
                bx = 50 + 45 * (1 - s * s)
            if f < T0 and (f // 3) % 2 == 0:               # alerta "!"
                pyxel.rect(ox + cx + 19, oy + S.CHAR_Y - 6, 3, 6, 5)
                pyxel.rect(ox + cx + 19, oy + S.CHAR_Y + 1, 3, 2, 5)
            if golpe and any(f == g for g in GOLPES_ENOJO):  # chispas
                self.emitir(ox + bx - S.R, oy + S.CHAR_Y + 18, 8, [8, 2, 7],
                            vx=(-1.5, 1.5), vy=(-1.8, 1), g=.05, vida=(4, 9),
                            caja=caja_p)
        by = self.pos_bola(bx)
        self.bola(ox + int(bx), oy + int(by), S.R,
                  (ox + S.PIVOTE[0], oy + S.PIVOTE[1]), grieta)
        if f == T0:
            self.emitir(ox + int(bx) - S.R, oy + int(by), 10, [2, 8, 3],
                        vx=(-1.5, 1.5), vy=(-1.5, 1.5), g=0, vida=(5, 10),
                        caja=caja_p)
        pyxel.clip()
        if cae is not None and f >= cae + 25:
            pyxel.dither(.5)
            pyxel.rect(ox + 1, oy + 1, PW - 2, PH - 2, 25)
            pyxel.dither(1)

        # Interfaz: nombre, barra, porcentaje y bocadillo (en primer plano
        # los muestran la cabecera y el subtitulo, para no repetirlos)
        cerca = plano_en(f) == n
        e = self.energia[n][f] if (cae is None or f < cae) else 0
        if not cerca:
            self.interfaz(n, ox, oy, acento, e, f)
        self.sello_y_brillo(n, ox, oy, cae, f)

    def interfaz(self, n, ox, oy, acento, e, f):
        pyxel.rect(ox + 2, oy + 6, len(n) * 4 + 3, 8, 1)
        pyxel.text(ox + 4, oy + 7, n, acento if acento != 19 else 21)
        pyxel.rect(ox + 3, oy + 16, 32, 4, 1)
        col = 17 if e > 50 else (8 if e > 25 else 5)
        if e > 0:
            pyxel.rect(ox + 4, oy + 17, int(30 * e / 100), 2, col)
        pyxel.text(ox + 38, oy + 15, f"{e:.0f}%", col if e > 0 else 5)
        # Bocadillo
        d = dialogo_en(f, n)
        if d:
            t0, _, txt = d
            vis = txt[:max(1, f - t0 + 1)]
            w = len(txt) * 4 + 3
            bx0 = ox + 2
            pyxel.rect(bx0, oy + 24, w, 9, 2)
            pyxel.rectb(bx0, oy + 24, w, 9, 1)
            pyxel.tri(bx0 + 8, oy + 32, bx0 + 13, oy + 32, bx0 + 10, oy + 36, 2)
            pyxel.text(bx0 + 2, oy + 26, vis, 1)

    def sello_y_brillo(self, n, ox, oy, cae, f):
        if cae is not None and f >= cae + 5:
            crece = max(0, 4 - (f - cae - 5))
            pyxel.rect(ox + 4 - crece, oy + 40 - crece, PW - 8 + 2 * crece,
                       16 + 2 * crece, 6)
            pyxel.rectb(ox + 4 - crece, oy + 40 - crece, PW - 8 + 2 * crece,
                        16 + 2 * crece, 5)
            self.texto(S.SELLO[n], ox + PW // 2, oy + 45, 2, 1, 1)
        if n == "DISCIPLINA" and CAE["MOTIVACION"] <= f < F_FINAL and (f // 6) % 2:
            pyxel.rectb(ox, oy, PW, PH, 8)
            pyxel.rectb(ox + 1, oy + 1, PW - 2, PH - 2, 8)

    # ------------------------------------------------------------ cabecera
    def cabecera(self):
        f = self.f
        pyxel.rect(0, 0, W, 37, 1)
        pyxel.line(0, 36, W, 36, 26)
        en_pie = 4 - sum(1 for c in CAE.values() if f >= c)
        if f < 45:                                      # gancho
            r = int(math.sin(f / 4) * 1.5)
            self.texto("QUIEN", W // 2, 3 + r, 2, 2, 25)
            self.texto("AGUANTA MAS?", W // 2, 19 + r, 8, 2, 25)
        elif f >= CAE["MOTIVACION"]:
            self.texto("SOLO QUEDA UNO", W // 2, 6, 8, sombra=None)
            self.texto("EN PIE: 1/4", W // 2, 16, 14, 2, 25)
        else:
            self.texto("QUIEN AGUANTA MAS?", W // 2, 4, 3, sombra=None)
            reciente = any(0 <= f - c < 20 for c in CAE.values())
            col = 5 if (reciente and (f // 3) % 2) else 2
            self.texto(f"EN PIE: {en_pie}/4", W // 2, 16, col, 2, 25)

    # ---------------------------------------------------- texto en numpy
    def mascara(self, s):
        if s not in self._mascaras:
            img = pyxel.images[2]
            img.rect(0, 0, 256, 8, 0)
            img.text(0, 0, s, 2)
            self._mascaras[s] = [(x, y) for y in range(6)
                                 for x in range(len(s) * 4) if img.pget(x, y)]
        return self._mascaras[s]

    def texto_np(self, a, s, x, y, col, esc=1, sombra=None):
        for dx, c in (((esc, sombra), (0, col)) if sombra is not None
                      else ((0, col),)):
            for px, py in self.mascara(s):
                y0, x0 = y + py * esc + dx, x + px * esc + dx
                a[y0:y0 + esc, x0:x0 + esc] = c

    def primer_plano(self, idx, n):
        """Recorta el panel y lo amplia x2 a pantalla completa."""
        f = self.f
        ox, oy = S.PANEL[n]
        acento = S.ACENTO[n] if n != "EGO" else 21
        a = np.full((H, W), 1, dtype=np.uint8)
        a[24:216, 1:133] = idx[oy:oy + PH, ox:ox + PW].repeat(2, 0).repeat(2, 1)
        a[23, :] = acento
        a[216, :] = acento
        # cabecera: nombre + porcentaje grande
        cae = CAE.get(n)
        e = self.energia[n][f] if (cae is None or f < cae) else 0
        col = 17 if e > 50 else (8 if e > 25 else 5)
        self.texto_np(a, n, 3, 3, acento, 2, 25)
        pct = f"{e:.0f}%"
        self.texto_np(a, pct, W - len(pct) * 8 - 3, 3, col, 2, 25)
        a[18:21, 3:W - 3] = 24
        if e > 0:
            a[18:21, 3:3 + int((W - 6) * e / 100)] = col
        # subtitulo
        d = dialogo_en(f)
        if d:
            t0, quien, txt = d
            vis = txt[:max(1, f - t0 + 1)]
            ac = S.ACENTO[quien] if quien != "EGO" else 21
            self.texto_np(a, quien, 3, 219, ac)
            self.texto_np(a, vis, (W - len(txt) * 8) // 2, 226, 2, 2, 24)
        else:
            en_pie = 4 - sum(1 for c in CAE.values() if f >= c)
            self.texto_np(a, f"EN PIE: {en_pie}/4", W // 2 - 22, 226, 3)
        return a

    # ---------------------------------------------------------------- draw
    def draw(self):
        f = self.f
        compuesto = None
        if f < F_FINAL:
            pyxel.cls(1)
            for n in P.ORDEN:
                self.panel(n)
            self.cabecera()
            self.dibujar_particulas()
            n = plano_en(f)
            if n:
                idx = np.frombuffer(pyxel.screen.data_ptr(), dtype=np.uint8,
                                    count=W * H).reshape(H, W)
                compuesto = self.primer_plano(idx, n)
            if f == F_FINAL - 1:
                self.part = []
        elif f < F_FRASE:
            self.final()
            self.dibujar_particulas()
            if f < F_FINAL + 3:
                pyxel.rect(0, 0, W, H, 2)
        elif f < F_CTA:
            if f == F_FRASE:
                self.part = []
            self.frase()
        else:
            self.cta()
        self.grabar(compuesto)
        self.f += 1
        if self.f >= F_FIN:
            self.ffmpeg.stdin.close()
            self.ffmpeg.wait()
            print(f"Video guardado: {self.salida}.mp4")
            pyxel.quit()

    def grabar(self, compuesto=None):
        if compuesto is None:
            compuesto = np.frombuffer(pyxel.screen.data_ptr(), dtype=np.uint8,
                                      count=W * H).reshape(H, W)
        t = self.temblor[self.f]
        if t:
            compuesto = np.roll(compuesto, (self.rnd.randint(-t, t),
                                            self.rnd.randint(-t, t)), axis=(0, 1))
        self.ffmpeg.stdin.write(self.rgb[compuesto].tobytes())

    # =============================================================== AUDIO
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
            return (onda(1180, .25, "sq", vol, .3, decay=.06) +
                    onda(1710, .25, "sq", vol * .7, .3, decay=.05))

        def grito(f0, f1, dur, vol):
            s = onda(f0, dur, "sq", vol, .4, hasta=f1)
            return s * (1 + .5 * np.sin(np.arange(len(s)) / SR * 2 * np.pi * 28))

        def whoosh(vol=.12, dur=.25):
            s = ruido(dur, vol, 5, agudo=True)
            return s * np.sin(np.linspace(0, np.pi, len(s)))

        # Gancho: cadenas + entrada + impacto
        poner(0, bombo(.7))
        poner(0, onda(55, 1.0, "sin", .45, decay=.4))
        for f in range(0, T0, 2):
            poner(f, onda(2000 + 300 * (f % 4 == 0), .03, "sq", .06, .5, decay=.01))
        poner(T0 - 2, whoosh(.25, .3))
        poner(T0, bombo(1.0))
        poner(T0, ruido(.8, .5, .25))
        poner(T0, onda(48, 1.4, "sin", .7, decay=.6))
        poner(T0, metal(.2))

        # Musica constante (La menor, original), sin bajones
        acordes = [57, 53, 60, 55]
        melodia = [[69, None, 72, None, 76, None, 74, 72],
                   [69, None, 72, None, 77, None, 76, 74],
                   [72, None, 76, None, 79, None, 77, 76],
                   [74, None, 71, None, 67, None, 71, 74]]
        for f in range(T0, F_FINAL, BEAT // 2):
            k = (f - T0) // (BEAT // 2)
            compas, tiempo = (k // 8) % 4, k % 8
            raiz = acordes[compas] - 24
            poner(f, onda(hz(raiz + (12 if tiempo % 2 else 0)), .22, "tri", .22))
            if tiempo in (0, 4):
                poner(f, bombo(.42))
            if tiempo in (2, 6):
                poner(f, caja(.18))
            poner(f, hihat(.05))
            if f > CAE["ENOJO"]:
                poner(f + BEAT // 4, hihat(.04))
            nota = melodia[compas][tiempo]
            if nota and f >= T0 + 30:
                sube = 12 if f >= CAE["MOTIVACION"] else 0
                poner(f, onda(hz(nota + sube), .2, "sq", .065, .25))
            if tiempo == 7 and compas == 3:
                poner(f, tom(.3, 150))
        t = (F_FINAL - 45) / FPS
        while t < F_FINAL / FPS:
            poner(0, caja(.08 + .25 * (t - (F_FINAL - 45) / FPS) / 1.5), seg=t)
            t += 1 / 18
        m = int((F_FINAL - T0) / FPS * SR)
        rum = np.convolve(np.random.default_rng(1).uniform(-1, 1, m),
                          np.ones(60) / 60, mode="same") * .4
        poner(T0, rum)

        # Cortes de camara
        for a, b, _ in PLANOS:
            poner(a, whoosh(.1))
            poner(b, whoosh(.07))
        # Voces 8 bits (un pitido cada 2 letras, tono por personaje)
        for t0, quien, txt in DIALOGOS:
            base, forma = VOZ[quien]
            for i, ch in enumerate(txt):
                if ch != " " and i % 2 == 0:
                    vari = 1 + .12 * ((i * 7) % 5 - 2) / 2
                    poner(t0 + i, onda(base * vari, .045, forma, .06, .5,
                                       decay=.03), PAN[quien])
        # Pasos de Disciplina
        for f in range(T0 + PASO, F_FINAL, PASO):
            poner(f, tom(.22, 95), PAN["DISCIPLINA"])
            poner(f, ruido(.06, .06, .02), PAN["DISCIPLINA"])
        # Personalidades
        poner(T0 + 110, grito(210, 120, .5, .09), PAN["ENOJO"])
        for g in GOLPES_ENOJO:                           # punetazos
            poner(g, bombo(.5), PAN["ENOJO"])
            poner(g, metal(.1), PAN["ENOJO"])
        poner(GOLPES_ENOJO[3], ruido(.2, .2, .05, agudo=True), PAN["ENOJO"])
        poner(T0 + 290, grito(240, 110, .7, .1), PAN["ENOJO"])
        for f in range(T0 + 140, T0 + 360, 30):          # vapor
            poner(f, ruido(.35, .07, .2, agudo=True), PAN["ENOJO"])
        for f in (T0 + 125, T0 + 160):                   # destellos
            for i, nota in enumerate((88, 91, 96)):
                poner(f + i * 2, onda(hz(nota), .08, "sq", .04, .25, decay=.05),
                      PAN["MOTIVACION"])
        # Caidas
        for nombre, f in CAE.items():
            p = PAN[nombre]
            poner(f, bombo(.85), p)
            poner(f, ruido(.5, .35, .15), p)
            poner(f, metal(.08), p)
            for i, nota in enumerate((67, 66, 65, 64)):
                d = .2 if i < 3 else .55
                poner(f + 10 + i * 6, grito(hz(nota) / 2, hz(nota) / 2 * .97, d,
                                            .045), p)
            poner(f + 5, bombo(.4), p)
            poner(f + 5, ruido(.1, .15, .03, agudo=True), p)
            if nombre == "EGO":
                for k, nota in enumerate((96, 100, 96)):
                    poner(f + 16 + k * 4, onda(hz(nota), .25, "sq",
                                               .06 - k * .015, .25, decay=.1), p)

        # Final (igual que la v1)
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
        poner(F_LANZA, grito(150, 420, .5, .12))
        poner(F_LANZA, ruido(.6, .3, .4))
        poner(F_LANZA, bombo(.9))
        poner(F_ROMPE, metal(.3))
        poner(F_ROMPE, ruido(.3, .25, .08, agudo=True))
        poner(F_ROMPE + 2, onda(1400, .55, "sq", .06, .5, hasta=200))
        poner(F_BOOM, bombo(1.0))
        poner(F_BOOM, ruido(2.0, .6, .7))
        poner(F_BOOM, onda(40, 2.2, "sin", .8, decay=.9))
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
        for f in range(F_FRASE, F_CTA, 8):
            k = (f - F_FRASE) // 8
            acorde = (57, 53, 60, 55)[(k // 8) % 4]
            nota = acorde + (12, 16, 19, 24, 19, 16, 12, 7)[k % 8]
            poner(f, onda(hz(nota), .3, "tri", .08, decay=.3))
            if k % 2 == 0:
                poner(f, onda(hz(acorde - 12), .5, "tri", .12, decay=.4))
        for tiempos in self.letras:
            for f in tiempos:
                poner(f, onda(2400, .015, "sq", .025))
        fin_frase = self.letras[3][-1]
        poner(fin_frase + 4, onda(hz(81), .6, "sq", .1, .25, decay=.4))
        poner(fin_frase + 4, onda(hz(69), .9, "tri", .2, decay=.6))
        poner(F_CTA, onda(hz(72), .12, "sq", .12))
        poner(F_CTA + 5, onda(hz(79), .3, "sq", .12, decay=.3))
        for i, nota in enumerate((57, 61, 64, 69)):
            poner(F_FIN - 35, onda(hz(nota), 1.0, "sq", .05, .25, decay=.6),
                  -.6 + .4 * i)

        est = np.stack([izq, der], axis=1)
        est = np.tanh(est * 1.2)
        est = est / np.max(np.abs(est)) * .8
        est = est[:int(F_FIN / FPS * SR)]
        with S.wave.open(ruta, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((est * 32767).astype(np.int16).tobytes())


def main():
    p = argparse.ArgumentParser(description="Quien aguanta mas? v2")
    p.add_argument("--salida", default="quien_aguanta_mas_v2")
    VideoV2(p.parse_args().salida).run()


if __name__ == "__main__":
    main()
