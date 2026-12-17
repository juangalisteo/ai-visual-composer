# Voz de AI Visual Composer

Este documento es la referencia de la voz: qué voces hay, cómo se declara cada
una, cuántas palabras se piden al guion generado, a qué ritmo lee de verdad
Piper, cómo hace las pausas, cómo repetir el mismo audio (semilla), cómo
funcionan Chatterbox y Kokoro, qué licencia tiene cada voz y cómo se usa una
voz clonada.

Otros documentos:

| Para saber… | Documento |
|---|---|
| Cómo se genera y se mezcla el audio (Piper, música, `audio_final.mp3`) | [ARCHITECTURE.md, apartado 13](ARCHITECTURE.md#13-voz-y-música) |
| Cómo se escribe el guion y cómo se valida | [ARCHITECTURE.md, apartado 12](ARCHITECTURE.md#12-guion) |
| Cómo se instalan Piper y sus modelos, y los entornos de Chatterbox y Kokoro | [INSTALL.md, apartado 10](INSTALL.md#10-voz-piper-onnx-chatterbox-y-kokoro) |
| Subtítulos | [SUBTITLES.md](SUBTITLES.md) |

---

## 1. Voces

| Documento | En el menú VOZ | Modelo | Idioma |
|---|---|---|---|
| `config/voice_configs/chatterbox_multilingual.json` | Chatterbox (natural, GPU) | Chatterbox Multilingual, su voz de serie: `models/tts/chatterbox/weights/` (apartado 7) | `es-ES` |
| `config/voice_configs/piper_carlfm.json` | Piper Carlfm (rápida, CPU) | `models/audio/piper/es_ES_carlfm/es_ES-carlfm-x_low.onnx` | `es-ES` |
| `config/voice_configs/piper_davefx.json` | Piper Davefx (rápida, CPU) | `models/audio/piper/es_ES_davefx/es_ES-davefx-medium.onnx` | `es-ES` |
| `config/voice_configs/kokoro_alex.json` | Kokoro Alex (rápida, GPU) | Kokoro 82M, voz `em_alex` (hombre): `models/tts/kokoro/weights/` (apartado 8) | `es-ES` |
| `config/voice_configs/kokoro_dora.json` | Kokoro Dora (rápida, GPU) | Kokoro 82M, voz `ef_dora` (mujer): `models/tts/kokoro/weights/` (apartado 8) | `es-ES` |

- El menú VOZ lista los documentos de `config/voice_configs/` por el
  `menu_order` que declara cada uno (Chatterbox 1, Carlfm 2, Davefx 3, Alex 4,
  Dora 5) y
  muestra su `display_name`. Es el mismo menú en GUION, IMAGEN, VIDEO y
  TRADUCTOR:

  ```text
  VOZ

  1. Chatterbox (natural, GPU)
  2. Piper Carlfm (rápida, CPU)
  3. Piper Davefx (rápida, CPU)
  4. Kokoro Alex (rápida, GPU)
  5. Kokoro Dora (rápida, GPU)
  ```

- Las **voces clonadas** (un WAV en `assets/voces_clonadas/`, apartado 10) van
  delante en GUION, IMAGEN, VIDEO y TRADUCTOR, por orden alfabético; con
  `Juan.wav`, el menú empieza por «1. Juan (voz clonada)» y las de arriba pasan
  a ser 2–6.

- La voz por defecto es la primera del menú: la primera voz clonada si hay
  alguna («1. Juan (voz clonada)»); si no, la primera de serie («1. Chatterbox
  (natural, GPU)»). Solo una ejecución creada sin pasar por el menú VOZ (por
  ejemplo, desde una prueba) y sin voz elegida usa `piper_davefx`, la reserva
  de `ConfigManager`.
- Las dos voces de Piper van algo más lentas que el modelo, a propósito
  (elección del propietario): las dos llevan
  `backend_options.synthesis.length_scale` 1,10 (el modelo trae 1). En la
  práctica la lectura se alarga menos de un 10 %, porque Piper redondea la
  duración de cada sonido: un 4 % con Davefx y un 2 % con Carlfm, cuyo modelo
  (`x_low`) es más basto (apartado 4). El volumen es el del modelo
  (`volume_gain_db` 0.0); `speaking_rate` sigue en 1.0, pero `length_scale`
  manda sobre él (apartado 2).
- Las dos de Piper hacen una pausa de 0,5 s tras cada frase y de 0,35 s entre
  párrafos (apartado 5).
- Chatterbox lee en la GPU con su propio entorno de Python, en un proceso
  aparte (apartado 7). Es más natural, pero más lento que Piper.
- Kokoro (Alex y Dora) funciona igual, con su propio entorno y en un proceso
  aparte (apartado 8): entona más que Piper y tarda unos 15 s por guion, casi
  todo en arrancar; en la GPU usa poco más de 1 GB.
- Los modelos (`.onnx` y su `.onnx.json`, y los pesos y los entornos de
  Chatterbox y Kokoro) no están en el repositorio: se descargan al instalar
  ([INSTALL.md](INSTALL.md)).
- Si la voz elegida falla, el programa para con un error que dice qué voz
  falló, qué pasó y qué hacer; nunca cambia de voz por su cuenta. Por ejemplo,
  si a Chatterbox le falta memoria en la GPU:

  ```text
  No se pudo generar la voz «Chatterbox (natural, GPU)»: Chatterbox falló: OutOfMemoryError: CUDA out of memory. …
  Elige otra voz en el menú VOZ y vuelve a lanzar la operación, o revisa la instalación de esta voz (docs/INSTALL.md, apartado 10). El programa no cambia de voz por su cuenta.
  ```

---

## 2. Documento de voz

Cada voz es un JSON en `config/voice_configs/`. Lo lee
`load_tts_voice_configuration` (`app/modules/audio/voice_configuration.py`),
que rechaza las claves que no conoce.

| Clave | Para qué sirve |
|---|---|
| `kind` | Siempre `tts_voice` |
| `voice_id` | Identidad técnica de la voz |
| `display_name` | Nombre en el menú VOZ y en los errores de la voz; es solo presentación |
| `menu_order` | Posición en el menú VOZ, opcional: un número entero desde 1. Las voces sin él van detrás, por nombre de archivo; con el mismo número, también por nombre de archivo. Es solo presentación |
| `backend_key` | Qué programa sintetiza la voz: `piper_onnx` (Piper), `chatterbox_multilingual` (Chatterbox, apartado 7) o `kokoro` (Kokoro, apartado 8) |
| `language` | Idioma de la voz. Con Piper tiene que coincidir con el del modelo (`espeak.voice` de su `.onnx.json`); Chatterbox usa su primera parte (`es`); Kokoro toma el idioma de `backend_options.voice.lang_code` |
| `prosody.speaking_rate` | Velocidad: 1.0 es la del modelo; con otro valor, Piper divide entre él el `length_scale` del modelo |
| `prosody.volume_gain_db` | Volumen en dB: 0.0 deja el del modelo |
| `prosody.sentence_pause_seconds` | Silencio extra, en segundos, tras cada final de frase. Opcional: sin la clave, 0 (sin pausa extra). Apartado 5 |
| `prosody.paragraph_pause_seconds` | Silencio extra, en segundos, entre párrafos (una o más líneas en blanco). Opcional: sin la clave, 0. Apartado 5 |
| `backend_options.model.onnx_path` | Piper: ruta del modelo `.onnx`, dentro de `models/audio/piper/`; su `.onnx.json` tiene que estar al lado. Las opciones de Chatterbox y de Kokoro están en los apartados 7 y 8 |
| `backend_options.synthesis` | Piper: ajustes opcionales `length_scale`, `noise_scale`, `noise_w_scale`, `normalize_audio` y `volume`. `length_scale` y `volume` mandan sobre `prosody` |
| `seed` | Semilla, opcional: un número entero de 0 a 4294967295. Con ella, el mismo texto da siempre el mismo audio; sin la clave, cada ejecución da un audio un poco distinto. Apartado 6 |

`prosody` solo admite esas cuatro claves. Un valor que no vale (o una clave
mal escrita) detiene la generación de la voz con un error de configuración
(CONFIG) que nombra el documento y la clave, por ejemplo:

```text
La configuración de la voz no es válida: en «config/voice_configs/piper_davefx.json», prosody.paragraph_pause_seconds debe ser un número de segundos mayor o igual que 0 (0 = sin pausa extra); se recibió -1.
```

El menú VOZ lee todos los documentos para mostrar sus nombres, así que un
valor que no vale en cualquiera de ellos da ese mismo error al abrir el menú.

Añadir una voz de Piper es copiar su modelo y su `.onnx.json` en una carpeta de
`models/audio/piper/` y escribir su documento en `config/voice_configs/`:
aparece en el menú VOZ sin tocar Python.

**Carpeta de trabajo (todas las voces).** Cada síntesis trabaja en una carpeta
privada que `VoiceBuilder` crea dentro de `workspace_dir` de `config/voice.json`
(`tmp/voice` en el proyecto; Git la ignora) y borra al terminar; nada va al
`%TEMP%` del sistema. La ruta es relativa a la carpeta del proyecto y tiene que
quedar dentro. Si el archivo o la clave faltan, o la ruta sale del proyecto, la
voz no se genera y el error CONFIG nombra `config/voice.json`
(`app/modules/audio/voice_settings.py`).

---

## 3. Cuánto dura un guion

- **Guion generado (IMAGEN y VIDEO).** El prompt pide a Ollama un número de
  palabras según la duración (`duration`, en segundos) del perfil operacional y
  el ritmo (`pacing`) de la voz elegida (`PromptEngine`,
  `app/core/prompt_engine.py`). El margen aceptado es
  `script.duration_margin` de `config/ai.json` (`below` 0.10 y `above` null en
  el proyecto: hasta un 10 % más corto y, por arriba, sin tope):

  ```text
  palabras objetivo = redondeo de (duration × words_per_second)
  mínimo            = redondeo de (objetivo × (1 − below))   (al menos 1)
  máximo            = sin máximo con above null; si no, objetivo × (1 + above)
  ```

  | `duration` | Voz (palabras/s) | Objetivo | Mínimo | Voz aceptada |
  |---|---|---|---|---|
  | 50 s | Chatterbox (3,17) | 158 palabras | 142 | 45 s o más |
  | 50 s | Piper Davefx (2,53) | 126 palabras | 113 | 45 s o más |

  Las palabras se cuentan con `count_script_words`
  (`app/modules/script/validator.py`): cada secuencia de letras o cifras es una
  palabra. La duración se comprueba con letras/s antes de la voz y con la voz
  real después, con una sola corrección de Ollama en total:
  [ARCHITECTURE.md, apartado 12](ARCHITECTURE.md#12-guion).
- **Guion escrito a mano (GUION, `input/guion.txt`).** No hay rango: la voz lee
  el texto tal cual, salvo los números, y la duración del vídeo la marca la voz.
- **Números.** Todas las voces leen los números en palabras («2027» → «dos mil
  veintisiete»): `VoiceBuilder` convierte el texto antes de dárselo a la voz.
  Qué se convierte y qué no: [SUBTITLES.md, apartado 10](SUBTITLES.md#10-los-números-en-palabras).

---

## 4. Ritmo real de Piper

El cálculo del apartado 3 supone 2,6 palabras por segundo. Medido con las dos
voces, Piper lee más deprisa:

| Voz | Texto | Palabras | Duración | Palabras/s |
|---|---|---|---|---|
| Davefx | corto | 61 | 20,5 s | 2,98 |
| Davefx | medio | 139 | 44,2 s | 3,14 |
| Davefx | largo | 228 | 71,0 s | 3,21 |
| **Davefx** | **total** | **428** | **135,7 s** | **3,15** |
| Carlfm | corto | 61 | 20,7 s | 2,95 |
| Carlfm | medio | 139 | 44,4 s | 3,13 |
| Carlfm | largo | 228 | 69,7 s | 3,27 |
| **Carlfm** | **total** | **428** | **134,8 s** | **3,18** |

Con Davefx (la voz por defecto cuando se midió) son unas 3,15 palabras por segundo (unas 190
por minuto), un 21 % más que las 2,6 del cálculo. Por eso un guion generado
dura menos que su `duration`: con 30 s se piden 70–85 palabras, que Davefx lee
en unos 22–27 s.

**Cómo se midió** (31-10-2026): desde la raíz del repositorio, con el
`VoiceBuilder` del programa y cada voz
(`VoiceBuilder(config_manager=ConfigManager(voice_config_id="piper_davefx"))`
y lo mismo con `piper_carlfm`), se generó el MP3 de tres textos en español
de 61, 139 y 228 palabras (contadas con `count_script_words`): una reflexión
corta, una biografía y una práctica de atención. La duración de cada MP3 se
leyó con `ffprobe`; `silencedetect` de FFmpeg (−45 dB) no encontró silencio al
principio ni al final, así que la duración es toda voz. Para repetirla con
otras voces o modelos basta con el mismo procedimiento.

La medida es de antes de las pausas del apartado 5 (31-10-2026, voces sin
pausas): es el ritmo de la lectura. Con las pausas, cada audio dura además lo
que sumen sus pausas.

También es de antes de `length_scale` 1,10 (apartado 1), con la velocidad del
modelo. Con 1,10, medido el 01-11-2026 de la misma forma pero con las pausas a
0 y un texto narrativo de 300 palabras:

| Voz | `length_scale` del modelo (1) | 1,10 | Más lenta |
|---|---|---|---|
| Davefx | 96,0 s (3,12 palabras/s) | 100,1 s (3,00 palabras/s) | 4,2 % |
| Carlfm | 92,9 s (3,23 palabras/s) | 94,5 s (3,18 palabras/s) | 1,7 % |

Así, con Davefx las 70–85 palabras de un guion de 30 s se leen en unos
23–28 s, más sus pausas.

---

## 5. Pausas

La voz hace dos pausas, que declara cada documento de voz en `prosody`:

| Clave | Dónde | Valor en las dos voces |
|---|---|---|
| `sentence_pause_seconds` | Tras cada final de frase (`.`, `?`, `!`, `…`) | 0,5 s |
| `paragraph_pause_seconds` | Entre párrafos: una o más líneas en blanco | 0,35 s |

- **0 = sin pausa extra.** Las dos claves son opcionales; sin ellas, 0.
- El valor es silencio **añadido** al que el modelo ya deja al final de cada
  frase (hasta unos 0,25 s con Davefx).
- Un cambio de párrafo lleva solo la pausa de párrafo (no se suman las dos).
  Por eso, con estos valores, el silencio entre párrafos es algo más corto
  que el de tras frase (elección del propietario).
- **Silencio medido** (02-11-2026, las dos voces, cuatro textos, `silencedetect`
  de FFmpeg a −45 dB): tras frase, 0,55–0,86 s; entre párrafos, 0,37–0,66 s
  (unos 0,55 s de media; con la pausa de párrafo de 1,5 s anterior eran
  1,52–1,81 s).
  No se añade silencio al principio ni al final del audio.
- **Un salto de línea simple no hace nada especial:** las dos líneas se leen
  seguidas, como una sola frase si no hay punto entre ellas. Un texto sin
  líneas en blanco solo lleva las pausas de frase.
- Es la misma regla para el guion escrito a mano (`input/guion.txt`) y para el
  generado. Las pausas solo cambian el audio: el guion guardado
  (`scripts/guion.txt`) y el texto de los subtítulos son los mismos.

**Cómo se hacen (Piper).** `PiperBackend`
(`app/modules/audio/piper_backend.py`):

1. Parte el texto en párrafos por las líneas en blanco (vale con finales de
   línea de Windows).
2. Parte cada párrafo tras unos puntos suspensivos (`…` o `...`) seguidos de
   espacio: el lector fonético de Piper (espeak-ng) no los toma como final de
   frase y, sin este corte, pega las palabras de alrededor.
3. Lee cada trozo con Piper, que ya devuelve el audio frase a frase (corta en
   `.`, `?` y `!`), y escribe entre frases la pausa de frase y entre párrafos la
   de párrafo.

Leer cada párrafo por separado tiene además otro efecto: Piper ya no pierde el
punto de la última frase de cada párrafo (le pasaba con una línea en blanco
detrás) y esa frase se lee con entonación de final.

Lo que decide dónde acaba una frase es Piper: tras una abreviatura con punto
(«Sr. García») también hace pausa. Si molesta, se escribe la palabra entera.

Los subtítulos siguen la voz: Whisper da los tiempos de cada palabra y en las
pausas no hay texto ([SUBTITLES.md](SUBTITLES.md)).

---

## 6. Repetir el mismo audio (semilla)

Piper añade un poco de azar al leer: con el mismo texto, cada ejecución del programa da un audio algo distinto (unas décimas de segundo
de diferencia en 30 s) y Whisper puede transcribir distinto alguna palabra.
Dentro de una misma ejecución sí repite.

Para rehacer un vídeo idéntico, o para comparar dos versiones del programa, el
documento de la voz puede declarar una semilla:

```json
{
  "kind": "tts_voice",
  "voice_id": "piper_voice_davefx",
  "...": "...",
  "seed": 1234
}
```

- **Con `seed`**, el mismo texto da el mismo audio byte a byte en cualquier
  ejecución. Otra semilla da otra lectura igual de válida.
- **Sin `seed`** (como vienen las dos voces), todo funciona como siempre.
- El valor tiene que ser un número entero de 0 a 4294967295; con otra cosa
  (texto, decimales, `true`, `null`, negativos…) la voz no se genera y el error
  CONFIG nombra el documento (apartado 2):

  ```text
  La configuración de la voz no es válida: en «config/voice_configs/piper_davefx.json», seed debe ser un número entero entre 0 y 4294967295 (sin «seed», la voz no repite el mismo audio); se recibió '1234'.
  ```

**Cómo se hace (Piper).** El azar de Piper lo pone ONNX Runtime al crear la
sesión del modelo. `PiperBackend` fija la semilla de ONNX Runtime
(`onnxruntime.set_seed`) justo antes de cargar el modelo, en cada voz que se
genera. Esa semilla vale para todo el proceso: si en la misma ejecución se
genera después otra voz sin `seed`, también parte de ella.

**Cómo se hace (Chatterbox).** El proceso de la voz fija con ella las semillas
de Python, NumPy y torch (también en la GPU) antes de cargar el modelo. Como
cada voz se genera en su propio proceso, no afecta a nada más.

**Cómo se hace (Kokoro).** Igual que Chatterbox: el proceso de Kokoro fija las
semillas de Python, NumPy y torch antes de cargar el modelo.

---

## 7. Chatterbox Multilingual

Chatterbox Multilingual (Resemble AI) lee con una entonación más viva que
Piper. Las voces de `config/voice_configs/` usan su voz de serie; una voz
clonada (apartado 10) usa el mismo programa con una grabación de referencia.
Necesita su propio Python
con torch para CUDA, así que no corre dentro del programa: `ChatterboxBackend`
(`app/modules/audio/chatterbox_backend.py`) lo lanza como un **proceso aparte**
con el Python de su entorno:

1. Parte el texto en trozos de frases enteras (apartado «Trozos y pausas»).
2. Escribe la petición en la carpeta de trabajo privada de la voz y lanza
   `app/modules/audio/workers/chatterbox_worker.py` con el Python declarado.
3. El proceso carga el modelo, lee cada trozo, escribe un WAV por trozo y su
   resultado, y **termina**: la GPU queda libre para Whisper, Ollama y ComfyUI.
   No tiene tiempo límite (como Ollama y Wan).
4. El programa une los WAV con las pausas declaradas y publica `voz.mp3` como
   con Piper.

El TRADUCTOR lee muchas frases cortas. En vez de lanzar un proceso por frase
(cada uno arranca Python, importa torch y carga el modelo: unos 14 s antes de
leer), le pasa todas las frases a **un solo proceso** (`synthesize_many`): el
modelo se carga una vez y cada frase se trocea, se recorta y se une con sus
pausas igual que si se leyera sola, en su propio WAV. Si la voz declara
`seed`, cada frase empieza desde el azar de justo después de cargar, así que
sale igual que leída sola. Si el proceso se para, el error dice en qué frase
(«Chatterbox se paró en la frase 5 de 9: …») y el programa no cambia de voz.

La terminal muestra cada trozo; la carga del modelo («Cargando Chatterbox (cuda)
en su propio proceso…») queda solo en el registro de la ejecución
(`output/<proyecto>/registro.txt`):

```text
GENERANDO VOCES...
  Parte 1 de 2
  Parte 2 de 2
Finalizado (1 min 33,26 s)
```

El proceso no descarga nada (Hugging Face sin conexión) y guarda sus cachés en
las carpetas declaradas, dentro del proyecto: también la caché de CUDA (que si
no iría a `%APPDATA%\NVIDIA\ComputeCache`) y sus archivos temporales, los de
torch incluidos (que si no irían al `%TEMP%` del sistema). Las crea al lanzar
el proceso. La capacidad de lanzar una voz en su
propio proceso (`app/modules/audio/external_tts_process.py`) es común: otra voz
que necesite su propio entorno solo añade su script y sus opciones: así entra
Kokoro (apartado 8).

### Opciones (`backend_options`)

| Clave | Para qué sirve | Valor |
|---|---|---|
| `runtime.python_path` | Python del entorno de la voz | `models/tts/chatterbox/env/Scripts/python.exe` |
| `runtime.cache_dir` | Carpeta de las cachés del proceso (Hugging Face, torch) | `models/tts/_cache` |
| `runtime.cuda_cache_dir` | Caché de CUDA (kernels compilados para la GPU). Obligatoria | `models/tts/_cache/cuda` |
| `runtime.temp_dir` | Archivos temporales del proceso (`TEMP`, `TMP`, `TMPDIR`), los de torch incluidos. Obligatoria | `tmp/tts` |
| `runtime.device` | `cuda` (GPU) o `cpu` | `cuda` |
| `model.checkpoint_dir` | Carpeta con los pesos (`ve.pt`, `t3_mtl23ls_v2.safetensors`, `s3gen.pt`, `grapheme_mtl_merged_expanded_v1.json`, `conds.pt`) | `models/tts/chatterbox/weights` |
| `segmentation.max_characters` | Máximo de caracteres de un trozo | 300 |
| `segment_trim` | Recorte de los bordes de cada trozo antes de unirlos (ver «Trozos y pausas»). Obligatorio: `threshold_db` (nivel en dB, menor que 0), `window_seconds` (más de 0 y hasta 1), `keep_seconds` y `min_sound_seconds` (de 0 a 1) | −40 dB, 0,02 s, 0,1 s y 0,15 s |
| `synthesis` | Ajustes de Chatterbox, opcionales (números ≥ 0): `exaggeration` (expresividad), `cfg_weight` (cuánto sigue a su voz de referencia; con 0, en I6, se inventó palabras), `temperature`, `repetition_penalty`, `min_p` y `top_p` | `exaggeration` 0,5 y `cfg_weight` 0,5 (los de serie) |

- Las rutas son relativas a la carpeta del proyecto y no pueden salir de ella.
- El idioma sale de `language` (`es-ES` → `es`).
- Chatterbox no tiene ajuste de velocidad ni de volumen: `prosody.speaking_rate`
  tiene que ser 1.0 y `prosody.volume_gain_db` 0.0.
- Si falta algo, la voz no se genera y el error CONFIG dice qué ruta falta, por
  ejemplo:

  ```text
  La configuración de la voz «Chatterbox (natural, GPU)» no es válida: no existe «models/tts/chatterbox/env/Scripts/python.exe» (backend_options.runtime.python_path). Monta el entorno de la voz (docs/INSTALL.md, apartado 10) o corrige la ruta en el documento de la voz.
  ```

  Si falta `runtime.cuda_cache_dir` o `runtime.temp_dir`:

  ```text
  La configuración de la voz «Chatterbox (natural, GPU)» no es válida: falta backend_options.runtime.temp_dir: declara una ruta relativa dentro de la carpeta del proyecto (docs/VOICEOVER.md).
  ```

- Si el proceso falla (por ejemplo, sin memoria en la GPU), el error dice qué
  pasó; el programa para y no cambia de voz.

### Trozos y pausas

Cada llamada a Chatterbox lee como mucho unos 40 s de audio. Por eso el texto se
parte en trozos de frases enteras (cortes en `.`, `?`, `!` y `…`) de hasta
`segmentation.max_characters` caracteres (300 ≈ 15–20 s), sin juntar nunca dos
párrafos. Leer varias frases seguidas suena como la muestra que se eligió de
oído en I6; leyendo frase a frase, Chatterbox va más despacio, mete pausas
dentro de las frases y tarda casi el doble.

| Clave | Dónde | Valor |
|---|---|---|
| `sentence_pause_seconds` | Entre dos trozos de un mismo párrafo (dentro de un trozo, Chatterbox hace su propia pausa) | 0,2 s |
| `paragraph_pause_seconds` | Entre párrafos | 0,35 s |

**Bordes de cada trozo (`segment_trim`).** Chatterbox deja al final de algunos
trozos silencio, ruido bajo (de −39 a −53 dB) y a veces un golpe de unos 70 ms
tras el silencio: en PRUEBA-GS había 1,06 s y 2,5 s entre trozos en vez de la
pausa de 0,2 s. Antes de unir los trozos se recorta su principio y su final:

- Se mide el nivel (RMS) en ventanas de `window_seconds` (0,02 s); una ventana
  es sonido si llega a `threshold_db` (−40 dB).
- Un sonido en el borde más corto que `min_sound_seconds` (0,15 s), como ese
  golpe, cuenta como ruido.
- Se deja `keep_seconds` (0,1 s) antes y después de la voz, para no comerse el
  principio ni el final de las palabras.
- Un trozo sin voz se deja entero.

Medido con `input/guion.txt` (3 trozos, A1): los huecos entre trozos pasan de
1,06 s y unos 2,5 s a 0,40 s y 0,32 s, como las pausas entre frases dentro de un
trozo (0,28–0,34 s); la voz, de 34,5 a 30,4 s.

### Ritmo, tiempo y memoria

Ritmo declarado en su `pacing` (sirve para calcular cuánto texto pedir a
Ollama en un guion por tema): **15,71 letras/s y 3,17 palabras/s**, medido el
23-11-2026 con el `VoiceBuilder` del programa, sin semilla, con 8 guiones reales
de Ollama (los de I2: 4 de 30 s y 4 de 60 s), la configuración de arriba y la
duración del `voz.mp3` publicado (pausas incluidas):

| Guion | Palabras | Letras | Duración | Tiempo de la voz |
|---|---:|---:|---:|---:|
| Tesla, 30 s | 85 | 405 | 23,64 s | 73 s |
| Neuroplasticidad, 30 s | 82 | 449 | 29,72 s | 80 s |
| Estoicismo, 30 s | 95 | 445 | 29,76 s | 75 s |
| Neuroplasticidad, 30 s (otro) | 67 | 381 | 23,72 s | 83 s |
| Tesla, 60 s | 164 | 825 | 52,40 s | 139 s |
| Neuroplasticidad, 60 s | 139 | 714 | 46,28 s | 136 s |
| Estoicismo, 60 s | 176 | 819 | 52,48 s | 122 s |
| Tesla, 60 s (otro) | 172 | 826 | 51,52 s | 148 s |

- Estimando cada guion con los otros siete, las letras aciertan con un error
  medio del 3,4 % (ninguno fuera de ±10 %) y las palabras, del 7,8 % (3 de 8
  fuera): como con Piper, la unidad buena son las letras.
- Lee más deprisa que Piper (Davefx: 13,14 letras/s): un guion de las mismas
  palabras dura un 16 % menos.
- **Tiempo:** de 73 a 83 s para un guion de 30 s y de 122 a 148 s para uno de
  60 s (unos 25 s son de cargar el modelo). Piper tarda unos 3 s.
- **Memoria de la GPU:** unos 4–5 GB mientras dura el proceso; al terminar
  queda libre.

### Repetir el mismo audio

Con `seed`, el mismo texto da el mismo audio byte a byte (apartado 6). Sin
ella, cada ejecución da una lectura distinta y su duración varía más que con
Piper (con el mismo guion de 30 s, de 23,6 a 25,3 s).

---

## 8. Kokoro

Kokoro (hexgrad, modelo de 82 M de parámetros) lee en español con dos voces de
serie: **Alex** (`em_alex`, hombre) y **Dora** (`ef_dora`, mujer). No se clona
ninguna. Entona más que Piper, apenas usa memoria de la GPU y tarda poco. Como
Chatterbox, necesita su propio Python con torch, así que `KokoroBackend`
(`app/modules/audio/kokoro_backend.py`) lo lanza como un **proceso aparte**
(`app/modules/audio/workers/kokoro_worker.py`), con la misma capacidad común
(`external_tts_process.py`): parte el texto en trozos de frases enteras, el
proceso carga el modelo y la voz, escribe un WAV por trozo y termina (sin tiempo
límite), y el programa une los WAV y publica `voz.mp3`.

```text
GENERANDO VOCES...
  Parte 1 de 2
  Parte 2 de 2
Finalizado (13,52 s)
```

### Opciones (`backend_options`)

| Clave | Para qué sirve | Valor (Alex / Dora) |
|---|---|---|
| `runtime.python_path` | Python del entorno de la voz | `models/tts/kokoro/env/Scripts/python.exe` |
| `runtime.cache_dir` | Carpeta de las cachés del proceso (Hugging Face, torch) | `models/tts/_cache` |
| `runtime.cuda_cache_dir` | Caché de CUDA (kernels compilados para la GPU). Obligatoria | `models/tts/_cache/cuda` |
| `runtime.temp_dir` | Archivos temporales del proceso (`TEMP`, `TMP`, `TMPDIR`), los de torch incluidos. Obligatoria | `tmp/tts` |
| `runtime.device` | `cuda` (GPU) o `cpu` | `cuda` |
| `model.repo_id` | Nombre del modelo en Hugging Face; no se descarga nada, solo lo pide Kokoro al cargar | `hexgrad/Kokoro-82M` |
| `model.config_path` | Configuración del modelo | `models/tts/kokoro/weights/config.json` |
| `model.weights_path` | Pesos del modelo | `models/tts/kokoro/weights/kokoro-v1_0.pth` |
| `voice.path` | Archivo de la voz | `models/tts/kokoro/weights/voices/em_alex.pt` / `…/ef_dora.pt` |
| `voice.lang_code` | Idioma de Kokoro (`e` = español; vale también su alias `es`) | `e` |
| `segmentation.max_characters` | Máximo de caracteres de un trozo | 400 |
| `segment_trim` | Opcional: recorte de los bordes de cada trozo, como en Chatterbox (§7). Las dos voces no lo declaran | — |
| `synthesis.speed` | Velocidad (número mayor que 0; 1 = la del modelo) | 1.0 |

- Las rutas son relativas a la carpeta del proyecto y no pueden salir de ella.
- La velocidad va en `synthesis.speed`: `prosody.speaking_rate` tiene que ser
  1.0 y `prosody.volume_gain_db` 0.0, y no se usa `backend_voice_id` (la voz es
  el archivo de `voice.path`).
- Si falta algo, la voz no se genera y el error CONFIG dice qué ruta falta, por
  ejemplo:

  ```text
  La configuración de la voz «Kokoro Alex (rápida, GPU)» no es válida: no existe «models/tts/kokoro/weights/voices/em_alex.pt» (backend_options.voice.path). Monta el entorno de la voz (docs/INSTALL.md, apartado 10) o corrige la ruta en el documento de la voz.
  ```

- Un `lang_code` que Kokoro no conoce también es un error CONFIG, con la lista
  de los válidos. Si el proceso falla, el error dice qué pasó; el programa para
  y no cambia de voz.

### Trozos y pausas

Kokoro lee como mucho 510 fonemas por llamada y, si son más, **corta el resto
sin avisar**. Por eso el texto se parte en trozos de frases enteras de hasta
`segmentation.max_characters` caracteres (400, el mismo tamaño con el que Kokoro
trocea por su cuenta), sin juntar nunca dos párrafos, y el proceso comprueba
cada trozo: si llega a 510 fonemas, para con un error que pide bajar
`max_characters` o partir esa frase, en vez de perder palabras.

| Clave | Dónde | Valor |
|---|---|---|
| `sentence_pause_seconds` | Entre dos trozos de un mismo párrafo | 0 s |
| `paragraph_pause_seconds` | Entre párrafos | 0,35 s |

Con 0 s entre trozos, Kokoro suena exactamente como la muestra que se eligió de
oído en I6: con la misma semilla, el audio de las dos voces es el mismo byte a
byte (comprobado el 24-11-2026 con el texto de esa muestra).

Kokoro deja unos 0,2 s de silencio al principio de cada trozo y 0,3–0,4 s al
final (medido en A1 con `input/guion.txt`: unos 0,55 s entre trozos), sin ruido
ni golpes: no necesita `segment_trim` y no lo declara.

### Ritmo, tiempo y memoria

Ritmo declarado en su `pacing`: **Alex 14,42 letras/s y 2,87 palabras/s; Dora
14,40 letras/s y 2,86 palabras/s**, medido el 24-11-2026 con el `VoiceBuilder`
del programa, sin semilla, con 8 guiones reales de Ollama (los de I2: 4 de 30 s y
4 de 60 s) y la duración del `voz.mp3` publicado:

| Guion | Palabras | Letras | Alex | Dora |
|---|---:|---:|---:|---:|
| Tesla, 30 s | 85 | 405 | 28,88 s | 28,65 s |
| Neuroplasticidad, 30 s | 82 | 449 | 31,28 s | 31,33 s |
| Estoicismo, 30 s | 95 | 445 | 30,80 s | 31,00 s |
| Neuroplasticidad, 30 s (otro) | 67 | 381 | 26,40 s | 26,30 s |
| Tesla, 60 s | 164 | 825 | 56,90 s | 57,13 s |
| Neuroplasticidad, 60 s | 139 | 714 | 50,33 s | 50,53 s |
| Estoicismo, 60 s | 176 | 819 | 56,65 s | 56,88 s |
| Neuroplasticidad, 60 s (otro) | 167 | 864 | 58,68 s | 58,53 s |

- Estimando cada guion con los otros siete, las letras aciertan con un error
  medio del 1,1 % (ninguno fuera de ±10 %) y las palabras, del 6 %.
- Lee algo más deprisa que Piper (Davefx: 13,14 letras/s) y más despacio que
  Chatterbox (15,71).
- **Tiempo:** de 12 a 18 s por guion, de 30 o de 60 s: casi todo es arrancar el
  proceso y cargar el modelo; leer un guion de 30 s le lleva unos 3 s en la GPU.
- **Memoria de la GPU:** unos 1,3 GB mientras dura el proceso; al terminar
  queda libre. Con `runtime.device` `cpu` va casi igual de rápido (I6).

### Repetir el mismo audio

Con `seed`, el mismo texto da el mismo audio byte a byte (apartado 6). Sin
ella, cada ejecución da un audio algo distinto, pero de la misma duración.

---

## 9. Licencias de las voces

| Voz | Programa | Modelo | Notas |
|---|---|---|---|
| Carlfm y Davefx | `piper-tts` 1.8.0: GPL-3.0 o posterior | Davefx: CC0; Carlfm: dominio público (fichas de `rhasspy/piper-voices`) | — |
| Kokoro (Alex y Dora) | `kokoro` 0.9.4 y `misaki` 0.9.4: Apache-2.0; usan espeak-ng (dentro de `espeakng-loader`) y `phonemizer-fork`, GPL-3.0 o posterior, como este proyecto | `hexgrad/Kokoro-82M` (revisión `f3ff357`), con sus voces `em_alex` y `ef_dora`: Apache-2.0 | Permite uso comercial. Última versión del paquete: abril de 2025 |
| Chatterbox | `chatterbox-tts` 0.1.7: MIT | `ResembleAI/chatterbox` (checkpoint multilingüe v2): MIT | Permite uso comercial. **Proyecto retirado:** desde agosto de 2026 es un archivo de investigación sin mantenimiento ni arreglos. **Marca de agua:** cada audio lleva una marca de agua inaudible (Perth, de Resemble AI) que identifica la voz como generada por IA |

Los modelos y los entornos no se reparten con el proyecto: cada persona los
descarga al instalar ([INSTALL.md](INSTALL.md)).

---

## 10. Voces clonadas

Una voz clonada lee con el timbre de una persona a partir de una grabación
suya. La lee Chatterbox (apartado 7), con su mismo entorno y sus mismos ajustes.

**Uso responsable: clona solo tu propia voz o la de alguien que te haya dado su
permiso.** No la uses para hacerte pasar por otra persona ni para engañar. Cada
audio de Chatterbox lleva su marca de agua inaudible (Perth, apartado 9), que
el programa no quita.

### Cómo se añade

Cada archivo WAV de `assets/voces_clonadas/` es una voz. El nombre del archivo,
sin `.wav`, es su nombre: `Juan.wav` sale en el menú VOZ como «Juan (voz
clonada)», y así sale también en el registro (`Voz: Juan (voz clonada)`) y en el
resumen del vídeo. Basta con copiar la grabación: no hay que tocar ningún
archivo de configuración ni Python. Las grabaciones de la carpeta están en
Git con el proyecto: `Juan.wav` es la voz del propio autor del proyecto.

- **Grabación:** voz limpia de una sola persona, sin música ni ruido, de al
  menos 6 s (mejor 10 o más). Chatterbox toma el timbre de los primeros 10 s y
  el estilo de los primeros 6 s; con el resto solo afina la huella de la voz.
- **Menú:** las clonadas van delante de las de serie, por orden alfabético; la
  primera queda como «1.». Sin ningún WAV, el menú es el de siempre.
- **Antes de empezar** (justo después de los menús, antes de crear el
  proyecto), el programa comprueba que la grabación existe, que FFprobe la
  puede leer y que dura lo suficiente. Si no, para con un error que lo dice y
  nunca cambia de voz por su cuenta:

  ```text
  La grabación de la voz clonada «Juan» («assets/voces_clonadas/Juan.wav») dura 3,2 s y hace falta al menos 6 s de voz.
  Pon en «assets/voces_clonadas» una grabación WAV de voz limpia de al menos 6 s (lee su README.md) o elige otra voz en el menú VOZ. El programa no cambia de voz por su cuenta.
  ```

### Configuración (`config/cloned_voices.json`)

| Clave | Para qué sirve | Valor |
|---|---|---|
| `folder` | Carpeta de las grabaciones, relativa a la del proyecto y dentro de ella | `assets/voces_clonadas` |
| `audio_extension` | Extensión de las grabaciones (sin distinguir mayúsculas) | `.wav` |
| `menu_position` | `first`: delante de las voces de serie; `last`: detrás | `first` |
| `menu_label` | Cómo se muestra una voz clonada; `{name}` es el nombre del archivo | `{name} (voz clonada)` |
| `min_reference_seconds` | Duración mínima de la grabación | 6 |
| `voice` | El documento de voz (apartado 2) de todas las voces clonadas, sin `voice_id`, `display_name` ni `menu_order` (los da cada grabación). Tiene que declarar `pacing` y `loudness` | Chatterbox con los mismos `prosody` y `backend_options` que la voz de serie, salvo `segment_trim` (abajo) |
| `segment_check` | Cómo se comprueba cada trozo con Whisper después de leerlo (abajo, «Comprobación de cada trozo») | ver abajo |

Todas las claves son obligatorias. Un valor que no vale da un error CONFIG que
nombra el archivo y la clave. El programa pasa la grabación a Chatterbox como
`backend_options.reference.audio_path`; esa clave no se escribe a mano.

### Bordes de los trozos (CV1b)

La voz clonada recorta los bordes de cada trozo con su propio `segment_trim`:
−40 dB y 0,02 s como la de serie, pero `keep_seconds` **0,25 s** y
`min_sound_seconds` **0,05 s**. Con los valores de serie (0,1 y 0,15 s) se
comía palabras: la voz clonada separa las sílabas de los bordes con consonantes
suaves (la «p» y la «k» de «porque», la «s» final de «nosotros») por debajo de
−40 dB, y cada sílaba suelta duraba menos de 0,15 s y contaba como golpe. En la
prueba de CV1a se perdieron «Nues-» de «Nuestros», «-os» de «nosotros» y
«Por-» de «Porque». Igualar el volumen antes de recortar no lo arregla
(seguía comiéndose «nosotros», «Nikola» y «eléctrica»), y bajar el umbral
dejaría el siseo de −45 dB que Chatterbox deja tras algunos trozos.

### Comprobación de cada trozo (CV1c)

Con la voz clonada, Chatterbox a veces no se calla al terminar un trozo: mete un
sonido sin palabras (un gruñido o un murmullo, de hasta −11 dB) o vuelve a leer
parte del texto, a veces con palabras inventadas. El recorte de bordes no lo
quita porque es fuerte. Por eso, después de leer la voz y antes de igualar el
volumen, el programa escucha cada trozo con Whisper (el mismo modelo y las
mismas opciones que los subtítulos, `config/whisper.json`) y exige que **después
de la última palabra del texto del trozo no suene nada**:

- **Sonido sin palabras** tras la última palabra: se corta y se deja después de
  la palabra el mismo margen que el resto de trozos (`segment_trim.keep_seconds`,
  0,25 s). Si el sonido empieza antes de ese margen, se corta donde empieza y el
  margen se completa con silencio. Antes del corte hay un fundido de una ventana
  (0,02 s), para que no quede un clic. Las pausas entre trozos no cambian.
- **Palabras de más** (una frase repetida o inventada), un trozo en el que
  Whisper no oye nada, o un sonido pegado a la última palabra (un corte que no
  sería seguro): el trozo **se vuelve a leer con otra semilla**, hasta
  `max_rereads` veces. Si sigue mal, el programa para con un error en español
  que dice qué trozo y por qué, y nunca cambia de voz por su cuenta.
- **Frases que faltan** (CV1e): Chatterbox a veces lee la primera frase de un
  trozo y se salta las demás. Whisper debe oír cada palabra del texto del trozo:
  se comparan en orden las palabras oídas con las escritas, sin mayúsculas,
  signos ni tildes y con la misma tolerancia a errores pequeños de Whisper
  (`word_similarity`; una palabra oída partida en dos también cuenta). Si no se
  oyen más de `max_missing_words` palabras, el trozo se vuelve a leer igual que
  arriba; si tras `max_rereads` lecturas siguen faltando, el programa para con
  un error que dice el trozo y la frase que falta (`… no leyó bien el trozo 2
  de 4 en 4 lecturas (falta «Las conexiones neuronales…»; palabras sin oír:
  26)`). Nunca sigue con un audio incompleto. Vale para GUION, IMAGEN, VIDEO y
  el TRADUCTOR.

Dónde acaba la última palabra: Whisper dice qué palabra oída es la última del
texto (alineando palabra a palabra, con tolerancia a palabras mal oídas o
partidas en dos; si el final se repite, cuenta la primera vez que el texto queda
completo). El final exacto lo da el sonido: el último tramo por encima del
umbral que empieza antes del final que oye Whisper, uniendo silencios cortos
dentro de la palabra.

**Memoria de la GPU (8 GB):** nunca están los dos modelos a la vez. Chatterbox
lee todos los trozos en su proceso y termina (libera la GPU); después Whisper
oye todos los trozos en un solo proceso y termina; si hay que volver a leer,
Chatterbox lee juntos (una carga) todos los trozos que lo necesitan, y Whisper
los vuelve a oír.

**Tiempo que añade** (medido el 08-12-2026 con `Juan.wav`, el `VoiceBuilder` del
programa y Whisper `medium`): en una voz de 30 s, 14–27 s; en una de 60 s,
17–36 s. Cada vez que hay que volver a leer un trozo se suman unos 50–90 s
(cargar Chatterbox, leer el trozo y volver a oírlo). En 15 voces de prueba
(9 con ruido y 6 de 60 s con semillas nuevas) hubo que volver a leer en 4.

Con semilla en la voz, las nuevas lecturas usan la semilla + 1, + 2… (mismo
resultado en cada ejecución); sin semilla (lo normal en la voz clonada), una
semilla nueva al azar que queda apuntada en el registro. El registro apunta
también cada recorte (`Voz clonada, trozo 2 de 3: sonido sin palabras tras
«moderna.» (…)`) y el resumen (`Voz clonada comprobada con Whisper en … s: …`);
cada nueva lectura sale además en la terminal.

| Clave de `segment_check` | Para qué sirve | Valor |
|---|---|---|
| `max_rereads` | Cuántas veces, como mucho, se vuelve a leer un trozo (0–10) | 3 |
| `threshold_db` | Nivel a partir del que hay sonido (como `segment_trim`) | −40 |
| `window_seconds` | Ventana con que se mide el sonido | 0,02 |
| `word_gap_seconds` | Silencio más largo que puede haber dentro de la última palabra | 0,15 |
| `min_noise_seconds` | Sonido más corto que cuenta tras la última palabra | 0,05 |
| `max_word_overhang_seconds` | Cuánto puede seguir sonando la última palabra tras el final que oye Whisper; más, y el trozo se vuelve a leer | 0,5 |
| `word_similarity` | Parecido mínimo (0–1) entre la palabra oída y la escrita | 0,6 |
| `max_missing_words` | Palabras del texto de un trozo que pueden no oírse sin volver a leerlo (0–50) | 2 |
| `texts` | Textos del motivo («falta «{phrase}»; palabras sin oír: {count}») y del resumen («1 lectura de nuevo (faltaban palabras)») | ver el archivo |

Todas son obligatorias (error CONFIG que nombra la clave). Las voces de
`config/voice_configs/` no tienen esta comprobación. El resumen del registro
cuenta también las lecturas de nuevo por palabras que faltan (`4 trozos, 0
recortados, 1 lectura de nuevo (faltaban palabras)`).

### Una sola preparación por vídeo

El proceso de Chatterbox carga el modelo una vez y prepara la grabación una vez,
justo después de cargarlo; después lee todos los trozos con esa voz. (Si se le
pasara la grabación en cada trozo, la volvería a preparar en cada uno: 1–3 s
de más por trozo.)

### Volumen

Chatterbox copia también el volumen de la grabación: sin igualar, la voz clonada
salía unos 7 dB más baja que la de serie (−23,6 LUFS frente a −16,8 en CV0).
Por eso el documento de la voz clonada declara `loudness`, y `VoiceBuilder`
iguala la voz (FFmpeg `loudnorm`, dos pasadas) antes de publicar `voz.mp3`:

| Clave de `loudness` | Para qué sirve | Valor |
|---|---|---|
| `integrated_lufs` | Volumen al que se lleva la voz | −16,9 |
| `true_peak_dbtp` | Pico real máximo: nada se corta | −1,5 |
| `loudness_range_lu` | Margen de variación que `loudnorm` respeta | 11 |

El objetivo es el volumen de las voces de serie, medido el 07-12-2026 con el
`VoiceBuilder` del programa sobre el `voz.mp3` publicado de tres guiones de 30 s:
Chatterbox −16,9 LUFS, Piper Carlfm −17,0, Piper Davefx −15,5 (la mediana de
las cinco, −17,0). Kokoro Alex y Dora salen mucho más bajas (−26,3 y −26,7 LUFS)
y no se tocan.

En la práctica la voz clonada queda en **−17,8 a −18,1 LUFS, con el pico real
entre −1,3 y −1,5 dBTP** (12 guiones con `Juan.wav`): a 1 dB del objetivo, en
vez de los 7 dB de antes. No llega del todo porque la grabación de referencia es
muy dinámica (−27,5 LUFS con picos de −1 dBTP) y Chatterbox copia esa dinámica:
para subirla más sin cortar picos habría que comprimir la voz.

`loudness` es opcional en cualquier documento de voz; las voces de
`config/voice_configs/` no lo declaran y salen como siempre. El registro apunta
cuánto cambió: `Volumen de la voz igualado: -23,9 -> -18,3 LUFS (pico real -1,5 dBTP; …)`.

### En el TRADUCTOR (CV1d)

El TRADUCTOR ofrece las voces clonadas igual que GUION (delante, la primera
como «1.»; sin WAV, el menú de siempre) y la voz clonada lleva lo mismo que en
GUION, adaptado a sus frases:

- **Una carga y una preparación:** Chatterbox lee todas las frases en un solo
  proceso (`synthesize_many`) y prepara la grabación una vez.
- **Comprobación con Whisper:** después, un solo proceso de Whisper oye los
  trozos de todas las frases (`frase_003_trozo_001.wav`…); los que hay que
  volver a leer se leen juntos, con una carga. El registro nombra la frase:
  `Voz clonada, trozo 1 de 1 de la frase 2 de 6: …`. Chatterbox y Whisper
  nunca están a la vez en la GPU.
- **Volumen con una sola ganancia:** las frases se unen, se igualan juntas con
  `loudness` y se vuelven a separar en las mismas muestras (`loudnorm` no
  cambia la duración ni mueve el sonido). Igualadas una a una, cada frase
  subía lo que le dejaban sus propios picos: en la prueba de CV1d, de +3,3 a
  +9,6 dB, y quedaban 5,2 dB entre la más floja y la más fuerte; con una sola
  ganancia, 1,4 dB (Chatterbox de serie, 1,5 dB).

Prueba de CV1d (09-12-2026, `TRUMP.mp4`, 28 s, 6 frases): voz a −18,0 LUFS con
pico −1,4 dBFS; las 66 palabras que oye Whisper son las 66 del texto, sin ruido
fuera de las frases; ninguna frase desplazada y 0,02 s añadidos (con la de
serie, 0,95 s).

### Ritmo

Ritmo declarado en `voice.pacing`: **15,17 letras/s y 3,05 palabras/s**, medido
el 07-12-2026 con `Juan.wav`, el `VoiceBuilder` del programa (una carga del
modelo para todos los guiones), sin semilla, y la duración del `voz.mp3`
publicado, sobre 12 guiones reales de Ollama (los de I2: (c) y (d) de 30 y de
60 s de cada tema). Dos se dejaron fuera porque Chatterbox metió algo que no es
lectura: uno repitió la última frase (+1 s) y otro, unos 8 s de sonido sin
palabras. Con los 10 restantes, estimando cada guion con los demás, las letras
aciertan con un error medio del 4,2 % (ninguno fuera de ±10 %) y las palabras,
del 7,6 % (3 fuera). Con los 12, 14,72 letras/s.

- Lee algo más despacio que Chatterbox de serie (15,71 letras/s): un 3,5 %
  menos de media; con los mismos tres guiones de 30 s en la misma tarde, la
  clonada tardó entre un 15 y un 18 % más.
- El ritmo solo sirve para calcular cuánto texto pedir a Ollama en un guion por
  tema (y su reajuste). Las escenas y los subtítulos siguen, como con
  cualquier voz, los tiempos reales de la voz (Whisper).
- **Tiempo:** 801 s para los 12 guiones (unos 9 min 40 s de voz). **Memoria de
  la GPU:** unos 5 GB mientras dura el proceso.
- Chatterbox mete a veces sonidos que no son palabras o repite una frase (los
  dos guiones de arriba; en otros dos, 0,55 s tras la última palabra y 0,85 s
  en medio). Desde CV1c la comprobación de cada trozo (arriba) lo corta o
  vuelve a leer el trozo.
