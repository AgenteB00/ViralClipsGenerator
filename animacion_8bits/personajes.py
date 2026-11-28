"""
Personajes 8 bits para el video de superacion:
ENOJO, DISCIPLINA, MOTIVACION y EGO empujando contra un carro.

Cada personaje se construye con:
  1) una plantilla de pose (cuerpo base, con letras "semanticas":
     s = piel, h = pelo, A = camiseta, B = pantalon, F = zapatos...)
  2) unos colores propios para esas letras
  3) accesorios dibujados encima (llamas, corona, gafas, cinta...)
     o detras (capa).

Ejecuta este archivo para generar la hoja de disenos (PNG):
    python personajes.py
"""

# ---------------------------------------------------------------------------
# Paleta ampliada (34 colores) - estilo 8 bits pero con sombras
# ---------------------------------------------------------------------------
PALETA = [
    0x000000,  # 0  transparente / negro
    0x1B1424,  # 1  contorno
    0xF4F4F4,  # 2  blanco
    0xB4BCC6,  # 3  gris claro
    0x5B6470,  # 4  gris oscuro
    0xE2382D,  # 5  rojo
    0x8E1B1F,  # 6  rojo oscuro
    0xF5821F,  # 7  naranja
    0xFFD84A,  # 8  amarillo
    0xC48A12,  # 9  dorado oscuro
    0xF6C8A0,  # 10 piel clara
    0xD9966A,  # 11 piel clara sombra
    0xA5683F,  # 12 piel morena
    0x744425,  # 13 piel morena sombra
    0x2F6FD6,  # 14 azul
    0x1D3A85,  # 15 azul oscuro
    0x73D7F2,  # 16 celeste
    0x3FBF5A,  # 17 verde
    0x1F7A3A,  # 18 verde oscuro
    0x8A3CC4,  # 19 morado
    0x4F1F7A,  # 20 morado oscuro
    0xF26FB5,  # 21 rosa
    0x6B3D1F,  # 22 marron
    0x3D2312,  # 23 marron oscuro
    0x26212E,  # 24 casi negro
    0x2B1D4F,  # 25 cielo alto
    0x5A2D6E,  # 26 cielo medio
    0xC4507A,  # 27 cielo bajo
    0xF39A5B,  # 28 atardecer
    0x3A3540,  # 29 asfalto
    0x8A8290,  # 30 linea carretera
    0x7A1020,  # 31 boca
    0xD64A3A,  # 32 piel roja
    0x9E2A24,  # 33 piel roja sombra
]

# Letras para accesorios (iguales para todos)
ACC = {
    "k": 1, "w": 2, "l": 3, "d": 4, "r": 5, "R": 6, "o": 7, "y": 8,
    "G": 9, "u": 14, "U": 15, "c": 16, "v": 17, "V": 18, "p": 19,
    "P": 20, "m": 21, "x": 24, "M": 31,
}

# ---------------------------------------------------------------------------
# Plantillas de pose
# ---------------------------------------------------------------------------
FRENTE = [  # 20 x 30, de frente (presentacion)
    "......kkkkkkkk......",
    ".....khhhhhhhhk.....",
    "....khhhhhhhhhhk....",
    "....khhhhhhhhhhk....",
    "....khhsssssshhk....",
    "....kssssssssssk....",
    "....ksexssssexsk....",
    "....kSsssSSsssSk....",
    "....kSsssmmsssSk....",
    ".....kSssssssSk.....",
    "......kkSssSkk......",
    "...kkAAAkSSkAAAkk...",
    "..kAAAAAAAAAAAAAAk..",
    ".kaAAAAAAAAAAAAAAak.",
    ".kaAkAAAAAAAAAAkAak.",
    ".kaAkaAAAAAAAAakAak.",
    ".kaAkaAAAAAAAAakAak.",
    ".kSskaAAAAAAAAaksSk.",
    ".ksskWWWWWWWWWWkssk.",
    "..kk.kBBBBBBBBk.kk..",
    ".....kBBBBBBBBk.....",
    ".....kBBBbbBBBk.....",
    ".....kBBBkkBBBk.....",
    ".....kBBbkkbBBk.....",
    ".....kBBbkkbBBk.....",
    ".....kBBbkkbBBk.....",
    ".....kbbbkkbbbk.....",
    "....kFFFFkkFFFFk....",
    "....kffffkkffffk....",
    ".....kkkk..kkkk.....",
]

EMPUJE_A = [  # 26 x 30, de lado empujando hacia la derecha (zancada)
    "..........................",
    "..........................",
    "..............kkkkk.......",
    "............kkhhhhhkk.....",
    "...........khhhhhhhhhk....",
    "...........khhhhhhhhhhk...",
    "...........khhhhhhsssk....",
    "...........khhhhssssssk...",
    "...........kHhhssssssexk..",
    "...........kHhSssssssssk..",
    "............kHSssssmmk....",
    ".............kSSsssssk....",
    "..........kkkkSSkkkk......",
    ".........kAAAAAAAAkkkkkkk.",
    "........kAAAAAAAAAAAAssssk",
    ".......kaAAAAAAAAAAAASsssk",
    ".......kaAAAAAAkkkkkkkkkk.",
    "......kaAAAAAAk...........",
    "......kaAAAAAak...........",
    ".....kWWWWWWWk............",
    ".....kBBBBBBBBk...........",
    "....kBBBkbBBBBBk..........",
    "...kBBBk.kbBBBBBk.........",
    "..kBBBk....kbBBBk.........",
    ".kBBBk......kbBBk.........",
    "kBBbk.......kbBBk.........",
    "kbbk........kbBBk.........",
    "kFFk........kFFFFk........",
    "kffk.......kfffffk........",
    ".kk.........kkkkkk........",
]

EMPUJE_B = EMPUJE_A[:22] + [  # piernas mas juntas (segundo paso)
    "....kBBk.kbBBBBk..........",
    "...kBBk...kbBBBk..........",
    "...kBBk...kbBBk...........",
    "..kBBk....kbBBk...........",
    "..kbbk....kbBBk...........",
    ".kFFFk....kFFFFk..........",
    ".kfffk....kffffk..........",
    "..kkk......kkkk...........",
]

DERROTA = [  # 26 x 30, de rodillas, agotado
    ".........................." for _ in range(15)
] + [
    "..........kkkkk...........",
    "........kkhhhhhkk.........",
    ".......khhhhhhhhhk........",
    ".......khhhhhhhhhk........",
    "...kkkkkhhhhhhsssk........",
    "..kaAAAAkhhhssssk.........",
    ".kaAAAAAAkSskksk..........",
    ".kaAAAAAAAkSssk...........",
    ".kaAAAAAAAAkkk............",
    ".kWWWWWWkAAAk.............",
    ".kBBBBBBkAAAk.............",
    "kBBBBBBBBkssk.............",
    "kBBBBBBBBBBBBk............",
    "kFbBBBBBBBBBBk............",
    "kffkbbbbbbbbbk............",
]


def _victoria():
    """De frente con los dos brazos en alto."""
    filas = [list(f) for f in FRENTE]
    for y in range(13, 20):              # quita los brazos de abajo
        for x in (1, 2, 3, 16, 17, 18):
            filas[y][x] = "."
    for y in range(13, 18):              # cierra el torso
        filas[y][4] = "k"
        filas[y][15] = "k"
    filas[17][4] = filas[17][15] = "k"
    filas[18][4] = filas[18][15] = "k"
    arriba = {  # brazos levantados a los lados de la cabeza
        0: ".kk..............kk.",
        1: "kssk............kssk",
        2: "kSsk............ksSk",
        3: ".kAk............kAk.",
        4: ".kAk............kAk.",
        5: ".kaAk..........kAak.",
        6: ".kaAk..........kAak.",
        7: "..kaAk........kAak..",
        8: "..kaAk........kAak..",
        9: "...kaAk......kAak...",
        10: "...kaAk......kAak...",
    }
    for y, fila in arriba.items():
        for x, ch in enumerate(fila):
            if ch != "." and filas[y][x] == ".":
                filas[y][x] = ch
    return ["".join(f) for f in filas]


VICTORIA = _victoria()

# Relleno: 4 filas arriba y 2 columnas a cada lado (frente) o 4 a la
# izquierda (lado) para que quepan llamas, coronas, capas y cintas.
PAD_TOP = 4


def _pad(filas, izq, der):
    ancho = len(filas[0]) + izq + der
    return ["." * ancho] * PAD_TOP + ["." * izq + f + "." * der for f in filas]


POSES = {
    "frente": (_pad(FRENTE, 2, 2), "frente"),
    "victoria": (_pad(VICTORIA, 2, 2), "frente"),
    "empuje_a": (_pad(EMPUJE_A, 4, 0), "lado"),
    "empuje_b": (_pad(EMPUJE_B, 4, 0), "lado"),
    "derrota": (_pad(DERROTA, 4, 0), "derrota"),
}

def _capa_frente():
    """Capa vista de frente: asoma por detras del cuerpo y se abre abajo."""
    filas = []
    for y in range(20):
        mitad = 9 + y * 3 // 19           # se ensancha hacia abajo
        izq, der = 12 - mitad, 11 + mitad
        fila = ["."] * 24
        for x in range(izq, der + 1):
            fila[x] = "R" if izq + 1 < x < der - 1 else "r"
        if y == 19:                       # borde inferior ondulado
            fila = ["." if (x % 3 == 0 and ch != ".") else ch
                    for x, ch in enumerate(fila)]
        filas.append("".join(fila))
    return filas


CAPA_FRENTE = _capa_frente()

# ---------------------------------------------------------------------------
# Personajes: colores + accesorios por vista
# accesorios: lista de (x, y, filas, detras)
# ---------------------------------------------------------------------------
PERSONAJES = {
    "ENOJO": {
        "lema": "EXPLOTA FUERTE... Y SE APAGA",
        "colores": {"s": 32, "S": 33, "h": 7, "H": 5, "e": 8, "x": 6,
                    "m": 31, "A": 24, "a": 1, "B": 23, "b": 1, "F": 24,
                    "f": 1, "W": 5},
        "frente": [
            (6, 0, ["..y...o...y.",
                    ".yo..yoy.oy.",
                    ".oro.oro.ro.",
                    "orrooorrooro"], False),
            (8, 9, ["kk......kk"], False),      # cejas fruncidas
            (9, 10, ["k......k"], False),
            (11, 12, ["kwwk"], False),          # dientes apretados
            (9, 20, ["RR.R..RR"], False),       # camiseta rota
        ],
        "lado": [
            (17, 1, ["....y......",
                     "..yo...y...",
                     ".yoo.yoo.y.",
                     "yoroyorooy.",
                     "orrrorrroo.",
                     ".rrrrrrrr.."], False),
            (24, 11, ["kk"], False),            # ceja
            (22, 14, ["kww"], False),           # dientes
        ],
        "derrota": [
            (14, 14, [".l.l.",
                      "l.l.l",
                      ".l.l."], False),          # se le apaga el fuego
        ],
    },
    "DISCIPLINA": {
        "lema": "NO PARA. NUNCA.",
        "colores": {"s": 12, "S": 13, "h": 24, "H": 1, "e": 2, "x": 1,
                    "m": 31, "A": 2, "a": 3, "B": 2, "b": 3, "F": 12,
                    "f": 13, "W": 24},
        "frente": [
            (7, 9, ["uuuuuuuuuu"], False),      # cinta en la frente
            (17, 9, ["uU"], False),
            (18, 10, ["uU"], False),
            (19, 11, ["U"], False),
            (8, 10, ["kk....kk"], False),       # mirada concentrada
            (10, 23, ["x..x"], False),          # puntas del cinturon negro
            (10, 24, ["x..x"], False),
            (9, 15, ["kl"], False),             # cruce del kimono
            (10, 16, ["kl"], False),
            (11, 17, ["k"], False),
        ],
        "lado": [
            (16, 11, ["uuuuuuuuuu"], False),
            (11, 10, ["UUuu"], False),          # cintas al viento
            (9, 11, ["UuuuuUu"], False),
            (8, 12, ["Uu"], False),
            (8, 24, ["xx"], False),             # cinturon negro
            (7, 25, ["x"], False),
        ],
        "derrota": [
            (13, 23, ["uuuuu"], False),
        ],
    },
    "MOTIVACION": {
        "lema": "EMPIEZA CON TODO...",
        "colores": {"s": 10, "S": 11, "h": 8, "H": 9, "e": 2, "x": 14,
                    "m": 31, "A": 7, "a": 5, "B": 14, "b": 15, "F": 2,
                    "f": 3, "W": 8},
        "frente": [
            (5, 0, ["..k....k....k.",
                    ".kyk..kyk..kyk",
                    ".kyyk.kyyk.kyk",
                    "kyyyykyyyyyyyk",
                    "kyGyyyyGyyyGyk"], False),  # pelo de punta
            (11, 12, ["kwwk"], False),          # sonrisa enorme
            (12, 13, ["mm"], False),
            (10, 17, ["..y",
                      ".yy",
                      "yyy",
                      ".y.",
                      "y.."], False),           # rayo en el pecho
            (9, 21, ["rrrrrrrrrr"], False),     # franja deportiva
        ],
        "lado": [
            (13, 1, ["kk.....kk.....",
                     ".kyk....kyk...",
                     "..kyyk...kyyk.",
                     "...kyyyykyyyyk",
                     "....kyyGyyyGyk"], False),
            (22, 14, ["kww"], False),
            (14, 18, ["..y",
                      ".yy",
                      "yy.",
                      ".y."], False),
            (17, 31, ["ww"], False),            # zapatillas
        ],
        "derrota": [
            (13, 18, [".k.k.k.", "kykykyk"], False),  # pelo caido
        ],
    },
    "EGO": {
        "lema": "NO NECESITA A NADIE (CREE)",
        "colores": {"s": 10, "S": 11, "h": 19, "H": 20, "e": 2, "x": 1,
                    "m": 31, "A": 19, "a": 20, "B": 20, "b": 1, "F": 24,
                    "f": 1, "W": 8},
        "frente": [
            (8, 0, ["y..yy..y",
                    "yy.yy.yy",
                    "yyyyyyyy",
                    "GmGyGmGy"], False),         # corona
            (7, 10, ["xlxxkkxlxx"], False),     # gafas de sol
            (12, 12, ["kk"], False),            # sonrisa de lado
            (14, 11, ["k"], False),
            (8, 16, ["yGyGyGyG"], False),       # cadena de oro
            (11, 17, ["yy"], False),
            (0, 14, CAPA_FRENTE, True),                   # capa
        ],
        "lado": [
            (19, 2, ["y..y..y",
                     "yy.y.yy",
                     "yyyyyyy",
                     "ymyyymy"], False),
            (21, 12, ["xxxxx"], False),
            (22, 12, ["l"], False),
            (17, 16, ["yGyG"], False),
            (0, 16, ["..........rrrr",
                     "........rrrRRr",
                     "......rrrRRRr.",
                     "....rrrRRRRr..",
                     "..rrrRRRRRr...",
                     ".rrRRRRRRr....",
                     "rrRRRRRRr.....",
                     "rRRRRRRr......",
                     "rRRRRRr.......",
                     ".rRRRr........",
                     "..rRr........."], True),
        ],
        "derrota": [
            (18, 31, ["..y..y",
                      ".yyyy.",
                      "yyyGy."], False),          # se le cae la corona
            (15, 25, ["xxx"], False),
        ],
    },
}

ORDEN = ["ENOJO", "DISCIPLINA", "MOTIVACION", "EGO"]

# ---------------------------------------------------------------------------
# Carro (de lado, mirando a la izquierda: empuja hacia los personajes)
# ---------------------------------------------------------------------------
CARRO = [
    "...........kkkkkkkkkkkkkk..........",
    "..........kcccckRRRRRRRRRk.........",
    ".........kcccccRRRkccccckRk........",
    "........kccccccRRRkcccccckRk.......",
    "...kkkkkRRRRRRRRRRRRRRRRRRRRkkkkk..",
    "..kyyRRRRRRRRRRRRRRRRRRRRRRRRRRRRk.",
    ".kyyyRRrrrrrrrrrrrrrrrrrrrrrrrRRRk.",
    ".kllRRRRRRRRRRRRRRRRRRRRRRRRRRRRRk.",
    ".kRRRRRkkkkkRRRRRRRRRRRRkkkkkRRRRk.",
    ".kddRRkdddddkRRRRRRRRRRkdddddkRddk.",
    "..kkkkddlllddkkkkkkkkkkddlllddkkk..",
    "......kddlddk..........kddlddk.....",
    ".......kdddk............kdddk......",
    "........kkk..............kkk.......",
]
COLORES_CARRO = {"k": 1, "c": 16, "R": 4, "r": 3, "y": 8, "l": 3, "d": 24}


# ---------------------------------------------------------------------------
# Construccion
# ---------------------------------------------------------------------------
def sprite(nombre, pose):
    """Devuelve una matriz de indices de paleta (0 = transparente)."""
    plantilla, vista = POSES[pose]
    p = PERSONAJES[nombre]
    colores = dict(p["colores"])
    colores["k"] = 1
    alto, ancho = len(plantilla), len(plantilla[0])
    m = [[0] * ancho for _ in range(alto)]

    def accesorios(detras):
        for x0, y0, filas, atras in p.get(vista, []):
            if atras != detras:
                continue
            for dy, fila in enumerate(filas):
                for dx, ch in enumerate(fila):
                    x, y = x0 + dx, y0 + dy
                    if ch != "." and 0 <= x < ancho and 0 <= y < alto:
                        m[y][x] = ACC[ch]

    accesorios(True)
    for y, fila in enumerate(plantilla):
        for x, ch in enumerate(fila):
            if ch != ".":
                m[y][x] = colores.get(ch, 1)
    accesorios(False)
    return m


def carro(rueda=0):
    m = []
    for fila in CARRO:
        if rueda:  # gira el tapacubos
            fila = fila.replace("lll", "lXl").replace("ldd", "dld")
        m.append([0 if ch == "." else
                  (3 if ch == "X" else COLORES_CARRO[ch]) for ch in fila])
    return m


# ---------------------------------------------------------------------------
# Hoja de disenos
# ---------------------------------------------------------------------------
def hoja(ruta="disenos_personajes.png", escala=8):
    from PIL import Image, ImageDraw

    rgb = [((c >> 16) & 255, (c >> 8) & 255, c & 255) for c in PALETA]
    celda_w, celda_h = 32, 38
    cols = ["frente", "empuje_a", "victoria", "derrota"]
    W = (celda_w * len(cols) + 30) * escala
    H = (celda_h * len(ORDEN) + 42) * escala
    img = Image.new("RGB", (W, H), rgb[25])
    d = ImageDraw.Draw(img)

    def pegar(m, ox, oy):
        for y, fila in enumerate(m):
            for x, c in enumerate(fila):
                if c:
                    d.rectangle([(ox + x) * escala, (oy + y) * escala,
                                 (ox + x + 1) * escala - 1,
                                 (oy + y + 1) * escala - 1], fill=rgb[c])

    titulos = ["PRESENTACION", "EMPUJANDO", "VICTORIA", "DERROTA"]
    for j, t in enumerate(titulos):
        d.text(((30 + j * celda_w + 4) * escala, 2 * escala), t,
               fill=rgb[8], font_size=3 * escala)
    for i, nombre in enumerate(ORDEN):
        oy = 10 + i * celda_h
        d.text((1 * escala, (oy + 12) * escala), nombre, fill=rgb[2],
               font_size=3 * escala)
        d.text((1 * escala, (oy + 17) * escala),
               PERSONAJES[nombre]["lema"].replace("... ", "...\n"),
               fill=rgb[3], font_size=2 * escala)
        for j, pose in enumerate(cols):
            ox = 30 + j * celda_w
            d.rectangle([ox * escala, oy * escala,
                         (ox + celda_w - 2) * escala, (oy + celda_h - 2) * escala],
                        fill=rgb[26])
            pegar(sprite(nombre, pose), ox + 2, oy + 2)
    # Carro y maqueta de la escena (personaje contra carro)
    oy = 10 + len(ORDEN) * celda_h + 2
    d.text((1 * escala, (oy + 2) * escala), "EL CARRO", fill=rgb[2],
           font_size=3 * escala)
    d.text((1 * escala, (oy + 7) * escala), "LA FUERZA EN\nCONTRA", fill=rgb[3],
           font_size=2 * escala)
    pegar(carro(), 30, oy + 10)
    ox = 30 + 2 * celda_w
    d.rectangle([ox * escala, (oy - 12) * escala, (ox + 2 * celda_w - 2) * escala,
                 (oy + 26) * escala], fill=rgb[27])
    d.rectangle([ox * escala, (oy + 22) * escala,
                 (ox + 2 * celda_w - 2) * escala, (oy + 26) * escala],
                fill=rgb[29])
    pegar(sprite("DISCIPLINA", "empuje_a"), ox + 2, oy - 12)
    pegar(carro(), ox + 30, oy + 9)
    img.save(ruta)
    return ruta


if __name__ == "__main__":
    for poses in POSES.values():   # comprobacion de tamanos
        assert len({len(f) for f in poses[0]}) == 1, poses[1]
    print(hoja())
