# Voces clonadas

Cada archivo WAV de esta carpeta es una voz del menú VOZ. El nombre del archivo,
sin `.wav`, es el nombre de la voz: `Juan.wav` sale como «Juan (voz clonada)».
Las voces clonadas van primero, por orden alfabético; la primera es la que
aparece como 1. Sin ningún WAV, el menú es el de siempre.

## Cómo añadir una voz

1. Graba al menos 6 segundos (mejor 10 o más) de voz limpia: una sola persona,
   sin música ni ruido de fondo, hablando con naturalidad.
2. Guárdala como WAV en esta carpeta con el nombre que quieras ver en el menú.
3. Abre el programa: la voz ya está en el menú VOZ.

Chatterbox copia el timbre de los primeros 10 segundos de la grabación. Si el
archivo falta, no se puede leer o es demasiado corto, el programa para con un
error que lo explica y nunca cambia de voz por su cuenta. Más detalles en
[docs/VOICEOVER.md](../../docs/VOICEOVER.md), apartado «Voces clonadas».

Las grabaciones de esta carpeta están en Git con el proyecto: `Juan.wav` es
la voz del propio autor del proyecto.

## Uso responsable

Clona solo tu propia voz o la de alguien que te haya dado su permiso. No uses
una voz clonada para hacerte pasar por otra persona ni para engañar. Cada audio
de Chatterbox lleva una marca de agua inaudible (PerTh) que permite saber que
está generado con IA.
