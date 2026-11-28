"""
Video de motivacion minimalista: tipografia animada palabra por palabra +
iconos blancos sobre negro. Sin voz: musica y efectos sincronizados.
Cada palabra aparece en el pulso de la musica (90 bpm).

Uso:
    python motivacion_minimal.py                 # calcula los dias que quedan
    python motivacion_minimal.py --dias 30
    python motivacion_minimal.py --fotograma 300 # solo un fotograma (PNG)
Requiere: pycairo, numpy, ffmpeg.
"""

import argparse
import datetime
import math
import os
import subprocess
import tempfile
import wave

import cairo
import numpy as np

from carrera_8bits import bombo, hihat, hz, onda, ruido

W, H, FPS, SR = 1080, 1920, 30, 44100
OCHO = 10                       # una corchea a 90 bpm = 10 fotogramas
BLANCO = (0.96, 0.96, 0.96)


def suave(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def escenas(dias):
    # (inicio, duracion, texto, icono)
    return [
        (0, 80, "PARA UN SEGUNDO.", "pausa"),
        (80, 130, f"QUEDAN {dias} DÍAS PARA QUE TERMINE EL AÑO.", "calendario"),
        (210, 120, "¿QUÉ HICISTE DISTINTO ESTE AÑO?", "iguales"),
        (330, 110, "SIEMPRE DICES: «MAÑANA EMPIEZO».", "manana"),
        (440, 100, "PERO MAÑANA NUNCA LLEGA.", "persecucion"),
        (540, 80, "NO NECESITAS MOTIVACIÓN.", "bateria"),
        (620, 100, "NECESITAS EMPEZAR. HOY.", "escalera"),
        (720, 130, "UN PASO. TODOS LOS DÍAS.", "subida"),
        (850, 90, "GUÁRDALO PARA CUANDO LO NECESITES.", "guardar"),
    ]


def hablado(dias):
    """Lo que dice la voz en cada escena (mismo orden que escenas())."""
    return ["Para un segundo.",
            f"Quedan {dias} días para que termine el año.",
            "¿Qué hiciste distinto este año?",
            "Siempre dices: mañana empiezo.",
            "Pero mañana nunca llega.",
            "No necesitas motivación.",
            "Necesitas empezar. ¡Hoy!",
            "Un paso. Todos los días.",
            "Guárdalo para cuando lo necesites."]


# Voz: grave, firme y cercana (compresion + presencia + un poco mas grave)
FILTRO_VOZ = ("asetrate=22050*0.96,aresample=44100,atempo=1.0417,"
              "highpass=f=90,equalizer=f=300:t=q:w=1:g=-2,"
              "equalizer=f=4000:t=q:w=1:g=3,"
              "acompressor=threshold=-22dB:ratio=4:attack=4:release=90,"
              "loudnorm=I=-16:TP=-2")


def sintetizar(modelo, texto, carpeta, i, ritmo=1.0):
    """Genera la frase con Piper y la procesa; devuelve muestras a 44.1 kHz."""
    crudo = os.path.join(carpeta, f"voz_{i}_crudo.wav")
    listo = os.path.join(carpeta, f"voz_{i}.wav")
    subprocess.run(["python3", "-m", "piper", "-m", modelo, "-f", crudo,
                    "--length-scale", str(ritmo)], input=texto.encode(),
                   check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", crudo, "-af",
                    FILTRO_VOZ + ",silenceremove=start_periods=1:"
                    "start_threshold=-45dB", "-ac", "1", "-ar", str(SR), listo],
                   check=True)
    with wave.open(listo) as w:
        datos = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return datos.astype(float) / 32768


def tiempos_palabras(esc):
    """Fotograma en que aparece cada palabra de cada escena."""
    out = []
    for ini, dur, txt, _ in esc:
        out.append([ini + 6 + OCHO * k for k in range(len(txt.split()))])
    return out


class Video:
    def __init__(self, dias, voz=None, ritmo=1.0):
        self.dias = dias
        self.esc = escenas(dias)
        self.pal = tiempos_palabras(self.esc)
        self.voz = []                          # (fotograma, muestras)
        if voz:
            self.preparar_voz(voz, ritmo)
        self.fin = self.esc[-1][0] + self.esc[-1][1]
        ini6 = self.esc[6][0]
        self.t_hoy = self.pal[6][-1] - ini6    # momento de "HOY" en la escena

    def preparar_voz(self, modelo, ritmo):
        """Ajusta la duracion de cada escena a la voz y reparte las palabras."""
        carpeta = tempfile.mkdtemp()
        nuevas, palabras, t = [], [], 0
        for i, ((_, dur, txt, ic), frase) in enumerate(zip(self.esc, hablado(self.dias))):
            muestras = sintetizar(modelo, frase, carpeta, i, ritmo)
            n_voz = int(math.ceil(len(muestras) / SR * FPS))
            inicio_voz = t + 6
            dur = max(dur if i not in (0, 8) else 0, n_voz + 30)
            if ic == "subida":
                dur = max(dur, 135)
            if ic == "calendario":
                dur = max(dur, 95)
            nuevas.append((t, dur, txt, ic))
            self.voz.append((inicio_voz, muestras))
            # repartir las palabras segun su longitud (y las pausas)
            ps = txt.split()
            pesos = [len(p.strip("¿?«».,:")) + 2 + (4 if p[-1] in ".,:?»" else 0)
                     for p in ps]
            acum, total = 0, sum(pesos)
            tiempos = []
            for peso in pesos:
                tiempos.append(inicio_voz + int(n_voz * .92 * acum / total))
                acum += peso
            palabras.append(tiempos)
            t += dur
        self.esc, self.pal = nuevas, palabras

    # -------------------------------------------------------- utilidades
    @staticmethod
    def fuente(ctx, tam):
        ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL,
                             cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(tam)

    def persona(self, ctx, x, y, esc=1.0, alfa=1.0, color=BLANCO):
        """Icono de persona: cabeza + hombros (centro abajo en x, y)."""
        ctx.set_source_rgba(*color, alfa)
        ctx.arc(x, y - 118 * esc, 30 * esc, 0, 2 * math.pi)
        ctx.fill()
        ctx.new_path()
        ctx.arc(x, y - 18 * esc, 52 * esc, math.pi, 2 * math.pi)
        ctx.line_to(x + 52 * esc, y)
        ctx.line_to(x - 52 * esc, y)
        ctx.close_path()
        ctx.fill()

    @staticmethod
    def rrect(ctx, x, y, w, h, r):
        ctx.new_path()
        ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        ctx.close_path()

    def etiqueta(self, ctx, txt, x, y, tam, alfa=1.0, color=BLANCO):
        self.fuente(ctx, tam)
        e = ctx.text_extents(txt)
        ctx.move_to(x - e.x_advance / 2, y)
        ctx.set_source_rgba(*color, alfa)
        ctx.show_text(txt)

    # ------------------------------------------------------------ texto
    def texto(self, ctx, i, f):
        ini, dur, txt, _ = self.esc[i]
        palabras = txt.split()
        tiempos = self.pal[i]
        tam = 78 if len(txt) < 30 else 68
        self.fuente(ctx, tam)
        esp = ctx.text_extents(" ").x_advance
        # repartir en lineas de maximo 900 px
        lineas, actual, ancho = [], [], 0
        for k, p in enumerate(palabras):
            w = ctx.text_extents(p).x_advance
            if actual and ancho + esp + w > 900:
                lineas.append(actual)
                actual, ancho = [], 0
            actual.append((k, p, w))
            ancho += (esp if ancho else 0) + w
        lineas.append(actual)
        alto = tam * 1.25
        y0 = 600 - (len(lineas) - 1) * alto / 2
        for li, linea in enumerate(lineas):
            total = sum(w for _, _, w in linea) + esp * (len(linea) - 1)
            x = W / 2 - total / 2
            for k, p, w in linea:
                t = f - tiempos[k]
                if t >= 0:
                    a = suave(t / 6)
                    sube = (1 - a) * 18
                    resalte = p.strip(".,¿?«»:") in ("HOY", "EMPEZAR", "NUNCA",
                                                      str(self.dias))
                    col = (1, .84, .3) if resalte else BLANCO
                    gris = .35 + .65 * a
                    ctx.move_to(x, y0 + li * alto + sube)
                    ctx.text_path(p)
                    ctx.set_source_rgba(*(c * gris for c in col), a)
                    ctx.fill()
                x += w + esp

    # ------------------------------------------------------------ iconos
    def icono(self, ctx, nombre, t, f):
        cx, cy = W / 2, 1180
        pop = suave(t / 10)
        ctx.save()
        ctx.translate(cx, cy)
        ctx.scale(.85 + .15 * pop, .85 + .15 * pop)
        ctx.translate(-cx, -cy)
        getattr(self, "ic_" + nombre)(ctx, cx, cy, t, pop)
        ctx.restore()

    def ic_pausa(self, ctx, cx, cy, t, a):
        ctx.set_source_rgba(*BLANCO, a)
        ctx.set_line_width(10)
        self.rrect(ctx, cx - 130, cy - 130, 260, 260, 50)
        ctx.stroke()
        for dx in (-45, 25):
            self.rrect(ctx, cx + dx, cy - 70, 22, 140, 10)
            ctx.fill()

    def ic_calendario(self, ctx, cx, cy, t, a):
        total = 365
        k = suave((t - 10) / 70)
        n = round(total - (total - self.dias) * k)
        ctx.set_source_rgba(*BLANCO, a)
        ctx.set_line_width(10)
        self.rrect(ctx, cx - 170, cy - 170, 340, 330, 36)
        ctx.stroke()
        self.rrect(ctx, cx - 170, cy - 170, 340, 80, 36)
        ctx.fill()
        ctx.rectangle(cx - 170, cy - 120, 340, 30)
        ctx.fill()
        for dx in (-90, 90):
            self.rrect(ctx, cx + dx - 10, cy - 205, 20, 60, 10)
            ctx.fill()
        self.etiqueta(ctx, "DÍAS", cx, cy - 113, 38, a, (.05, .05, .05))
        self.etiqueta(ctx, str(n), cx, cy + 95, 150, a,
                      (1, .84, .3) if n == self.dias else BLANCO)
        if 10 < t < 80 and t % 3 == 0:                 # hoja que cae
            ctx.set_source_rgba(*BLANCO, .25)
            ctx.save()
            ctx.translate(cx + 120 + (t % 9) * 6, cy + (t % 7) * 10)
            ctx.rotate(.4)
            ctx.rectangle(-30, -20, 60, 40)
            ctx.restore()
            ctx.fill()

    def ic_iguales(self, ctx, cx, cy, t, a):
        for i, (dx, lab) in enumerate(((-210, "ENERO"), (210, "HOY"))):
            b = suave((t - 10 - i * 20) / 10)
            ctx.set_source_rgba(*BLANCO, b)
            ctx.set_line_width(7)
            self.rrect(ctx, cx + dx - 140, cy - 170, 280, 320, 30)
            ctx.stroke()
            self.persona(ctx, cx + dx, cy + 60, 1.1, b)
            self.etiqueta(ctx, lab, cx + dx, cy + 120, 40, b)
        b = suave((t - 50) / 10)
        self.etiqueta(ctx, "=", cx, cy + 20, 110, b, (1, .84, .3))
        if t > 70:
            self.etiqueta(ctx, "EL MISMO", cx, cy + 260, 44, suave((t - 70) / 10),
                          (.6, .6, .6))

    def ic_manana(self, ctx, cx, cy, t, a):
        self.persona(ctx, cx - 180, cy + 170, 1.3, a)
        n = min(6, 1 + max(0, t - 30) // 12)
        for i in range(int(n)):
            b = suave((t - 30 - i * 12) / 6) if i else a
            x = cx + 20 + (i % 2) * 120
            y = cy - 190 + i * 62
            ctx.set_source_rgba(*BLANCO, b)
            ctx.set_line_width(5)
            self.rrect(ctx, x - 20, y - 40, 250, 56, 28)
            ctx.stroke()
            self.etiqueta(ctx, "MAÑANA", x + 105, y - 1, 32, b)

    def ic_persecucion(self, ctx, cx, cy, t, a):
        ctx.set_source_rgba(*BLANCO, a * .5)
        ctx.set_line_width(5)
        ctx.move_to(cx - 420, cy + 170)
        ctx.line_to(cx + 420, cy + 170)
        ctx.stroke()
        avanza = suave(t / 90) * 300
        x = cx - 330 + avanza
        rebote = abs(math.sin(t / 4)) * 10
        self.persona(ctx, x, cy + 170 - rebote, 1.0, a)
        sx = x + 260 + avanza * .05
        ctx.set_source_rgba(*BLANCO, a)
        ctx.rectangle(sx - 6, cy - 40, 12, 210)
        ctx.fill()
        self.rrect(ctx, sx - 120, cy - 120, 240, 90, 16)
        ctx.fill()
        self.etiqueta(ctx, "MAÑANA", sx, cy - 60, 40, a, (.05, .05, .05))
        ctx.set_source_rgba(*BLANCO, a)                 # flecha que se aleja
        for k in range(3):
            xx = sx + 150 + k * 40 + (t * 2 % 40)
            ctx.move_to(xx, cy - 95)
            ctx.line_to(xx + 18, cy - 75)
            ctx.line_to(xx, cy - 55)
            ctx.set_line_width(6)
            ctx.stroke()

    def ic_bateria(self, ctx, cx, cy, t, a):
        nivel = max(0.0, 1 - t / 45)
        ctx.set_source_rgba(*BLANCO, a)
        ctx.set_line_width(10)
        self.rrect(ctx, cx - 190, cy - 90, 340, 180, 28)
        ctx.stroke()
        self.rrect(ctx, cx + 160, cy - 40, 34, 80, 10)
        ctx.fill()
        col = BLANCO if nivel > .25 else (1, .35, .35)
        ctx.set_source_rgba(*col, a)
        if nivel > 0:
            self.rrect(ctx, cx - 170, cy - 70, 300 * nivel, 140, 16)
            ctx.fill()
        if t > 50:
            b = suave((t - 50) / 8)
            ctx.set_source_rgba(1, .35, .35, b)
            ctx.set_line_width(16)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.move_to(cx - 230, cy - 150)
            ctx.line_to(cx + 230, cy + 150)
            ctx.stroke()

    def _escalera(self, ctx, cx, cy, a, iluminados=0):
        x0, y0, paso_w, paso_h = cx - 380, cy + 200, 110, 60
        for k in range(7):
            x = x0 + k * paso_w
            y = y0 - (k + 1) * paso_h
            lit = k < iluminados
            ctx.set_source_rgba(*((1, .84, .3) if lit else BLANCO), a * (1 if lit else .85))
            ctx.rectangle(x, y, paso_w - 6, y0 - y)
            ctx.fill()
        return x0, y0, paso_w, paso_h

    def ic_escalera(self, ctx, cx, cy, t, a):
        lit = 1 if t >= self.t_hoy else 0
        x0, y0, pw, ph = self._escalera(ctx, cx, cy, a * .9, lit)
        self.persona(ctx, x0 - 20, y0, .85, a)
        self._estrella(ctx, x0 + 7 * pw - 40, y0 - 8 * ph - 40, 50, a * .4)
        if self.t_hoy <= t < self.t_hoy + 8:             # destello en "HOY"
            ctx.set_source_rgba(1, .9, .5, (self.t_hoy + 8 - t) / 8 * .35)
            ctx.paint()

    def ic_subida(self, ctx, cx, cy, t, a):
        escalon = min(7, max(0, (t - 6) // 15))
        x0, y0, pw, ph = self._escalera(ctx, cx, cy, a * .9, escalon)
        k = min(1, ((t - 6) % 15) / 6) if escalon < 7 else 1
        pos = escalon - 1 + k if escalon > 0 else 0
        px = x0 - 20 + max(0, pos) * pw + pw / 2 * (pos > 0)
        py = y0 - max(0, pos) * ph - abs(math.sin(k * math.pi)) * 25 * (escalon < 7)
        self.persona(ctx, px, py, .85, a)
        brillo = suave((t - 110) / 10)
        sx, sy = x0 + 7 * pw - 40, y0 - 8 * ph - 40
        if brillo > 0:
            rg = cairo.RadialGradient(sx, sy, 10, sx, sy, 260)
            rg.add_color_stop_rgba(0, 1, .85, .35, .6 * brillo)
            rg.add_color_stop_rgba(1, 1, .85, .35, 0)
            ctx.set_source(rg)
            ctx.arc(sx, sy, 260, 0, 2 * math.pi)
            ctx.fill()
        self._estrella(ctx, sx, sy, 50 + 15 * brillo, a * (.4 + .6 * brillo),
                       (1, .84, .3) if brillo > 0 else BLANCO)

    def ic_guardar(self, ctx, cx, cy, t, a):
        ctx.set_source_rgba(*BLANCO, a)
        ctx.move_to(cx - 110, cy - 170)
        ctx.line_to(cx + 110, cy - 170)
        ctx.line_to(cx + 110, cy + 170)
        ctx.line_to(cx, cy + 90)
        ctx.line_to(cx - 110, cy + 170)
        ctx.close_path()
        lleno = t > 40
        if lleno:
            ctx.set_source_rgba(1, .84, .3, a)
            ctx.fill()
        else:
            ctx.set_line_width(10)
            ctx.stroke()
        if t > 55:
            self.etiqueta(ctx, "SÍGUEME PARA MÁS", cx, cy + 330, 50,
                          suave((t - 55) / 10), (.75, .75, .75))

    def _estrella(self, ctx, x, y, r, a, col=BLANCO):
        ctx.new_path()
        for k in range(10):
            ang = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * .45
            ctx.line_to(x + rr * math.cos(ang), y + rr * math.sin(ang))
        ctx.close_path()
        ctx.set_source_rgba(*col, a)
        ctx.fill()

    # ------------------------------------------------------------ frame
    def fotograma(self, ctx, f):
        g = cairo.RadialGradient(W / 2, 900, 50, W / 2, 900, 1300)
        g.add_color_stop_rgb(0, .13, .13, .14)
        g.add_color_stop_rgb(1, .01, .01, .015)
        ctx.set_source(g)
        ctx.paint()
        for i, (ini, dur, _, ic) in enumerate(self.esc):
            if ini <= f < ini + dur:
                t = f - ini
                sale = 1 - suave((t - (dur - 8)) / 8)
                ctx.push_group()
                self.texto(ctx, i, f)
                self.icono(ctx, ic, t, f)
                ctx.pop_group_to_source()
                ctx.paint_with_alpha(sale)
        # barra de progreso fina
        ctx.set_source_rgba(1, 1, 1, .5)
        ctx.rectangle(0, H - 8, W * f / self.fin, 8)
        ctx.fill()

    # ------------------------------------------------------------ audio
    def audio(self, ruta):
        n = int(self.fin / FPS * SR) + SR
        L, R = np.zeros(n), np.zeros(n)
        rng = np.random.default_rng(2)

        def poner(f, sig, p=0.0):
            i = int(f / FPS * SR)
            if i >= n:
                return
            s = sig[:n - i]
            L[i:i + len(s)] += s * (1 - p) * .7
            R[i:i + len(s)] += s * (1 + p) * .7

        def pluck(m, vol=.12, dur=1.2):
            fr = hz(m)
            return (onda(fr, dur, "sin", vol, decay=.35) +
                    onda(fr * 2, dur, "sin", vol * .3, decay=.15))

        def pad(notas, dur, vol=.035):
            s = np.zeros(int(dur * SR))
            for m in notas:
                for d in (-.1, .1):
                    s += onda(hz(m + d), dur, "tri", vol)
            k = int(.4 * SR)
            s[:k] *= np.linspace(0, 1, k)
            s[-k:] *= np.linspace(1, 0, k)
            return np.convolve(s, np.ones(8) / 8, mode="same")

        compas = 8 * OCHO                       # 80 fotogramas
        menor = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
        mayor = [(48, 52, 55), (55, 59, 62), (57, 60, 64), (53, 57, 60)]
        cambio = self.esc[6][0]                 # "NECESITAS EMPEZAR. HOY."
        for c in range(self.fin // compas + 1):
            f = c * compas
            acordes = menor if f < cambio else mayor
            ac = acordes[c % 4]
            poner(f, pad([m + 12 for m in ac], compas / FPS + .3))
            poner(f, onda(hz(ac[0] - 12), compas / FPS, "sin", .16, decay=1.5))
            for k in range(8):                  # arpegio en corcheas
                nota = (ac + tuple(m + 12 for m in ac))[(0, 1, 2, 4, 3, 2, 1, 2)[k]]
                vol = .05 if f < self.esc[1][0] else .08
                poner(f + k * OCHO, pluck(nota + 12, vol), (-.3, .3)[k % 2])
        # pulso (desde la escena 2) y hi-hats (desde "NO NECESITAS...")
        for f in range(self.esc[1][0], self.fin - 60, 2 * OCHO):
            poner(f, bombo(.35))
        for f in range(self.esc[5][0], self.fin - 60, OCHO):
            poner(f, hihat(.04))
        # tic-tac del reloj (calendario y "manana")
        for f in range(self.esc[1][0] + 10, self.esc[1][0] + 80, 4):
            poner(f, onda(3000, .012, "sq", .03))
        for f in range(self.esc[3][0], self.esc[5][0], 15):
            poner(f, ruido(.02, .08, .004, agudo=True), (-.4, .4)[(f // 15) % 2])
        # cada palabra: un "tic" suave
        for tiempos in self.pal:
            for f in tiempos:
                poner(f, ruido(.03, .05, .006, agudo=True))
        # transiciones
        for ini, *_ in self.esc[1:]:
            w = ruido(.4, .1, 9, agudo=True, rnd=rng)
            w *= np.sin(np.linspace(0, np.pi, len(w)))
            poner(ini - 6, w)
        # bateria agotandose y la X
        b = self.esc[5][0]
        poner(b, onda(600, 1.5, "sin", .08, hasta=150))
        poner(b + 50, bombo(.6))
        poner(b + 50, ruido(.3, .15, .08))
        # "HOY": subida + golpe grande
        hoy = self.pal[6][2]
        m = int(1.2 * SR)
        sub = ruido(1.2, .22, 99, agudo=True, rnd=rng) * np.linspace(0, 1, m) ** 2
        poner(hoy - 36, sub)
        poner(hoy, bombo(1.0))
        poner(hoy, onda(45, 2.0, "sin", .8, decay=.8))
        poner(hoy, ruido(1.5, .25, .6, agudo=True, rnd=rng))
        # subida: una nota por escalon
        s0 = self.esc[7][0]
        for k in range(7):
            poner(s0 + 6 + k * 15, pluck((60, 62, 64, 65, 67, 69, 72)[k] + 12, .14, .8))
        poner(s0 + 110, pad([72, 76, 79, 84], 3.0, .05))
        poner(s0 + 110, onda(hz(96), 1.0, "sin", .06, decay=.6))

        est = np.stack([L, R], axis=1)
        est = np.tanh(est * 1.1)
        est = est / np.max(np.abs(est)) * .8
        if self.voz:
            pista = np.zeros(n)
            for f, m in self.voz:
                i = int(f / FPS * SR)
                pista[i:i + len(m)] += m[:n - i]
            env = np.convolve(np.abs(pista), np.ones(4410) / 4410, mode="same")
            agacha = 1 - .6 * np.clip(env / (env.max() * .25 + 1e-9), 0, 1)
            est = est * agacha[:, None] * .55
            est += pista[:, None] * .95
            est = est / max(1.0, np.max(np.abs(est)) / .9)
        est = est[:int(self.fin / FPS * SR)]
        with wave.open(ruta, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((est * 32767).astype(np.int16).tobytes())


def main():
    hoy = datetime.date.today()
    dias_def = (datetime.date(hoy.year, 12, 31) - hoy).days
    p = argparse.ArgumentParser(description="Motivacion minimalista")
    p.add_argument("--dias", type=int, default=dias_def)
    p.add_argument("--salida", default="empieza_hoy")
    p.add_argument("--fotograma", type=int)
    p.add_argument("--voz", help="modelo de voz de Piper (.onnx) para narrar")
    p.add_argument("--ritmo", type=float, default=1.0,
                   help="velocidad de la voz (>1 mas lenta)")
    a = p.parse_args()
    v = Video(a.dias, a.voz, a.ritmo)
    sup = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(sup)
    salida = os.path.abspath(a.salida)
    if a.fotograma is not None:
        v.fotograma(ctx, a.fotograma)
        sup.write_to_png(salida + ".png")
        print(salida + ".png")
        return
    audio = os.path.join(tempfile.mkdtemp(), "audio.wav")
    v.audio(audio)
    ff = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", audio,
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-b:a", "192k", "-shortest", "-movflags", "+faststart", salida + ".mp4"],
        stdin=subprocess.PIPE)
    for f in range(v.fin):
        v.fotograma(ctx, f)
        sup.flush()
        ff.stdin.write(bytes(sup.get_data()))
    ff.stdin.close()
    ff.wait()
    print(f"Video guardado: {salida}.mp4 ({a.dias} dias)")


if __name__ == "__main__":
    main()
