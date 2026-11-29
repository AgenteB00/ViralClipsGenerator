# Animaciones 8 bits

Usa [Pyxel](https://github.com/kitao/pyxel), un motor retro en Python con
paleta de 16 colores, sprites, sonido chiptune y grabación a GIF.

## Instalación
```bash
pip install -r requirements.txt   # y ffmpeg para exportar a MP4
```

## Uso
```bash
python animacion_8bits.py --texto "MI CLIP" --segundos 6 --salida mi_clip
```
Genera `mi_clip.gif` y `mi_clip.mp4` (1080x1920, vertical para Reels/TikTok/Shorts).

En un servidor sin pantalla: `xvfb-run -a python animacion_8bits.py`

## Personalizar
- **Sprites**: edita el diccionario `SPRITES`. Cada carácter es un color
  (0-f) de la paleta de Pyxel y `.` es transparente.
- **Escena**: modifica `draw()` (lo que se dibuja) y `update()` (la lógica).
- **Editor visual**: `pyxel edit mis_recursos.pyxres` abre el editor
  integrado de sprites, mapas y música.

## Carrera "¿Cuál ganará?" (con música y efectos)
```bash
python carrera_8bits.py                  # ganador al azar
python carrera_8bits.py --ganador 2      # tú eliges quién gana
python carrera_8bits.py --semilla 42     # repite exactamente la misma carrera
```
Vídeo de 24,5 s (1080x1920) con audio chiptune sintetizado y sincronizado
con la acción: redoble de tambores y cuenta regresiva en la salida, música de
carrera que sube de intensidad en el tramo final, un sonido en cada salto de
valla, un golpe en la caída, el público de fondo y una fanfarria para el ganador.
Con cada semilla cambian el desarrollo de la carrera y quién se cae.

## Ciencia: "¿En qué planeta cae más rápido?"
```bash
python caida_planetas.py                                     # Tierra, Luna, Júpiter, Marte
python caida_planetas.py --planetas SOL,PLUTON,SATURNO,VENUS --altura 100
```
La misma pelota cae desde la misma altura en 4 mundos, con física real y en
tiempo real: t = √(2h/g). El silbido sube de tono con la velocidad, el golpe
es más fuerte cuanto más rápido llega la pelota y cada planeta suena en un lado
distinto del estéreo. Al final se muestran los resultados, la explicación y
la pregunta para comentar. Planetas: MERCURIO, VENUS, TIERRA, LUNA, MARTE,
JUPITER, SATURNO, URANO, NEPTUNO, PLUTON y SOL.

## Superación: "¿Quién aguanta más?"
```bash
python superacion_8bits.py --salida quien_aguanta_mas
python personajes.py          # hoja con los diseños de los personajes
```
ENOJO, DISCIPLINA, MOTIVACIÓN y EGO empujan contra una bola de demolición
(los personajes están en `personajes.py`). Enojo se agota, Ego pierde la
corona y Motivación se apaga. Disciplina avanza paso a paso, al ritmo de la
música, hasta romper la cadena. Termina con la frase "La motivación te hace
empezar. La disciplina te hace llegar." y la pregunta "¿Con cuál te
identificas?". Dura 33 s, a 1080x1920, con audio estéreo sincronizado.

### Versión 2 (más ritmo)
```bash
python superacion_v2.py --salida quien_aguanta_mas_v2
```
Tiene acción desde el primer segundo y un gancho a los 3 s: Ego cae primero.
Alterna la vista 2x2 con primeros planos, muestra la energía en porcentaje y
añade bocadillos con una "voz" 8 bits para cada personaje. Enojo agrieta la
bola a puñetazos y Motivación se despide con un "MAÑANA SIGO...".

## "Cuesta arriba" (estilo liso, no 8 bits)
```bash
pip install pycairo
python cuesta_arriba.py                  # video completo (31 s, 1080x1920)
python cuesta_arriba.py --fotograma 300  # solo un fotograma, para revisar
```
PEREZA, ORGULLO, ANSIEDAD y ESPERANZA empujan camiones que bajan por una
cuesta. Pereza se duerme y su camión también. A Orgullo se le rompen el brazo
y la pierna (en rayos X de dibujos animados, sin sangre). Ansiedad respira y
se transforma en CALMA, y Esperanza crece. El final queda abierto:
"¿QUIÉN GANA? COMENTA 1 o 2".

## Motivación minimalista "Empieza hoy" (tipografía animada)
```bash
python motivacion_minimal.py                        # sin voz (texto + música)
# Con voz femenina en español (Piper, voz libre):
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX/claude/high/es_MX-claude-high.onnx
curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX/claude/high/es_MX-claude-high.onnx.json
python motivacion_minimal.py --voz es_MX-claude-high.onnx --ritmo 1.08 --salida empieza_hoy_voz
```
Texto que aparece palabra por palabra sobre fondo negro, con iconos blancos:
calendario, escalera, batería... Cada escena dura lo que la voz tarda en
decir su frase, y la música baja cuando habla. Los días que faltan para fin de
año se calculan solos (o se fijan con `--dias`). `--ritmo` cambia la
velocidad de la voz: más de 1 la hace más lenta.

## "¿Quién aguanta más?" Ep. 2: La inundación
```bash
python inundacion.py                  # video completo (32 s, 1080x1920)
python inundacion.py --disenos        # hoja con los personajes atléticos
python inundacion.py --fotograma 330  # revisar un fotograma
```
Los 4 personajes, rediseñados con físico atlético, quedan encerrados en
tanques que se llenan de agua. Cada uno tiene un poder: Súper velocidad,
Aura de oro, Puño de fuego y Respiración zen / Golpe preciso. Hay huesos
rotos en rayos X de dibujos animados, campana de K.O., y la música suena
apagada mientras están bajo el agua. Gana Disciplina. Los personajes se
dibujan con un esqueleto animado a baja resolución y se amplían x4, así
que tienen aspecto pixel pero se mueven con fluidez.

## "¿Quién aguanta más?" Ep. 3: El volcán (60 s, motor de físicas)
```bash
python volcan.py                     # video completo (1 minuto)
python volcan.py --fotograma 400     # revisar un fotograma
```
- **Físicas:** las rocas tienen gravedad, rebotan, giran, se rompen en
  fragmentos, se hunden en la lava y se desmoronan. En cada K.O. el cuerpo cae
  como un muñeco de trapo (Verlet con restricciones). La capa de Ego y la cinta
  de Disciplina son tela simulada.
- **Fluidez:** biblioteca de poses y fotogramas clave interpolados con
  suavizado, respiración y apoyo automático de los pies.
- **Detalle:** lienzo de 360x640 (x3) y músculos sombreados.
- **Sonido:** el programa simula primero todo el vídeo y coloca cada sonido
  (rebotes, golpes, roturas, caídas) en el fotograma exacto en que ocurre.

## "AGUA vs FUEGO": pelea 1 contra 1 (57 s)
```bash
python pelea.py                     # video completo
python pelea.py --fotograma 260     # revisar un fotograma
```
Pelea estilo videojuego con barras de vida, cuenta atrás, ROUND 1 y ¡PELEA!,
combos y golpes especiales: látigo de agua, bola de fuego, ola gigante, fuego
total y puño de hielo. En cada golpe fuerte la acción se congela y se ven los
huesos romperse en rayos X (costillas, pierna, mandíbula y antebrazo); los
personajes siguen peleando con vendas y cojeando. Termina con un choque de
rayos, una explosión de vapor y un ¿DOBLE K.O.?: final abierto para que
comenten. La cámara sigue la acción y hace zoom en los golpes.

## "AGUA vs FUEGO 2: La revancha": pelea de stickman fluida (29 s)
```bash
python revancha.py                    # video completo
python revancha.py --tira 100 140     # tira con esos fotogramas seguidos, para revisar la fluidez
```
Motor de animación nuevo, inspirado en las peleas de stickman "fotograma a fotograma":
- golpes de 2–4 fotogramas (anticipación, impacto y recuperación) con suavizado de salida
- estelas curvas en manos y pies, imágenes fantasma en los desplazamientos
  rápidos y volteretas con todo el cuerpo girando
- el golpeado sale despedido en parábola con giro, rebota, se arrastra y se levanta
- en cada golpe la acción se congela un instante (hit-stop), con destello,
  onda de choque, chispas, polvo y temblor; cámara que sigue con inercia y zoom
- huesos rotos en flash de rayos X (costillas y antebrazo)
