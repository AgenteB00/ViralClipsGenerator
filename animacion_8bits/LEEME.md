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
