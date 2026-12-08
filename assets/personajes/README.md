# Mis personajes

Aquí van los retratos de los personajes de PROTAGONISTA → «Mis personajes».
Cada ficha de `characters` en `config/protagonist.json` puede apuntar a uno
con `reference_image` (por ejemplo, `assets/personajes/Hombre.png`). Con
retrato, el programa no dibuja uno nuevo: Flux Kontext parte de esa imagen en
todas las escenas en las que sale la persona, así que es siempre la misma.

Si la ficha apunta a un retrato que no está en esta carpeta, el programa para
con un error de configuración que dice qué archivo falta. Con
`reference_image` en `null`, el programa dibuja el retrato con Flux a partir
de la `description` y la `reference_seed` (con retrato, la semilla no hace falta).

Los retratos de esta carpeta están en Git con el proyecto: Hombre, Mujer, Alma
y Juan, uno por ficha de «Mis personajes».
