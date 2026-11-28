# TRADUCTOR

Carpeta de entrada del TRADUCTOR: entiende en español un vídeo que habla en
inglés.

- Pon aquí el vídeo **MP4 en inglés**, vertical u horizontal, **con sonido**.
  Solo cuentan los `.mp4` de esta carpeta (no las subcarpetas). Si hay varios,
  el programa pregunta cuál.
- En el menú eliges el formato (**Vertical** u **Horizontal**): tiene que ser
  el del vídeo, o el programa para con un aviso. El vídeo no se deforma ni
  cambia: aquí solo se lee.
- Sale en `output/<proyecto>/`:
  - `<proyecto>_en.srt`: lo que se dice en inglés, frase a frase.
  - `<proyecto>_es.srt`: las mismas frases en español, con los mismos tiempos.
  - `<proyecto>_bilingue.txt`: cada frase con su tiempo, en inglés y en español.
  - `registro.txt`: el registro de la ejecución.

Cómo se usa: [docs/START.md, TRADUCTOR](../../docs/START.md#8-traductor).
