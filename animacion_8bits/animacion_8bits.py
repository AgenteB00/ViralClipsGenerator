"""
Generador de animaciones 8 bits con Pyxel (https://github.com/kitao/pyxel).

Crea una escena retro vertical (9:16, ideal para Reels/TikTok/Shorts) y la
exporta como GIF y MP4.

Uso:
    python animacion_8bits.py                       # abre ventana y graba
    python animacion_8bits.py --texto "HOLA MUNDO"  # texto personalizado
    python animacion_8bits.py --segundos 6 --salida mi_clip

Sin pantalla (servidor / nube):
    xvfb-run -a python animacion_8bits.py

Para hacer tu propia animación, edita SPRITES (dibujos en texto) y las
funciones update()/draw().
"""

import argparse
import math
import os
import random
import shutil
import subprocess

import pyxel

# Resolución "8 bits" vertical; se escala x10 -> 1080x1920 en el MP4
W, H = 108, 192
FPS = 30

# Sprites dibujados con caracteres: cada carácter es un color de la paleta
# de Pyxel (0-f en hexadecimal). "." = transparente.
SPRITES = {
    "correr1": [
        "...bbbb.",
        "..bbbbbbbb",
        "..444ff4..",
        ".4f4fff4ff",
        ".44ffff44.",
        "...ffffff.",
        "..bb9bb...",
        ".bbb9bb9bb",
        "ffb9999bff",
        "fff9999.ff",
        "..999999..",
        ".999..999.",
        "444....444",
    ],
    "correr2": [
        "...bbbb.",
        "..bbbbbbbb",
        "..444ff4..",
        ".4f4fff4ff",
        ".44ffff44.",
        "...ffffff.",
        "...b9bb...",
        "..bb99bb..",
        "..b99f99..",
        "...9999...",
        "...9999...",
        "....99....",
        "....444...",
    ],
}

TRANSPARENTE = 0


def cargar_sprites():
    """Copia los sprites de texto al banco de imágenes 0 de Pyxel."""
    posiciones = {}
    x = 0
    for nombre, filas in SPRITES.items():
        ancho = max(len(f) for f in filas)
        for y, fila in enumerate(filas):
            for dx, c in enumerate(fila.ljust(ancho, ".")):
                color = TRANSPARENTE if c == "." else int(c, 16)
                pyxel.images[0].pset(x + dx, y, color)
        posiciones[nombre] = (x, ancho, len(filas))
        x += ancho + 1
    return posiciones


class Escena:
    def __init__(self, texto, segundos, salida):
        self.texto = texto.upper()
        self.total = segundos * FPS
        # Ruta absoluta ANTES de pyxel.init (Pyxel cambia el directorio actual)
        self.salida = os.path.abspath(salida)
        self.f = 0
        random.seed(8)
        self.estrellas = [(random.randrange(W), random.randrange(H // 2),
                           random.randrange(60)) for _ in range(40)]
        self.edificios = self._ciudad(semilla=1, alto=(30, 60))
        self.edificios_cerca = self._ciudad(semilla=2, alto=(15, 35))

        pyxel.init(W, H, title="Animación 8 bits", fps=FPS,
                   capture_scale=4, capture_sec=segundos + 1)
        self.sprites = cargar_sprites()
        # Sonido: un pequeño arpegio chiptune
        pyxel.sounds[0].set("c3e3g3c4", "p", "6", "n", 10)

    def _ciudad(self, semilla, alto):
        rnd = random.Random(semilla)
        x, lista = 0, []
        while x < W * 2:
            ancho = rnd.randint(8, 18)
            lista.append((x, ancho, rnd.randint(*alto)))
            x += ancho + rnd.randint(0, 3)
        return lista

    # ---------------- lógica ----------------
    def update(self):
        self.f += 1
        if self.f % (FPS * 2) == 1:
            pyxel.play(0, 0)
        if self.f == self.total:
            self._exportar()
            pyxel.quit()

    # ---------------- dibujo ----------------
    def draw(self):
        f = self.f
        pyxel.cls(1)  # azul oscuro

        # Degradado del cielo con bandas (típico 8 bits)
        for i, c in enumerate([1, 2, 2, 8]):
            pyxel.rect(0, 90 + i * 12, W, 12, c)

        # Estrellas que parpadean
        for x, y, fase in self.estrellas:
            if (f + fase) % 40 < 30:
                pyxel.pset(x, y, 7 if fase % 3 else 10)

        # Luna
        pyxel.circ(80, 30, 10, 10)
        pyxel.circ(84, 27, 9, 1)

        # Ciudad con parallax (dos capas)
        self._dibujar_ciudad(self.edificios, f * 0.3, 140, 5, ventanas=True)
        self._dibujar_ciudad(self.edificios_cerca, f * 0.8, 150, 0)

        # Suelo
        pyxel.rect(0, 150, W, H - 150, 3)
        for x in range(-8, W + 8, 8):
            pyxel.rect(x - int(f * 1.5) % 8, 150, 4, 2, 11)
        pyxel.rect(0, 152, W, 1, 0)

        # Personaje corriendo con salto periódico
        nombre = "correr1" if (f // 5) % 2 == 0 else "correr2"
        u, ancho, alto = self.sprites[nombre]
        salto = max(0, math.sin(f / 12) * 18)
        pyxel.blt(30, 150 - alto - int(salto), 0, u, 0, ancho, alto,
                  TRANSPARENTE)

        # Título que rebota
        self._texto_centrado(self.texto, 60 + int(math.sin(f / 6) * 3))
        if (f // 15) % 2 == 0:
            self._texto_centrado("PRESS START", 172, color=7)

    def _dibujar_ciudad(self, edificios, desplazamiento, base, color,
                        ventanas=False):
        ciclo = W * 2
        for x, ancho, alto in edificios:
            px = int((x - desplazamiento) % ciclo) - 20
            pyxel.rect(px, base - alto, ancho, alto, color)
            if ventanas:
                for wy in range(base - alto + 3, base - 3, 5):
                    for wx in range(px + 2, px + ancho - 2, 4):
                        if (wx * 7 + wy * 3) % 5:
                            pyxel.pset(wx, wy, 10)

    def _texto_centrado(self, texto, y, color=None):
        lineas = texto.split("\\n") if "\\n" in texto else [texto]
        for i, linea in enumerate(lineas):
            x = (W - len(linea) * 4) // 2
            yy = y + i * 8
            pyxel.text(x + 1, yy + 1, linea, 0)  # sombra
            pyxel.text(x, yy, linea,
                       color if color is not None else 8 + (self.f // 4) % 4)

    # ---------------- exportar ----------------
    def _exportar(self):
        gif = os.path.abspath(self.salida + ".gif")
        pyxel.screencast(gif)
        print(f"GIF guardado: {gif}")
        if shutil.which("ffmpeg"):
            mp4 = os.path.abspath(self.salida + ".mp4")
            subprocess.run([
                "ffmpeg", "-y", "-loglevel", "error", "-i", gif,
                "-vf", "scale=1080:1920:flags=neighbor,format=yuv420p",
                "-r", str(FPS), "-movflags", "+faststart", mp4,
            ], check=False)
            if os.path.exists(mp4):
                print(f"MP4 guardado: {mp4}")
        else:
            print("Instala ffmpeg para obtener también el MP4.")

    def run(self):
        pyxel.run(self.update, self.draw)


def main():
    p = argparse.ArgumentParser(description="Animación 8 bits con Pyxel")
    p.add_argument("--texto", default="VIRAL CLIPS")
    p.add_argument("--segundos", type=int, default=5)
    p.add_argument("--salida", default="animacion_8bits")
    a = p.parse_args()
    Escena(a.texto, a.segundos, a.salida).run()


if __name__ == "__main__":
    main()
