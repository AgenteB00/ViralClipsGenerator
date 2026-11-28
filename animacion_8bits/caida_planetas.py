"""
"¿EN QUE PLANETA CAE MAS RAPIDO?" - video cientifico 8 bits.

La misma pelota cae desde la misma altura en 4 planetas a la vez.
La fisica es real y en TIEMPO REAL (sin camara lenta):

    altura(t) = h - 1/2 * g * t^2        tiempo de caida = raiz(2h / g)
    velocidad(t) = g * t                 velocidad final = raiz(2 g h)

El sonido sale de la fisica: el silbido sube de tono con la velocidad,
el golpe es mas fuerte cuanto mas rapido llega la pelota y cada planeta
suena en un lado distinto del estereo.

Uso:
    python caida_planetas.py
    python caida_planetas.py --planetas SOL,TIERRA,SATURNO,MERCURIO
    python caida_planetas.py --altura 100 --salida caida_100m

Planetas disponibles: MERCURIO VENUS TIERRA LUNA MARTE JUPITER SATURNO
URANO NEPTUNO PLUTON SOL
Sin pantalla: xvfb-run -a python caida_planetas.py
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

from carrera_8bits import bombo, caja, hz, onda, ruido

W, H = 108, 192
FPS = 30
SR = 44100

# nombre: (gravedad m/s2, cielo, suelo, planeta, detalle, es_gaseoso)
# Gravedad superficial (NASA). En los gaseosos se mide en las nubes.
PLANETAS = {
    "MERCURIO": (3.70, 0, 13, 13, 5, False),
    "VENUS":    (8.87, 9, 4, 15, 9, False),
    "TIERRA":   (9.81, 6, 11, 12, 11, False),
    "LUNA":     (1.62, 0, 13, 13, 5, False),
    "MARTE":    (3.71, 15, 9, 8, 9, False),
    "JUPITER":  (24.79, 4, 15, 15, 4, True),
    "SATURNO":  (10.44, 15, 10, 10, 15, True),
    "URANO":    (8.69, 6, 6, 6, 7, True),
    "NEPTUNO":  (11.15, 5, 12, 12, 5, True),
    "PLUTON":   (0.62, 0, 7, 7, 15, False),
    "SOL":      (274.0, 9, 10, 10, 9, True),
}

COL = W // 4               # ancho de cada columna
Y_SUELTA = 66              # centro de la pelota al soltarla
Y_SUELO = 160              # superficie
F_SALIDA = 180             # fotograma del "YA!"


class Video:
    def __init__(self, nombres, altura, salida):
        self.nombres = nombres
        self.h = altura
        self.datos = [PLANETAS[n] for n in nombres]
        self.g = [d[0] for d in self.datos]
        self.t_caida = [math.sqrt(2 * altura / g) for g in self.g]
        self.v_final = [math.sqrt(2 * g * altura) for g in self.g]
        self.f_llega = [F_SALIDA + round(t * FPS) for t in self.t_caida]
        self.orden = sorted(range(4), key=lambda i: self.t_caida[i])
        self.lugar = {c: k for k, c in enumerate(self.orden)}
        self.f_ultimo = max(self.f_llega)
        self.f_result = self.f_ultimo + 30
        self.f_dato = self.f_result + 100
        self.f_cta = self.f_dato + 120
        self.f_fin = self.f_cta + 75
        self.escala = (Y_SUELO - 2 - Y_SUELTA) / altura   # px por metro
        self.salida = os.path.abspath(salida)
        self.f = 0
        self.polvo = []
        self._fuente = {}
        r = random.Random(4)
        self.estrellas = [(r.randrange(COL), r.randrange(60, 156))
                          for _ in range(14)]

    # ------------------------------ fisica -------------------------------
    def estado(self, c, f):
        """Tiempo (s), altura en pantalla (px) y velocidad (m/s)."""
        if f >= self.f_llega[c]:
            t = self.t_caida[c]                     # tiempo exacto al llegar
        else:
            t = max(0.0, min((f - F_SALIDA) / FPS, self.t_caida[c]))
        caido = 0.5 * self.g[c] * t * t
        return t, Y_SUELTA + caido * self.escala, self.g[c] * t

    # ------------------------------- audio -------------------------------
    def audio(self, ruta):
        n = int(self.f_fin / FPS * SR) + SR
        izq, der = np.zeros(n), np.zeros(n)
        pan = [-0.7, -0.25, 0.25, 0.7]

        def poner(seg, sig, p=0.0):
            i = int(seg * SR)
            s = sig[:n - i]
            izq[i:i + len(s)] += s * (1 - p) / 2 * 1.4
            der[i:i + len(s)] += s * (1 + p) / 2 * 1.4

        # Intro espacial: arpegio misterioso (La menor) + pulso grave
        t, k = 0.0, 0
        arp = [57, 60, 64, 69, 64, 60]
        while t < 3.0:
            poner(t, onda(hz(arp[k % 6] + 12), 0.14, "tri", 0.16))
            if k % 4 == 0:
                poner(t, onda(hz(33), 0.5, "tri", 0.25, decay=0.3))
            t += 0.15
            k += 1
        # Redoble + cuenta regresiva
        t = 2.4
        while t < F_SALIDA / FPS - 0.05:
            poner(t, caja(0.08 + 0.2 * (t - 2.4) / 3.6))
            t += 1 / (8 + 10 * (t - 2.4) / 3.6)
        for f in (90, 120, 150):
            poner(f / FPS, bombo(0.5))
            poner(f / FPS, onda(hz(69), 0.14, "sq", 0.16))
        s0 = F_SALIDA / FPS
        poner(s0, onda(hz(81), 0.35, "sq", 0.18, decay=0.3))
        poner(s0, ruido(1.0, 0.2, 0.35, agudo=True))

        # Pulso de tension mientras caen (se detiene al caer la ultima)
        t = s0 + 0.25
        while t < self.f_ultimo / FPS - 0.1:
            poner(t, onda(hz(33), 0.12, "tri", 0.3))
            poner(t + 0.25, onda(hz(45), 0.1, "tri", 0.2))
            t += 0.5

        for c in range(4):
            tc, v = self.t_caida[c], self.v_final[c]
            # Silbido: la frecuencia sube con la velocidad (300 Hz + 25 Hz por m/s)
            m = int(tc * SR)
            tt = np.arange(m) / SR
            frec = 300 + 25 * np.minimum(self.g[c] * tt, 60)
            fase = np.cumsum(frec) / SR % 1
            silbido = (2 * np.abs(2 * fase - 1) - 1) * 0.07
            silbido *= np.minimum(1, tt / 0.05)
            poner(s0, silbido, pan[c])
            # Golpe: mas fuerte y grave cuanto mas rapido llega
            fuerza = min(1.0, 0.25 + v / 60)
            sl = self.f_llega[c] / FPS
            poner(sl, onda(160 - fuerza * 90, 0.35, "sin", 0.8 * fuerza,
                           hasta=35, decay=0.12), pan[c])
            poner(sl, ruido(0.3, 0.35 * fuerza, 0.08), pan[c])
            # Campanita con el puesto (1o mas agudo)
            nota = (84, 79, 76, 72)[self.lugar[c]]
            poner(sl + 0.12, onda(hz(nota), 0.25, "sq", 0.1, 0.25, decay=0.2),
                  pan[c])

        # Fanfarria corta al caer la primera
        t = self.f_llega[self.orden[0]] / FPS + 0.35
        for nota, d in ((72, 0.08), (76, 0.08), (79, 0.08), (84, 0.4)):
            poner(t, onda(hz(nota), d, "sq", 0.12, 0.5))
            t += d

        # Resultados: jingle brillante
        t = self.f_result / FPS
        for i, nota in enumerate((60, 64, 67, 72, 76, 79, 84)):
            poner(t + i * 0.07, onda(hz(nota), 0.12, "sq", 0.1, 0.25),
                  -0.5 + i / 6)
        poner(t + 0.5, onda(hz(48), 1.0, "tri", 0.25, decay=0.6))
        # Dato cientifico: arpegio suave de fondo
        t = self.f_dato / FPS
        k = 0
        while t < self.f_cta / FPS:
            nota = (60, 67, 64, 71, 62, 69, 65, 72)[k % 8]
            poner(t, onda(hz(nota + 12), 0.2, "tri", 0.09, decay=0.25),
                  math.sin(k / 2) * 0.5)
            t += 0.25
            k += 1
        # Llamada a comentar y cierre
        t = self.f_cta / FPS
        poner(t, onda(hz(72), 0.12, "sq", 0.13))
        poner(t + 0.14, onda(hz(79), 0.3, "sq", 0.13, decay=0.3))
        t = (self.f_fin - 25) / FPS
        for nota in (57, 60, 64, 69):
            poner(t, onda(hz(nota), 0.8, "sq", 0.05, 0.25, decay=0.5))

        est = np.stack([izq, der], axis=1)
        est = np.tanh(est * 1.1)
        est = est / np.max(np.abs(est)) * 0.9
        est = est[:int(self.f_fin / FPS * SR)]
        with wave.open(ruta, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((est * 32767).astype(np.int16).tobytes())

    # ------------------------------ dibujo -------------------------------
    def texto(self, s, cx, y, col, escala=1, sombra=1):
        w = len(s) * 4
        if escala == 1:
            x = cx - w // 2
            if sombra is not None:
                pyxel.text(x + 1, y + 1, s, sombra)
            pyxel.text(x, y, s, col)
            return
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

    def parrafo(self, s, y, col, ancho=26):
        lineas, linea = [], ""
        for palabra in s.split():
            if len(linea) + len(palabra) + 1 > ancho:
                lineas.append(linea)
                linea = palabra
            else:
                linea = (linea + " " + palabra).strip()
        lineas.append(linea)
        for i, l in enumerate(lineas):
            self.texto(l, W // 2, y + i * 8, col, sombra=None)
        return y + len(lineas) * 8

    def planeta(self, cx, cy, nombre):
        _, _, _, cuerpo, detalle, gas = PLANETAS[nombre]
        if nombre == "SATURNO":
            pyxel.elli(cx - 10, cy - 2, 21, 5, 15)
        pyxel.circ(cx, cy, 6, cuerpo)
        if gas:
            for dy in (-3, 0, 3):
                pyxel.line(cx - 5, cy + dy, cx + 5, cy + dy, detalle)
            if nombre == "JUPITER":
                pyxel.rect(cx + 1, cy + 1, 3, 2, 8)
        else:
            for dx, dy in ((-2, -2), (2, 1), (-1, 3)):
                pyxel.pset(cx + dx, cy + dy, detalle)
        if nombre == "SOL":
            for a in range(8):
                ang = a * math.pi / 4 + self.f / 20
                pyxel.pset(int(cx + 8 * math.cos(ang)),
                           int(cy + 8 * math.sin(ang)), 10)

    def columna(self, c):
        f = self.f
        nombre = self.nombres[c]
        g, cielo, suelo, _, detalle, gas = self.datos[c]
        x0 = c * COL
        cx = x0 + COL // 2
        pyxel.clip(x0, 0, COL, H)
        pyxel.rect(x0, 38, COL, Y_SUELO - 38, cielo)
        if cielo in (0, 5):
            for i, (sx, sy) in enumerate(self.estrellas):
                if (f // 10 + i) % 5:
                    pyxel.pset(x0 + (sx + c * 7) % COL, sy, 7)
        # regla de altura cada 10 m
        for m in range(0, int(self.h) + 1, 10):
            y = int(Y_SUELO - 2 - m * self.escala) + 2
            pyxel.line(x0, y, x0 + 2, y, 7 if cielo in (0, 4, 5) else 1)
        # suelo (rayas si es gaseoso)
        pyxel.rect(x0, Y_SUELO, COL, 6, suelo)
        if gas:
            for k in range(0, COL, 6):
                xx = x0 + (k + f // 3) % COL
                pyxel.line(xx, Y_SUELO + 2, xx + 3, Y_SUELO + 2, detalle)
        else:
            pyxel.line(x0, Y_SUELO, x0 + COL, Y_SUELO,
                       7 if suelo != 7 else 13)
        # pinza que suelta la pelota
        abierta = f >= F_SALIDA
        pyxel.rect(x0 + 6, Y_SUELTA - 7, COL - 12, 2, 13)
        for lado in (-1, 1):
            dx = 4 if abierta else 2
            pyxel.line(cx + lado * dx, Y_SUELTA - 5, cx + lado * (dx + 1),
                       Y_SUELTA - 2, 13)
        # pelota
        t, y, v = self.estado(c, f)
        pyxel.circ(cx, int(y), 2, 8)
        pyxel.pset(cx - 1, int(y) - 1, 7)
        if F_SALIDA <= f < self.f_llega[c] and v > 2:   # estela
            largo = min(10, int(v / 3))
            pyxel.line(cx, int(y) - 3, cx, int(y) - 3 - largo, 7)
        pyxel.clip()

        # planeta y nombre
        pyxel.rect(x0, 38, COL, 22, 0 if cielo != 0 else 1)
        self.planeta(cx, 51, nombre)
        self.texto(nombre, cx, 40 if nombre != "SATURNO" else 39, 7,
                   sombra=0)
        # panel inferior
        pyxel.rect(x0, Y_SUELO + 6, COL, H - Y_SUELO - 6, 1)
        pyxel.line(x0, Y_SUELO + 6, x0, H, 5)
        if f < F_SALIDA:
            self.texto(str(c + 1), cx, 169, 10, 2, 0)
            self.texto(f"G={g:.1f}", cx, 184, 6, sombra=None)
        else:
            col = 10 if f >= self.f_llega[c] else 7
            self.texto(f"{t:.2f}S", cx, 170, col, sombra=0)
            self.texto(f"{v:.0f}M/S", cx, 179, 6, sombra=None)
            self.texto(f"#{c + 1}", cx, 186, 13, sombra=None)
        # medalla al llegar
        if f >= self.f_llega[c]:
            puesto = self.lugar[c]
            color = (10, 7, 9, 13)[puesto]
            pyxel.circ(cx + 7, Y_SUELO - 9, 4, color)
            pyxel.text(cx + 6, Y_SUELO - 11, str(puesto + 1), 0)

    def draw(self):
        f = self.f
        # temblor al impactar (segun la velocidad)
        temblor = 0
        for c in range(4):
            if 0 <= f - self.f_llega[c] < 6 and self.v_final[c] > 20:
                temblor = 1 if f % 2 else -1
        pyxel.camera(0, temblor)
        pyxel.cls(1)
        for c in range(4):
            if f == self.f_llega[c]:
                cx = c * COL + COL // 2
                n = 4 + int(self.v_final[c] / 4)
                for _ in range(n):
                    self.polvo.append([cx, Y_SUELO - 1,
                                       random.uniform(-1.2, 1.2),
                                       random.uniform(-2.2, -0.5),
                                       self.datos[c][2], c])
            self.columna(c)
        for p in self.polvo:                         # polvo del impacto
            p[0] += p[2]
            p[1] += p[3]
            p[3] += 0.2
            x0 = p[5] * COL
            if x0 <= p[0] < x0 + COL and p[1] < Y_SUELO:
                pyxel.pset(int(p[0]), int(p[1]), p[4])
        self.polvo = [p for p in self.polvo if p[1] < Y_SUELO]
        pyxel.camera()

        self.cabecera()
        self.cuenta_atras()
        self.paneles()
        self.grabar()
        self.f += 1
        if self.f >= self.f_fin:
            self.ffmpeg.stdin.close()
            self.ffmpeg.wait()
            print(f"Video guardado: {self.salida}.mp4")
            pyxel.quit()

    def cabecera(self):
        f = self.f
        pyxel.rect(0, 0, W, 38, 1)
        if f < F_SALIDA:
            self.texto("EN QUE PLANETA", W // 2, 2, 7, sombra=0)
            rebote = int(math.sin(f / 5) * 1.5)
            self.texto("CAE MAS", W // 2, 10 + rebote, 10, 2, 0)
            self.texto("RAPIDO?", W // 2, 24 + rebote, 10, 2, 0)
        else:
            self.texto(f"CAIDA DESDE {self.h:g} M", W // 2, 4, 7, sombra=0)
            self.texto("MISMA PELOTA - SIN AIRE", W // 2, 13, 6, sombra=None)
            if (f // 10) % 2 == 0 or f >= self.f_ultimo:
                self.texto("TIEMPO REAL", W // 2, 25, 8, sombra=None)
            pyxel.circ(W // 2 - 26, 27, 1, 8 if (f // 10) % 2 == 0 else 1)

    def cuenta_atras(self):
        f = self.f
        if 30 < f < 90 and (f // 10) % 2 == 0:
            pyxel.rect(4, 96, W - 8, 11, 0)
            self.texto("COMENTA 1, 2, 3 O 4", W // 2, 99, 10, sombra=None)
        for inicio, txt in ((90, "3"), (120, "2"), (150, "1"),
                            (F_SALIDA, "YA!")):
            if inicio <= f < inicio + (30 if txt != "YA!" else 20):
                k = f - inicio
                esc = 4 if txt == "YA!" else (5 if k < 3 else 4)
                self.texto(txt, W // 2, 96, 7 if txt != "YA!" else 10, esc, 0)

    def paneles(self):
        f = self.f
        if f >= self.f_result:
            y0 = max(38, Y_SUELO - (f - self.f_result) * 8)
            pyxel.rect(2, y0, W - 4, Y_SUELO + 4 - y0, 0)
            pyxel.rectb(2, y0, W - 4, Y_SUELO + 4 - y0, 10)
            if y0 > 40:
                return
        if self.f_result <= f < self.f_dato:
            self.texto("RESULTADO", W // 2, 44, 10, 2, 1)
            for k, c in enumerate(self.orden):
                y = 64 + k * 23
                medalla = (10, 7, 9, 13)[k]
                pyxel.circ(12, y + 5, 5, medalla)
                pyxel.text(11, y + 3, str(k + 1), 0)
                self.planeta(28, y + 5, self.nombres[c])
                pyxel.text(38, y, self.nombres[c], 7)
                pyxel.text(38, y + 8, f"{self.t_caida[c]:.2f} S", 10)
                pyxel.text(70, y + 8, f"G {self.g[c]:g}", 6)
        elif self.f_dato <= f < self.f_cta:
            self.texto("POR QUE?", W // 2, 44, 10, 2, 1)
            y = self.parrafo("SIN AIRE TODO CAE IGUAL: "
                             "SOLO IMPORTA LA GRAVEDAD", 64, 7)
            pyxel.rect(14, y + 2, W - 28, 12, 1)
            self.texto("T = RAIZ(2H / G)", W // 2, y + 5, 10, sombra=None)
            rapido = self.orden[0]
            veces = self.g[rapido] / 9.81
            if self.nombres[rapido] != "TIERRA":
                y = self.parrafo(
                    f"EN {self.nombres[rapido]} PESARIAS {veces:.1f} "
                    "VECES LO QUE EN LA TIERRA", y + 20, 6)
            gaseosos = [n for n in self.nombres if PLANETAS[n][5]]
            if gaseosos:
                self.parrafo(f"*{gaseosos[0]} NO TIENE SUELO: SE MIDE "
                             "EN SUS NUBES", y + 6, 13)
        elif f >= self.f_cta:
            self.texto("ACERTASTE?", W // 2, 60, 10, 2, 1)
            self.parrafo("QUE PLANETA PONEMOS EN EL PROXIMO VIDEO?", 84, 7)
            if (f // 8) % 2 == 0:
                self.texto("COMENTA ABAJO!", W // 2, 118, 10, sombra=None)
            for k, c in enumerate(self.orden):
                self.planeta(20 + k * 23, 142, self.nombres[c])

    # ------------------------------ video --------------------------------
    def grabar(self):
        idx = np.frombuffer(pyxel.screen.data_ptr(), dtype=np.uint8,
                            count=W * H)
        self.ffmpeg.stdin.write(self.paleta[idx].tobytes())

    def run(self):
        audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
        self.audio(audio)
        pyxel.init(W, H, title="Caida planetas", fps=FPS)
        self.paleta = np.array([((c >> 16) & 255, (c >> 8) & 255, c & 255)
                                for c in pyxel.colors], dtype=np.uint8)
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
    p = argparse.ArgumentParser(description="En que planeta cae mas rapido?")
    p.add_argument("--planetas", default="TIERRA,LUNA,JUPITER,MARTE",
                   help="4 planetas separados por comas")
    p.add_argument("--altura", type=float, default=50, help="metros")
    p.add_argument("--salida", default="caida_planetas")
    a = p.parse_args()
    nombres = [n.strip().upper() for n in a.planetas.split(",")]
    if len(nombres) != 4 or any(n not in PLANETAS for n in nombres):
        p.error("elige 4 de: " + " ".join(PLANETAS))
    v = Video(nombres, a.altura, a.salida)
    for n, t, vf in zip(nombres, v.t_caida, v.v_final):
        print(f"{n:9s} g={PLANETAS[n][0]:6.2f}  t={t:5.2f} s  v={vf:5.1f} m/s")
    v.run()


if __name__ == "__main__":
    main()
