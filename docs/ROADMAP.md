# Hoja de ruta de AI Visual Composer

## 1. Estado actual

AI Visual Composer genera hoy proyectos audiovisuales completos a partir de un
guion, un tema o una descripción visual, y también termina material propio ya
grabado o dobla al español vídeos en inglés (versión `3.1.0`). El menú
principal ofrece cinco componentes:

- **GUION, IMAGEN y VIDEO** comparten la ruta estándar: a partir de un texto o
  de un tema, generan voz, subtítulos, storyboard, imágenes o clips de vídeo
  (imagen a vídeo) y componen el vídeo final.
- Dentro de GUION, el destino «Diseño» abre **DISEÑO**: genera una sola
  imagen o un solo clip a partir de una descripción visual directa, sin voz,
  música ni subtítulos.
- **STUDIO** termina material que el usuario ya tiene grabado (vídeo, audio o
  SRT): transcribe, pinta subtítulos, cambia el audio, añade intro/outro,
  monta varios vídeos o exporta un SRT.
- **TRADUCTOR** dobla al español un vídeo ajeno que habla en inglés: lo
  transcribe, traduce cada frase con IA en local y la lee con la voz elegida
  en su sitio, con subtítulos en español si se piden.

Cómo se usa cada ruta está en [START.md](START.md); cómo están construidas por
dentro, en [ARCHITECTURE.md](ARCHITECTURE.md); la referencia de subtítulos
(familias, perfiles y efectos), en [SUBTITLES.md](SUBTITLES.md).

## 2. Próximas etapas

En este orden (las cuatro primeras llegaron con la `3.0.0` y la quinta, con la
`3.1.0`):

1. ✅ **Herramientas de calidad.** Formato de código automático y tests que se
   ejecuten solos en cada cambio.
2. ✅ **Flujo profesional en GitHub.** Trabajar con ramas y Pull Request por
   cambio, en lugar de subir directamente.
3. ✅ **Optimizar la generación con IA.** Mejorar los prompts, la calidad de las
   imágenes y los clips generados, el ritmo con el que habla la voz, y añadir
   un segundo motor de voz más natural.
4. ✅ **Traductor.** Doblar al español un vídeo ajeno en inglés, con
   subtítulos opcionales. Con esta función llega la versión `3.0.0`.
5. ✅ **Clonación de voz.** El usuario aporta un audio de su propia voz (o de
   alguien que le haya dado permiso) y el sistema genera el guion leído con
   ella; solo se admiten voces propias o autorizadas por su dueño. Llegó con
   la versión `3.1.0`, también para el TRADUCTOR
   ([VOICEOVER.md §10](VOICEOVER.md#10-voces-clonadas)).
6. **Ajuste visual de los subtítulos.** Afinar su posición, color, tamaño y
   demás detalles de aspecto.

La historia de cambios ya hechos está en [CHANGELOG.md](../CHANGELOG.md).

---

Copyright © 2026 Juan Bautista Galisteo Marqués.

AI Visual Composer es obra de Juan Bautista Galisteo Marqués, que lo creó y lo
mantiene.
