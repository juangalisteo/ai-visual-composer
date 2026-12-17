# Arquitectura de AI Visual Composer

Este documento explica cómo está construido AI Visual Composer por dentro: qué
partes tiene, cómo viaja una ejecución desde el menú hasta el archivo final y
dónde vive cada responsabilidad.

Otros documentos:

| Para saber… | Documento |
|---|---|
| Cómo se usa el programa (menús, carpetas de entrada, resultados) | [START.md](START.md) |
| Cómo se instala | [INSTALL.md](INSTALL.md) |
| Cómo funcionan los perfiles de subtítulos (familias, modos, estilos y efectos) | [SUBTITLES.md](SUBTITLES.md) |
| Cómo se genera la voz y cuánto dura un guion | [VOICEOVER.md](VOICEOVER.md) |
| Qué ha cambiado y cuándo | [CHANGELOG.md](../CHANGELOG.md) |

---

## 1. Principios

- **El código implementa capacidades; la configuración declara entidades.**
  Python contiene los componentes fijos y las capacidades técnicas (preparar un
  guion, generar voz, transcribir, generar imágenes y clips, componer con
  FFmpeg…). Los formatos, las familias de subtítulos, los perfiles y sus valores
  se declaran en `config/` y se descubren leyendo sus carpetas. Un perfil o una
  familia nuevos que usen capacidades existentes no necesitan cambiar Python.
- **La identidad es técnica.** Un perfil se identifica por su clave
  (`OperationalProfileKey` o `SubtitleProfileKey`, [apartado 11](#11-identidad-y-perfiles)).
  `display_name` y las etiquetas de los menús solo sirven para mostrar; nunca
  deciden qué se carga ni qué se ejecuta.
- **El menú construye una petición completa antes de ejecutar.** Todo lo que el
  usuario elige viaja en una petición tipada (`ApplicationExecutionRequest`),
  no en variables de entorno ni en diccionarios sueltos.
- **Un coordinador por ruta.** La ruta estándar (GUION, IMAGEN, VIDEO), STUDIO,
  DISEÑO y TRADUCTOR tienen cada uno su coordinador; el despachador solo elige
  cuál.
- **Una sola frontera de errores.** Los errores se presentan en `main.py`, que
  decide el texto que ve el usuario y el código de salida.
- **Ejecución local.** Ollama, ComfyUI (Flux y Wan), las voces (Piper,
  Chatterbox y Kokoro), Whisper y FFmpeg se ejecutan en el propio equipo; sus modelos no forman parte del repositorio.
  Las llamadas a Ollama y a Wan no tienen tiempo límite, a propósito
  ([AGENTS.md](../AGENTS.md) §8).

---

## 2. Componentes y rutas

El menú principal ofrece los cinco componentes del producto:

```text
AI VISUAL COMPOSER

1. Guion
2. Imagen
3. Video
4. Studio
5. Traductor
```

| Componente | De qué parte | Qué produce |
|---|---|---|
| **GUION** | Un texto completo escrito por el usuario (`input/guion.txt`) | Un proyecto de Imagen o de Video con ese texto tal cual, o DISEÑO |
| **IMAGEN** | Un tema o una idea (`input/tema.txt`); la IA escribe el guion | Un vídeo hecho con imágenes generadas |
| **VIDEO** | Un tema o una idea (`input/tema.txt`); la IA escribe el guion | Un vídeo hecho con clips generados a partir de esas imágenes (imagen a vídeo, I2V) |
| **STUDIO** | Material propio ya grabado (vídeo, audio, SRT) en `input/studio/` | El vídeo terminado (subtítulos, audio nuevo, montaje, intro/outro) o un SRT |
| **TRADUCTOR** | Un vídeo ajeno en inglés (`input/traductor/`) | El vídeo doblado al español (con subtítulos si se piden), la voz en español sola y lo que se dice, frase a frase, en inglés y en español: dos SRT y un texto bilingüe |

GUION, IMAGEN y VIDEO comparten la **ruta estándar** ([apartado 5](#5-ruta-estándar-guion-imagen-y-video)).
Dentro de GUION, el destino «Diseño» abre **DISEÑO**
([apartado 7](#7-diseño)), que no es otro componente. STUDIO tiene su
propia ruta ([apartado 8](#8-studio)) y no usa la IA generativa. TRADUCTOR
también tiene la suya ([apartado 21](#21-traductor)): Whisper, Ollama y la voz
elegida; su petición no lleva perfil (los de STUDIO del vídeo final son fijos
por formato).

**DISEÑO no es la familia `design`.** La palabra aparece en dos sitios que no
tienen relación:

| Nombre | Qué es |
|---|---|
| **DISEÑO** | GUION → Diseño → Imagen o Video: genera una sola imagen o un solo clip a partir de una descripción visual directa |
| **Familia de subtítulos `design` (MODO CONCIENCIA)** | Una de las familias de perfiles de subtítulos; en el menú se llama «MODO CONCIENCIA» ([SUBTITLES.md](SUBTITLES.md#2-familias)) |

---

## 3. Flujo de ejecución

```text
python main.py
   ↓
main.py                      valida config/formats.json y config/fonts.json antes del primer menú
   ↓
RunController.run()          menús → ApplicationExecutionRequest (PROYECTO: «Eliminar output» borra en el momento)
   ↓
(Sobrescribir)               OutputManager().remove_project() borra solo output/<proyecto>/
   ↓
registro                     abre output/<proyecto>/registro.txt (app/shared/run_log.py)
   ↓
(ComfyUI pendiente)          GUION, IMAGEN, VIDEO y DISEÑO: borra lo apuntado en logs/comfyui_pendientes.json
   ↓
run_application(request)     app/core/start.py: elige el coordinador por el tipo de ruta
   ↓
StandardExecutionCoordinator | StudioExecutionCoordinator | DesignExecutionCoordinator | TranslatorExecutionCoordinator
   ↓
builders y servicios         guion, voz, subtítulos, storyboard, imágenes, clips, FFmpeg
   ↓
output/<proyecto>/…          artefactos y vídeo final
   ↓
resumen en la terminal
```

**La petición.** `RunController.run()` (`app/controllers/run_controller.py`)
recorre los menús con los selectores de `app/controllers/interaction/` y
devuelve una `ApplicationExecutionRequest` (`app/core/execution_request.py`):

| Campo | Contenido |
|---|---|
| `project_name` | Nombre del proyecto (menú PROYECTO) |
| `overwrite_project` | Si `output/<proyecto>/` ya existía y se eligió «1. Sobrescribir»: se borra esa carpeta (y nada más) antes de empezar. Tras «3. Eliminar output» es `False`: la carpeta ya no existe |
| `operational_profile_key` | `OperationalProfileKey` del perfil elegido (`None` en TRADUCTOR, que no usa perfiles) |
| `subtitle_profile_key` | `SubtitleProfileKey` elegida, o `None` si la ejecución no lleva subtítulos (en TRADUCTOR, el estilo de STUDIO elegido) |
| `route` | `StandardExecutionRequest`, `StudioExecutionRequest`, `DesignExecutionRequest` o `TranslatorExecutionRequest` |

Cada tipo de ruta comprueba sus datos al construirse; por ejemplo,
`StandardExecutionRequest` solo acepta los modos del menú MODO.

**PROYECTO con un nombre que ya existe.** `RunController.ask_project()` pide
el nombre y, si `output/<proyecto>/` ya existe, `ExistingProjectSelection`
(`app/controllers/interaction/existing_project_selection.py`) muestra «El
proyecto «X» ya existe.» con «1. Sobrescribir» (`overwrite_project`: lo borra
`main.py` al tener la petición completa), «2. Poner otro nombre» (vuelve a
pedir el nombre) y «3. Eliminar output». Esta pregunta una sola vez «¿Eliminar?»
con «1. Sí · 2. No», sin respuesta por defecto, y borra en el momento: con «Sí»,
`OutputProjects` (`app/managers/output_deletion.py`) borra todos los proyectos
de `output/`, y `clean_program_folders` vacía las carpetas del programa en
ComfyUI ([apartado 17](#17-clips-de-vídeo-i2v)); con «No», nada. Mientras la
carpeta del proyecto siga existiendo (respuesta «No», un archivo abierto o
`default_project`), vuelven las tres opciones; si ya no existe, la ejecución
sigue con ese nombre sin sobrescribir. `OutputProjects` nunca lista ni borra el
proyecto sin nombre (`DEFAULT_PROJECT_NAME` de `ProjectManager`,
`default_project`, sin distinguir mayúsculas) ni una carpeta que no esté
directamente dentro de `output/`. Cada proyecto se **renombra antes** de
borrarlo (al nombre de `deleting_folder`): Windows no deja renombrar una carpeta
con un archivo abierto, así que, si uno está abierto, no se borra nada y se dice
claramente (los ya renombrados recuperan su nombre). Si el borrado del
renombrado falla a medias, dice dónde queda lo que falta. Los textos están en
`config/existing_project.json` ([apartado 19](#19-perfiles-y-configuración)).
El menú principal solo tiene los componentes.

**«Volver».** Todos los menús numerados menos el principal llevan «Volver»
como última opción (texto: `back_label` de `config/menu_navigation.json`); no
lo llevan el menú de un proyecto que ya existe («Poner otro nombre» ya vuelve
al nombre) ni la confirmación «¿Eliminar?» (el «No» ya vuelve), ni las dos
preguntas de texto («Nombre:» y el orden de montaje). Hay una sola forma de
volver para todos (`app/controllers/interaction/back_navigation.py`): el
selector de `RunController` añade la línea y, si se elige, lanza `StepBack`;
`run()` guarda las respuestas dadas desde el menú principal (`AnswerReplay`:
la posición elegida en cada menú y, como un solo paso, el resultado de
PROYECTO y el del orden de montaje) y, al volver, recorre los menús otra vez
desde el principio contestando él mismo con todas menos la última, sin
mostrar nada. Así se ve otra vez el menú anterior con lo elegido antes; desde
el primer paso de un componente, el menú principal. Ningún menú sabe cuál es
su paso anterior y todos los menús van antes de generar nada, así que no hay
ninguno sin «Volver» por haber empezado ya el trabajo. «0» sigue cancelando
como siempre.

**El despachador.** `run_application(request)` (`app/core/start.py`) prepara el
`ConfigManager` con la clave operacional (y la voz elegida, en la ruta estándar)
y el `ProjectManager` del proyecto, y entrega la ruta a su coordinador:

| Tipo de ruta | Coordinador |
|---|---|
| `StandardExecutionRequest` | `StandardExecutionCoordinator` (`app/modules/standard/execution_coordinator.py`) |
| `StudioExecutionRequest` | `StudioExecutionCoordinator` (`app/modules/studio/execution_coordinator.py`) |
| `DesignExecutionRequest` | `DesignExecutionCoordinator` (`app/modules/design/execution_coordinator.py`) |
| `TranslatorExecutionRequest` | `TranslatorExecutionCoordinator` (`app/modules/translator/execution_coordinator.py`) |

**Los resúmenes.** Al terminar, la terminal muestra un resumen con los tiempos
de cada etapa:

- En la ruta estándar y en DISEÑO lo imprime `PipelineTelemetry.complete()`
  (`app/core/pipeline_telemetry.py`). El resumen estándar (`PipelineSummary`) se
  crea al **empezar** la ejecución, porque recoge avisos mientras se ejecuta: el
  coordinador pasa `summary.warnings` al ajuste de duración del guion
  (`ScriptDurationFit`), y la telemetría añade los de las métricas que no se
  pueden medir. Por eso no está en
  `app/cli/`: sacarlo de ahí cambiaría lo que devuelve la ruta estándar sin
  ningún cambio visible.
- En STUDIO, cada modo devuelve un resultado y `main.py` lo imprime con
  `print_studio_summary()` (`app/cli/studio_summary.py`), que elige el resumen
  por el modo de entrada (`StudioInputMode`).
- En TRADUCTOR, `main.py` lo imprime con `print_translator_summary()`
  (`app/cli/translator_summary.py`), con el mismo bloque que STUDIO.

**Los errores.** `main.py` es la única frontera: un `OperationalError` se
presenta con `ErrorPresenter` (`app/cli/error_presenter.py`); los errores de
entrada de STUDIO se muestran como `ERROR: …`; cualquier otro error se presenta
como error interno. Códigos de salida: `0` (correcto o cancelado), `1` (error) y
`130` (interrumpido con Ctrl+C).

---

## 4. Formatos

Un **formato** es el tamaño y la orientación del vídeo final. Hay dos:

| Formato (id) | En el menú | Orientación | Para qué redes sirve |
|---|---|---|---|
| `vertical` | Vertical 9:16 | `portrait` | Instagram Reels, TikTok, YouTube Shorts |
| `horizontal` | Horizontal 16:9 | `landscape` | YouTube (vídeo normal) |

La terminal no nombra ninguna red: solo «Vertical 9:16» y «Horizontal 16:9».

Cómo se declaran:

- **Las carpetas deciden qué formatos existen:** cada carpeta
  `config/profiles/<componente>/<formato>/` es un formato de ese componente.
- **`config/formats.json` describe cada formato** (`FormatCatalog`,
  `app/shared/format_catalog.py`):

  | Clave | Para qué sirve |
  |---|---|
  | `display_name` | Texto del menú FORMATO |
  | `order` | Posición en el menú (Vertical primero) |
  | `orientation` | `portrait` o `landscape`: al cargar un perfil, `ProfileResolver` rechaza un `video_style` cuyo ancho y alto contradigan la orientación |
  | `image_guidance` | Texto de formato que se añade al prompt de cada imagen |
  | `scene_seconds` | Cuánto dura cada escena del storyboard, en segundos: `min`, `target_min`, `target_max` y `max` ([apartado 15](#15-storyboard)) |

- Al arrancar, `main.py` comprueba que cada formato declarado tenga su carpeta
  de perfiles; si el catálogo está mal, el programa se para antes del primer
  menú.
- **El tamaño en píxeles no lo da el formato, sino cada perfil:**
  `video_style.width`/`height` en GUION, IMAGEN y VIDEO, y `studio.output` en
  STUDIO.
- Un formato nuevo que use capacidades existentes se añade con configuración:
  sus carpetas de perfiles, su entrada en `config/formats.json`, su texto en
  `prompts/formats/<formato>.txt` y, para VIDEO, su documento de Wan
  (`"kind": "video_component"`, como `wan_i2v_<formato>.json`). No hace falta
  tocar Python.

---

## 5. Ruta estándar: GUION, IMAGEN y VIDEO

`StandardExecutionCoordinator` ejecuta siempre las mismas etapas, en este orden,
y se detiene en la última que pide el modo elegido ([apartado 6](#6-modos-de-ejecución)):

| Etapa | Qué hace | Herramienta |
|---|---|---|
| Guion | GUION lee `input/guion.txt` tal cual; IMAGEN y VIDEO escriben un guion a partir de `input/tema.txt` | Ollama (solo IMAGEN y VIDEO) |
| Voz y audio | Locución y mezcla con la música elegida | La voz del menú VOZ: Piper, Chatterbox o Kokoro ([VOICEOVER.md](VOICEOVER.md)), y FFmpeg |
| Subtítulos | Transcribe la locución y ajusta el SRT al texto del guion y al perfil de subtítulos | Whisper ([SUBTITLES.md](SUBTITLES.md)) |
| Storyboard | Divide el guion en escenas visuales que terminan al final de una frase, con la duración `scene_seconds` del formato | Ollama |
| Imágenes | Una imagen por escena, con la CALIDAD DE IMAGEN elegida ([apartado 16](#16-imágenes)) | ComfyUI + Flux |
| Vídeo | IMAGEN compone el vídeo con las imágenes; VIDEO genera antes un clip por imagen | FFmpeg; VIDEO también ComfyUI + Wan |

- **Qué perfil se usa.** Cada componente usa su perfil operacional del formato
  elegido. En **GUION → Video** se usa el perfil de GUION para todo salvo los
  clips, que salen del único perfil operacional de VIDEO de ese formato; si en
  ese formato hubiera más de uno o ninguno, la ejecución se para con un error.
  Los subtítulos de GUION salen de los perfiles de subtítulos de GUION.
- **Duración.** Con un tema, la IA escribe un guion para la duración (`duration`)
  del perfil de IMAGEN o VIDEO. Con `input/guion.txt`, la duración la marca el
  propio texto. El cálculo está en [VOICEOVER.md](VOICEOVER.md).
- **Vídeo final.** Los modos «Proyecto completo» publican un único MP4 en
  `output/<proyecto>/video/<proyecto>.mp4`. Si se eligió INTRO / OUTRO, se añade
  sobre ese vídeo ya validado.

---

## 6. Modos de ejecución

El menú MODO de la ruta estándar ofrece:

| Modo (en el menú) | Id | Hasta qué etapa llega | Subtítulos | Pide CALIDAD DE IMAGEN, PROTAGONISTA, OVERLAYS e INTRO / OUTRO |
|---|---|---|---|---|
| Proyecto completo | `full` | Vídeo | Sí | Sí |
| Solo audio | `audio` | Voz y audio | No | No |
| Audio + subtítulos | `subtitles` | Subtítulos | Sí | No |
| Audio + subtítulos + storyboard | `storyboard` | Storyboard | Sí | No |
| Proyecto completo sin subtítulos | `full_without_subtitles` | Vídeo | No | Sí |

- «Proyecto completo sin subtítulos» solo aparece en **GUION**. Hace lo mismo
  que «Proyecto completo», pero sin generar ni pintar subtítulos: un único MP4
  sin texto, no una segunda versión del vídeo.
- Con un solo estilo en el formato (el horizontal) no hay menú de subtítulos: se
  usa ese y lo dice una línea ([SUBTITLES.md](SUBTITLES.md#1-perfil-de-subtítulos)).
- Los modos sin subtítulos no muestran el menú de subtítulos (FAMILIA → PERFIL)
  y su petición lleva `subtitle_profile_key = None`.

---

## 7. DISEÑO

DISEÑO parte de una descripción visual directa escrita por el usuario,
no de un guion narrado. Se entra por GUION → DESTINO → Diseño → Imagen o Video.

| Destino | Entrada | Etapas | Resultado |
|---|---|---|---|
| Diseño → Imagen | `input/guion_imagen.txt` | Interpreta la descripción (Ollama) → una escena → una imagen (ComfyUI + Flux) | Una sola imagen |
| Diseño → Video | `input/guion_video.txt` | Interpreta la descripción (Ollama) → una escena → una imagen → un clip (ComfyUI + Wan) | Un solo clip |

- `DesignExecutionCoordinator` comprueba que la descripción produzca
  **exactamente una escena**, y después una sola imagen o un solo clip.
- DISEÑO **no** genera voz, música ni subtítulos, y **no** compone un
  vídeo final: por eso solo pregunta el FORMATO, la CALIDAD DE IMAGEN y el
  PROYECTO.
- Reutiliza la generación de imágenes y de clips de la ruta estándar; no tiene
  una arquitectura de generación propia.

---

## 8. STUDIO

STUDIO termina material que el usuario ya tiene. No usa Ollama, ComfyUI, Flux
ni Wan, ni genera voz o storyboard. Whisper solo interviene en SOLO VIDEO y en
EXPORTAR SRT → TRANSCRIBIR. Todos sus modos, salvo TRANSCRIBIR (que no pide
formato), usan el perfil operacional STUDIO del formato elegido
(`OperationalProfileKey` con `component=studio`) y, cuando llevan subtítulos,
un perfil de subtítulos STUDIO (`SubtitleProfileKey`).

El menú ENTRADA ofrece seis modos (textos tal cual en la terminal). Qué hace
cada uno por dentro:

| Modo | Qué hace |
|---|---|
| `SOLO VIDEO` | Whisper transcribe el audio del vídeo y el SRT se adapta al perfil de subtítulos elegido antes de pintarlo |
| `SRT + VIDEO` | Pinta el SRT del usuario **tal cual** (siempre ORIGINAL): ni Whisper ni cambios de texto o de tiempos |
| `INTRO / OUTRO` | Añade una intro, un outro o ambos al vídeo |
| `MONTAJE VÍDEOS` | Une varios vídeos en el orden que se elige, con o sin transiciones, y sin subtítulos |
| `VIDEO + AUDIO \| SRT` | Sustituye el audio del vídeo por uno nuevo y, si hay SRT, lo pinta tal cual |
| `EXPORTAR SRT` | No genera vídeo: TRANSCRIBIR saca un SRT de un MP4 o MP3 con Whisper; CONVERTIR adapta un SRT al perfil de subtítulos elegido |

Qué archivo va en cada carpeta de `input/studio/`, cómo se eligen y qué
pregunta cada menú: [START.md, apartado 7](START.md#7-studio).

### Cómo se tratan los subtítulos en STUDIO

- **SRT + VIDEO pinta siempre el SRT tal cual.** No es una opción del menú: el
  perfil de subtítulos elegido solo aporta el aspecto (`render_style`) y, si lo
  declara, las mayúsculas (`cue_policy.text_case`). El orden, el texto y los
  tiempos de las líneas no cambian. Es así a propósito: si SOLO VIDEO transcribe
  mal una palabra, el usuario corrige el SRT y lo vuelve a pintar con SRT + VIDEO
  ([AGENTS.md](../AGENTS.md) §8). Los efectos por palabra reparten tiempos
  aproximados **dentro** de cada línea, sin tocar los tiempos del SRT
  ([SUBTITLES.md](SUBTITLES.md#8-tiempos-por-palabra-de-los-efectos)). Si junto
  al SRT está su archivo de palabras (`<SRT sin .srt>_palabras.json`, sufijo de
  `config/studio.json`), la palabra que suena usa esos tiempos de Whisper en
  cada línea cuyas palabras coinciden; las demás van por letras y la terminal
  avisa de cuántas (`StudioWordTimes.for_srt_video`).
- **VIDEO + AUDIO | SRT** trata su SRT igual que SRT + VIDEO, también con su
  archivo de palabras al lado (`run_video_audio_srt` pasa los tiempos a
  `StudioVideoAudioSrtService.render` como `subtitle_timing`).
- **SOLO VIDEO** guarda el SRT de Whisper y genera otro adaptado al modo de cue
  del perfil, que es el que se pinta. Junto a cada uno guarda el tiempo de cada
  palabra (`StudioWordTimes.save`); EXPORTAR SRT ➜ VIDEO: TRANSCRIBIR, también.

Archivos de subtítulos que quedan en `output/<proyecto>/subtitles/`:

| Archivo | Cuándo |
|---|---|
| `<proyecto>.srt` | Siempre que hay subtítulos: copia del SRT de partida (el de Whisper en SOLO VIDEO, el del usuario en SRT + VIDEO) |
| `<proyecto>_<modo>.srt` | SOLO VIDEO: el SRT adaptado al modo de cue del perfil (`<modo>` es su `cue_policy.mode`, p. ej. `single_line`); **es el que se pinta** |
| `<proyecto>_pintado.srt` | SRT + VIDEO y VIDEO + AUDIO \| SRT, siempre: el SRT tal cual, con las mayúsculas o minúsculas del perfil (`text_case`); **es el que se pinta** |
| `<proyecto>_palabras.json` y `<proyecto>_<modo>_palabras.json` | SOLO VIDEO (y el primero, EXPORTAR SRT ➜ VIDEO: TRANSCRIBIR): el tiempo de cada palabra que oyó Whisper, junto a su SRT |

Para corregir un vídeo de SOLO VIDEO se corrige `<proyecto>_<modo>.srt` (el que
se pintó), no `<proyecto>.srt`, y se pinta con SRT + VIDEO junto con
`<proyecto>_<modo>_palabras.json`, para que en las líneas no corregidas la
palabra que suena siga a su tiempo.

### Cada modo por dentro

- **Manda la imagen** (`MediaInfo.output_duration`, `app/shared/media_probe.py`).
  Un vídeo descargado o de móvil puede tener más o menos sonido que imagen, y
  el MP4 dura lo que su pista más larga. Si la pista de vídeo y la de audio de
  la entrada ya duran lo mismo dentro de
  `studio.output.validation.max_stream_duration_difference` del perfil
  (0,25 s), todo es como antes: la salida dura lo que el archivo. Si no, dura
  lo que **la pista de vídeo**: el sonido que falta se rellena con silencio al
  final (`apad`) y el que sobra se corta (`atrim` y `-t`); la imagen no cambia,
  y en SRT + VIDEO tampoco los tiempos del SRT. Lo usan el render base, la
  copia sin recodificar, MONTAJE VÍDEOS (cada clip), los recursos de INTRO /
  OUTRO, VIDEO + AUDIO \| SRT y el TRADUCTOR. Así la validación de las pistas
  solo salta ante un fallo de verdad.
- **Render base** (`StudioRenderService`, `app/modules/studio/render_service.py`):
  escala el vídeo al tamaño del perfil conservando su proporción (`scale` +
  `pad`, con bandas si no coincide), con el FPS, el códec y el audio del perfil.
  El audio original se queda a su volumen; la música, si se elige, se mezcla con
  el volumen y el limitador de `studio.music`. Si no hay subtítulos ni música y
  el vídeo ya cumple el formato de salida del perfil (las mismas comprobaciones
  que `StudioOutputValidator`, más píxeles cuadrados y pistas que ya duran lo
  mismo: una copia no puede rellenar ni cortar el sonido), **no se vuelve a
  codificar**: se copian su pista de vídeo y su primera de audio (`-c copy`, con
  los `movflags` del perfil) y la copia pasa la misma validación. Le pasa al
  montaje de MONTAJE VÍDEOS sin música y a INTRO / OUTRO con un vídeo que ya
  tiene el formato (antes, el vídeo entero se codificaba otra vez sin cambiar
  nada).
- **INTRO / OUTRO:** los recursos salen de
  `assets/videos/intro_outro/<formato>/intro/` y `…/<formato>/outro/` (carpeta
  local, fuera de Git). Solo se normalizan los que no son compatibles o cuyas
  pistas no duran lo mismo; después se unen con el vídeo principal sin volver a
  codificarlo (`-c copy`). Es el mismo catálogo que usa la ruta estándar.
- **MONTAJE VÍDEOS:** los clips que no encajan con el perfil se normalizan
  primero. Se unen sin volver a codificarlos solo si todos son compatibles,
  sus pistas ya duran lo mismo y tienen las pistas en el mismo orden (`concat`
  las une por su posición en cada archivo, y un vídeo de móvil suele guardar el
  sonido delante); si hay que normalizar alguno, también se normaliza el que
  tiene el sonido delante. Sin transiciones, se unen uno detrás de otro (`concat`); con
  transiciones, se encadenan con `xfade`, cuya duración es
  `studio.montage.transition_duration` del perfil. El audio de los clips sigue
  uno detrás de otro (sin fundido). Cada clip tiene que durar más que la
  transición.
- **VIDEO + AUDIO | SRT:** manda la duración del **vídeo** (con la regla de
  arriba: si el sonido propio del vídeo dura más que su imagen, la de la
  imagen; el menú y el render la miden igual). El audio original
  desaparece y suena el nuevo; si el audio nuevo es más corto que el vídeo, el
  menú AUDIO MÁS CORTO QUE EL VÍDEO ofrece rellenar el final con silencio o con
  música, o cortar el vídeo donde acaba el audio (`audio_tail_mode`
  `cut_video`: vídeo, audio, `-t` y validación usan la duración del audio). Por
  debajo de `video_audio_srt.audio_tail_margin_seconds` de
  `config/studio.json` (0,1 s) no pregunta ni rellena (el plan lleva
  `audio_tail_mode` `none`).
- **EXPORTAR SRT:** TRANSCRIBIR guarda `<proyecto>.srt`; CONVERTIR guarda
  `<proyecto>_<modo>.srt`. El SRT de partida no se modifica.

---

## 9. Entradas

| Entrada | La lee | Contenido |
|---|---|---|
| `input/guion.txt` | GUION | El texto completo que se va a narrar |
| `input/tema.txt` | IMAGEN y VIDEO | Un tema o una idea; la IA escribe el guion |
| `input/guion_imagen.txt` | DISEÑO → Imagen | La descripción visual de una imagen |
| `input/guion_video.txt` | DISEÑO → Video | La descripción visual de un clip |
| `input/studio/<modo>/` | STUDIO | Vídeos, audios y SRT de cada modo ([START.md, apartado 7](START.md#7-studio)) |
| `input/traductor/` | TRADUCTOR | El vídeo MP4 en inglés ([START.md, apartado 8](START.md#8-traductor)) |

- Los cuatro `.txt` están en el repositorio vacíos: el usuario escribe en ellos.
  Cómo evitar que sus cambios salgan en Git está en [INSTALL.md](INSTALL.md).
- STUDIO descubre sus archivos por extensión, no por nombre; cómo los elige:
  [START.md, apartado 7](START.md#qué-archivo-va-en-cada-carpeta). El
  contenido de `input/studio/` no se versiona; de `input/traductor/`, solo su
  README.

---

## 10. Salida

Cada ejecución escribe en `output/<proyecto>/`, donde `<proyecto>` es el nombre
dado en el menú PROYECTO (obligatorio). Si esa carpeta ya existe, el menú
pregunta «1. Sobrescribir», «2. Poner otro nombre» o «3. Eliminar output»; con
«Sobrescribir», antes de empezar se borra solo `output/<proyecto>/` (nunca otra
carpeta: un nombre como «..» no es válido); si algún archivo está abierto en
otro programa, la ejecución se para y lo avisa. «Eliminar output» borra todos
los proyectos tras «¿Eliminar?» «1. Sí», nunca `output/default_project`
([apartado 3](#3-flujo-de-ejecución)).

| Ruta | Contenido |
|---|---|
| `registro.txt` | Registro de la ejecución, con la hora de cada línea: todo lo que salió en la terminal y, además, las líneas técnicas que no salen en pantalla (`ProgressLogger.detail`: detalles del grafo de FFmpeg, transiciones, overlays, fundidos, de dónde salen los tiempos de los subtítulos y de las escenas, la salida de Whisper, la carga de la voz…). Lo abre `main.py` cuando ya se sabe el proyecto y lo cierra al acabar, también tras un error (el error queda escrito). Si no se puede crear, avisa y la ejecución sigue sin él |
| `scripts/guion.txt` | Guion usado |
| `audio/voz.mp3`, `audio/audio_final.mp3` | Locución y audio mezclado |
| `subtitles/` | SRT de la ruta estándar (`subtitulos.srt`) o de STUDIO ([apartado 8](#8-studio)) |
| `storyboard/storyboard.json` | Escenas |
| `images/images_manifest.json` e `images/` | Imágenes generadas y su manifiesto (con su carpeta `evidence/`) |
| `video_clips/video_clips_manifest.json` | Clips I2V (VIDEO y Diseño → Video) |
| `video/<proyecto>.mp4` | Vídeo final |
| `<proyecto>_en.srt`, `<proyecto>_es.srt`, `<proyecto>_bilingue.txt`, `<proyecto>_voz_es.mp3` | TRADUCTOR: las frases en inglés, su traducción con los mismos tiempos, las dos juntas y la voz en español sola; su vídeo doblado va a `video/` y sus SRT a `subtitles/` ([apartado 21](#21-traductor)) |

La ruta estándar crea siempre las seis carpetas (`scripts/`, `audio/`,
`subtitles/`, `storyboard/`, `images/` y `video/`); cada etapa llena la suya.
`video_clips/` solo aparece cuando se generan clips. `output/` está fuera de
Git: es espacio de trabajo y se puede borrar o regenerar.

Los números decimales que ve el usuario (la terminal, los resúmenes, los avisos
y los errores) llevan coma: «5,50 s». Todos pasan por una única función,
`screen_decimal` (`app/shared/screen_number.py`; `TimeFormatter` la usa para
los tiempos). Los archivos (JSON, SRT, ASS, manifiestos, las líneas técnicas de
`registro.txt`) y los comandos de FFmpeg siguen con punto.

---

## 11. Identidad y perfiles

Hay dos tipos de perfil, con claves separadas
(`app/shared/profile_identity.py`, `app/shared/subtitle_profile_identity.py`):

| Clave | Campos | Qué identifica |
|---|---|---|
| `OperationalProfileKey` | `component`, `format`, `profile_id` | Cómo produce un componente en un formato (voz, imágenes, vídeo, render STUDIO…) |
| `SubtitleProfileKey` | `component`, `format`, `profile_id`, `family` | Cómo se cortan y se ven los subtítulos |

- La familia pertenece solo a los subtítulos: no forma parte de la identidad del
  perfil operacional.
- Los perfiles operacionales viven en
  `config/profiles/<componente>/<formato>/`; los de subtítulos, en
  `config/profiles/<componente>/<formato>/<familia>/subtitulos/`.
- El menú pide primero el FORMATO (y con él el perfil operacional) y después,
  si el modo lleva subtítulos, FAMILIA → PERFIL (no, si el formato tiene un solo
  estilo).
- Cómo se cargan y validan los perfiles:
  [apartado 19](#19-perfiles-y-configuración). Familias, modos de cue y estilos:
  [SUBTITLES.md](SUBTITLES.md).

---

## 12. Guion

`ScriptOperation` llama a `ScriptPreparationService` (`app/modules/script/`),
que prepara el texto que se va a narrar y lo guarda en
`output/<proyecto>/scripts/guion.txt`. El origen del texto depende del
componente:

| Origen (`script_source`) | Componente | Qué hace |
|---|---|---|
| `manual` | GUION | Usa `input/guion.txt` tal cual. Si falta o está vacío, la ejecución se para con un error |
| `generated` | IMAGEN y VIDEO | Lee `input/tema.txt`, monta el prompt con `PromptEngine` (`app/core/prompt_engine.py`) y se lo pide a Ollama con `ScriptBuilder` |

- **El prompt** se monta con la plantilla `prompts/templates/script.txt` y
  archivos de `prompts/`: el tono (`prompts/tones/<tone>.txt`, según la clave
  `tone` del perfil), la tarea (`prompts/tasks/script.txt`), el formato
  (`prompts/formats/<formato>.txt`) y las reglas de idioma y restricciones
  (`prompts/rules/`). Incluye además las palabras que corresponden a la
  duración (`duration`) del perfil, como «unas N palabras; mejor algo más que
  menos» (marcador `{palabras}`; hasta A1 pedía «N palabras como máximo; es un
  límite estricto», que empujaba a quedarse corto con un margen sin tope por
  arriba); el cálculo está en [VOICEOVER.md](VOICEOVER.md). Lo que se añade al reintentar o al ajustar la
  extensión sale de `prompts/templates/script_retry*.txt` y
  `script_length*.txt` ([apartado 19](#19-perfiles-y-configuración)).
- **La respuesta se valida antes de usarla** (`ScriptOutputValidator`): se
  rechaza si trae Markdown, bloques de código, JSON, XML, encabezados del
  modelo, recuentos de palabras o comentarios. En ese caso `ScriptBuilder`
  repite la petición una vez, indicando el motivo; si la segunda respuesta
  tampoco vale, la ejecución se para con `InvalidScriptOutputError`. El guion
  nunca se recorta.
- **Duración (solo guion por tema).** El margen es `script.duration_margin` de
  `config/ai.json` ([apartado 19](#19-perfiles-y-configuración)); en el
  proyecto, la voz puede durar hasta un 10 % menos de lo pedido y, por arriba,
  sin tope (45 s o más para 50 s). **Se pide a Ollama una sola corrección de
  extensión**, en uno de estos dos momentos:
  1. Antes de la voz, con la duración estimada por letras (el `pacing` de la
     voz): si el guion se queda corto, se pide uno más largo y se queda el que
     más se acerca al margen.
  2. Si no hizo falta, después de la voz (`ScriptDurationFit`,
     `app/modules/standard/script_duration_fit.py`): se mide el `voz.mp3`; si
     dura menos del margen, se pide el guion reescrito más largo, se genera su
     voz y se queda el mejor de los dos (el que menos se sale del margen; si
     el ajuste sale mal formado, el primero).

  Si el guion final sigue corto, la terminal lo dice en una línea
  (ADVERTENCIA, también en AVISOS del resumen) y la ejecución sigue. Un guion
  escrito a mano (GUION) nunca se mide ni se ajusta.

---

## 13. Voz y música

```text
config/voice_configs/<voz>.json    documento de la voz (backend_key, modelo, idioma)
        ↓
TtsBackendRegistry                 elige el backend por su backend_key exacto
        ↓
backend de la voz                  PiperBackend, ChatterboxBackend o KokoroBackend:
                                   sintetiza un WAV en la carpeta de trabajo
                                   (workspace_dir de config/voice.json: tmp/voice)
        ↓
VoiceBuilder                       lo publica como audio/voz.mp3
        ↓
AudioMixer                         mezcla la voz con la música → audio/audio_final.mp3
```

- **Voces.** El menú VOZ lista los documentos de `config/voice_configs/` en el
  orden que declara su `menu_order` y con su `display_name` («Chatterbox
  (natural, GPU)», «Piper Carlfm (rápida, CPU)», «Piper Davefx (rápida, CPU)»,
  «Kokoro Alex (rápida, GPU)», «Kokoro Dora (rápida, GPU)»). Delante van las
  voces clonadas de `assets/voces_clonadas/` («1. Juan (voz clonada)»); la
  primera del menú es la voz por defecto.
  Qué declara cada documento y cómo se añade una voz:
  [VOICEOVER.md](VOICEOVER.md#2-documento-de-voz).
- **Backend.** `TtsBackendRegistry` (`app/modules/audio/`) solo resuelve claves
  técnicas exactas: nunca elige el backend por un nombre visible, un componente
  o un menú. Hay tres registrados: Piper (`PiperBackend`), que se ejecuta en el
  propio proceso de Python, y Chatterbox (`ChatterboxBackend`) y Kokoro
  (`KokoroBackend`), que se ejecutan en un proceso aparte con el Python de su
  entorno y terminan al acabar, dejando la GPU libre (`external_tts_process.py`,
  capacidad común para voces con entorno propio;
  [VOICEOVER.md](VOICEOVER.md#7-chatterbox-multilingual)). Un backend puede
  ofrecer además `synthesize_many` (varios textos con una sola carga del
  modelo; hoy, Chatterbox): `VoiceBuilder.build_many` lo usa si existe y, si
  no, lee texto a texto. GUION, IMAGEN y VIDEO leen el guion entero de una vez;
  el TRADUCTOR, sus frases con `build_many`.
  GUION, IMAGEN y VIDEO solo conocen `VoiceBuilder`. Si la voz falla, el
  programa para con un error que nombra la voz; nunca prueba otra.
- **Tiempos por palabra.** Piper no devuelve tiempos por palabra. El contrato
  neutro (`TtsWordTiming`) está preparado para un backend que sí los dé; hoy los
  tiempos de los subtítulos salen siempre de Whisper
  ([apartado 14](#14-subtítulos)).
- **Música.** El menú MÚSICA ofrece «Aleatoria» o «Sin música». Con
  «Aleatoria», `MusicSelector` elige al azar una categoría (cada subcarpeta de
  `assets/music/`) y una pista de ella. `AudioMixer` la pone en bucle por debajo
  de la voz, con entrada y salida suaves, y la corta a la duración de la voz;
  sin música, `audio_final.mp3` es una copia de `voz.mp3`.
- **Frecuencia de los MP3.** `voz.mp3` y `audio_final.mp3` se publican siempre
  a 44 100 Hz (`PUBLISHED_MP3_SAMPLE_RATE_HZ`, `app/modules/audio/`), sea cual
  sea la frecuencia de la voz de Piper, para que los editores de vídeo lean bien
  su duración.

Duración de la locución y ritmo de las voces: [VOICEOVER.md](VOICEOVER.md).

---

## 14. Subtítulos

La capa de subtítulos (`app/modules/subtitles/`) transcribe la voz, corta el
texto en líneas según el perfil de subtítulos elegido y prepara su pintado. La
referencia de familias, modos de cue, estilos y efectos está en
[SUBTITLES.md](SUBTITLES.md).

```text
audio/voz.mp3 + silencios que escribió la voz
    ↓
SubtitleBuilder            Whisper → SRT + JSON con los tiempos de cada palabra y esos silencios
    ↓
WhisperRepetitionFilter    quita las frases que Whisper inventa al final
    ↓
SrtOptimizer               texto del guion + tiempos de Whisper → líneas según cue_policy.mode
    ↓
subtitles/subtitulos.srt
    ↓
vídeo final                se pinta con el render_style del perfil (apartado 18)
```

- **Transcripción.** `SubtitleBuilder` lanza Whisper como proceso aparte
  (`python -m whisper`) con el modelo, el dispositivo y el idioma de
  `config/whisper.json` (en el proyecto, `medium`, `cuda` y `Spanish`) y el resto
  de opciones fijas en `WhisperTranscriptionConfig` (tiempos por palabra,
  umbrales, temperatura). En la ruta estándar
  transcribe la voz sin música (`voz.mp3`). En STUDIO, SOLO VIDEO y EXPORTAR SRT
  → TRANSCRIBIR usan el mismo `SubtitleBuilder`, tras sacar el audio del vídeo
  con FFmpeg (`ExternalMediaSubtitlePreparationService`).
- **Frases inventadas.** Al final de un audio, donde ya no hay voz, Whisper a
  veces repite una frase anterior. `WhisperRepetitionFilter` quita del SRT y del
  JSON un segmento solo si repite texto anterior y además se da una de estas
  dos situaciones: dura demasiado poco para haberse dicho (repetición en
  silencio), o va detrás de la última voz, en una zona que Whisper marca sin voz
  y con palabras de muy baja confianza (repetición sin voz). Lo avisa en la
  terminal y anota en el JSON cada segmento descartado con su motivo.
- **Voz real (SUB-T).** Whisper acierta qué se dice, pero no cuándo empieza
  una palabra tras un silencio (la estira hacia atrás) ni dónde acaba la voz
  antes de uno (la estira hacia delante), y con música o efectos debajo no los
  distingue de la voz. Tras Whisper y su filtro, `SubtitleBuilder` pasa el
  audio por un detector de voz (`SileroVoiceDetector`, Silero VAD,
  `config/voice_detection.json`) y `WhisperVoiceCorrection` corrige en un solo
  sitio el JSON y el SRT de Whisper (`policies/voice_timing.py`): ninguna
  palabra empieza más de `word_start_lead_seconds` antes de su voz ni acaba más
  de `word_end_margin_seconds` después; la que cruza un silencio se queda en el
  lado con más voz; un hueco corto con la voz seguida se cierra (sin
  parpadeo) y las pausas de verdad quedan vacías. Un segmento sin nada de voz y
  las frases de `invented_phrases` (la de Amara.org) se quitan, con un aviso en
  la terminal y el registro («AVISO: se ha quitado texto sin voz: «…»»). Una
  palabra suelta fuera de la voz no se quita: Whisper a veces la sitúa un poco
  lejos; se lleva junto a la voz. El JSON guarda `voice_regions` y, en cada
  palabra movida, sus tiempos de Whisper (`whisper_start`, `whisper_end`). Lo
  heredan GUION, IMAGEN, VIDEO, STUDIO SOLO VIDEO y EXPORTAR SRT → TRANSCRIBIR,
  y TRADUCTOR. STUDIO SRT + VIDEO y VIDEO + AUDIO | SRT no transcriben: pintan
  su SRT tal cual. Sin el modelo, el programa se para antes de lanzar Whisper
  con un error que dice qué falta ([INSTALL.md](INSTALL.md)).
- **Cada palabra en su momento (SUB-T2).** Whisper a veces pone una palabra
  tarde donde sí hay voz, o con 0 s, y un detector de voz no sabe qué palabra
  es. Antes de ajustar a la voz, `CtcWordAligner` (`config/word_alignment.json`)
  oye qué letra suena cada 20 ms con un modelo del idioma y coloca cada palabra
  de Whisper donde suenan sus letras (`policies/word_alignment.py`). Entre dos
  palabras puede haber sonido que Whisper no escribió (una palabra que se comió,
  una risa, un golpe) sin que empuje a la siguiente. Una palabra que no se oye
  clara (nota por debajo de `min_word_score`) solo se mueve si es como mucho
  `max_unsure_shift_seconds`; si no, y siempre si lleva cifras, se queda donde la
  puso Whisper, entre sus vecinas. Por eso los números que Whisper escribe con
  cifras pasan antes a palabras (NUM1, `policies/heard_numbers.py`). Una palabra oída con claridad cuenta como voz
  aunque Silero no la detecte bajo la música (se suma a `voice_regions`). El
  registro dice «Palabras colocadas por su sonido: N de M». Vale para lo mismo
  que SUB-T, en los idiomas con modelo (hoy, español).
- **Pausas de la voz.** En la ruta estándar la voz sabe dónde puso cada pausa:
  `PiperBackend` devuelve el inicio y el fin de cada silencio que escribe
  (`TtsSynthesisResult.pauses`, en segundos de `voz.mp3`), `VoiceBuilder` los
  deja en `last_pauses` y `SubtitleBuilder` los anota en el JSON como
  `voice_pauses`, sin tocar los tiempos de Whisper. Al leer el JSON,
  `SubtitleTimingResolver` saca las palabras de esos silencios: la que empieza
  antes y acaba dentro termina donde empieza el silencio, la que empieza dentro
  empieza donde acaba (si cae entera dentro, queda de duración 0 en ese punto)
  y la que lo cruza entero se queda en el lado donde tiene más tiempo. Así
  ninguna línea sigue en pantalla durante una pausa de la voz, ni en el SRT ni
  en el ASS. Sin `voice_pauses` (STUDIO, o una voz sin pausas) los tiempos son
  los de Whisper.
- **Redondeo de Whisper.** Whisper escribe a veces un tiempo con un error de
  redondeo: una palabra acaba en 27,720000000000002 s y la siguiente empieza en
  27,72 s. Al leer el JSON, `WhisperTimingParser` toma como redondeo un solape
  entre dos palabras seguidas de hasta `word_overlap_tolerance_seconds`
  (`config/whisper.json`, 1 ms) y hace que la segunda empiece donde acaba la
  primera. Un solape mayor es real y la transcripción se descarta como antes:
  el SRT se queda sin tiempos por palabra, el storyboard reparte el tiempo por
  letras y, en STUDIO, SOLO VIDEO y EXPORTAR SRT → TRANSCRIBIR se paran con un
  error.
- **Texto y tiempos.** En la ruta estándar manda el **texto del guion**: Whisper
  solo aporta los tiempos. `reconcile_timing_text` alinea palabra a palabra el
  guion con lo que oyó Whisper (`difflib.SequenceMatcher`, sin contar
  mayúsculas, tildes ni signos) y pone siempre las palabras del guion, con sus
  mayúsculas y signos. Una palabra igual, o cambiada por otra («quizás» por
  «quizá»), toma el tiempo de la de Whisper; un tramo con otro número de
  palabras («serie» por «ser y») reparte su tiempo entre las del guion en
  proporción a sus letras, solo en el tiempo con voz: se salta las pausas de la
  voz que caen dentro del tramo (`approximate_voiced_word_timings`,
  `policies/timing.py`); una palabra del guion que Whisper no oyó comparte el
  tiempo de la anterior (o de la siguiente, si la anterior cierra frase o
  párrafo), y una palabra que Whisper añade se quita. Si hay palabras del guion
  que Whisper no oye en el audio, `SrtOptimizer` lo avisa en la terminal y el
  registro («AVISO: el audio no dice N palabras del guion: «…»», textos en
  `config/unheard_script_words.json`, `policies/unheard_words.py`, CV1e) y los
  subtítulos se hacen igual. `SrtOptimizer` pasa el SRT por
  `SubtitleCueTransformer`, que crea el modelo de corte con `CueModelRegistry`
  según `cue_policy.mode` del perfil y aplica las mayúsculas si el perfil las
  pide. Los tiempos por palabra los lee `SubtitleTimingResolver` del JSON de
  Whisper (`subtitulos_whisper.json`); si no hay tiempos utilizables, el modelo
  trabaja solo con el SRT. Cómo corta cada modo:
  [SUBTITLES.md](SUBTITLES.md#4-cue_policy-cómo-se-corta-el-texto).
- **Pintado.** Según su `render_style`, un perfil se pinta de forma estática
  (filtro `subtitles` de FFmpeg con un estilo fijo) o dinámica (un ASS temporal
  con efectos, filtro `ass`):
  [SUBTITLES.md](SUBTITLES.md#6-pintado-estático-y-dinámico). Las fuentes salen
  de `assets/fonts/` y se declaran en `config/fonts.json` (nombre, alias,
  archivo y reserva). libass solo usa la instancia por defecto de una fuente
  variable, así que cada grosor que no sea ese va en su archivo fijo
  (Poppins SemiBold, Montserrat Medium y Black, Playfair Display SemiBold Italic); un nombre que no está en
  `assets/fonts/` lo busca entre las fuentes del sistema. `assets/fonts/` solo
  lleva fuentes (libass intenta abrir todo lo que hay): las licencias van en
  `assets/licenses/`.
- **Sombra suave y línea fina.** Dos capacidades genéricas del pintado
  dinámico, leídas del perfil y validadas por `SubtitleConfigLoader` (error
  CONFIG en español, `SubtitleStyleConfigError`): `shadow_blur` (cada diálogo
  lleva debajo una copia que solo deja ver su sombra, difuminada, en su propia
  capa) y `rule` (una línea encima de cada línea, con el texto colgado de
  arriba, colocada entre `margin_l` y `margin_r`, que exige).
  `AssSubtitleBuilder._decorated` las añade al final; sin ellas el ASS no
  cambia: [SUBTITLES.md](SUBTITLES.md#5-render_style-cómo-se-ve).
- **Encoger hasta caber.** Capacidad genérica del pintado dinámico
  (`render_style.shrink_to_fit`, error CONFIG): `ShrinkToFitLayout` mide cada
  línea con `FontMetricsEngine.row_extent` (anchos como los dibuja libass, con
  su contorno, su sombra y el difuminado) y, si no cabe en `max_lines` líneas,
  dentro del vídeo y fuera de las zonas `keep_out`, la pinta al mayor tamaño
  entero que cabe, no por debajo de `min_font_size` (`\fs` y el contorno en
  proporción, en `AssSubtitleBuilder._with_font_size`). Las zonas son datos: las
  de cada formato en `config/subtitle_safe_areas.json`, que
  `SubtitleProfileResolver.with_format_safe_areas` pone a un `shrink_to_fit` sin
  `keep_out` (un perfil puede declarar las suyas).
- **Palabras de 0 s de Whisper.** `AssSubtitleBuilder` pasa los tiempos de
  cualquier ruta por `with_time_for_untimed_words` (`policies/timing.py`): la
  palabra que empieza y acaba en el mismo instante recibe el hueco hasta la
  siguiente (o 1 ms), y su línea usa los tiempos de Whisper en vez de letras.
- **STUDIO** trata los subtítulos a su manera (SRT + VIDEO y VIDEO + AUDIO | SRT
  pintan el SRT tal cual): [apartado 8](#8-studio).
- Un modo de cue nuevo es una capacidad nueva: una clase en
  `app/modules/subtitles/modes/` y su entrada en `CueModelRegistry`. Un perfil o
  una familia nuevos que usen modos existentes son solo configuración
  ([apartado 19](#19-perfiles-y-configuración)).

---

## 15. Storyboard

`StoryboardBuilder` (`app/modules/storyboard/`) convierte el guion en escenas
visuales y las guarda en `output/<proyecto>/storyboard/storyboard.json`.

| Paso | Qué hace | Quién |
|---|---|---|
| Tiempos | Pone cada palabra del guion en su tiempo de la voz: los de Whisper, con la misma alineación que los subtítulos; sin Whisper («Proyecto completo sin subtítulos»), los reparte por letras saltando las pausas que escribió la voz | `StoryboardBuilder` |
| Escenas | Agrupa frases enteras en escenas de la duración `scene_seconds` del formato (ver abajo) | `segment_scenes` (`scene_segmenter.py`) |
| Descripción visual | Pide a Ollama, con respuesta JSON de esquema fijo, qué se ve en cada escena | `StoryboardAIBuilder` |
| Comprobación | Lee la respuesta y exige una descripción por escena | `StoryboardResponseParser`, `StoryboardValidator` |
| Unión | Junta el texto, la duración y la descripción de cada escena | `StoryboardComposer` |

**Cómo se cortan las escenas.** Siempre al final de una frase, en la mitad
del silencio entre las dos; la primera empieza en 0 y la última acaba con el
audio. Solo una frase que sola dura más de `max` se corta por dentro: tras una
coma (o `;`, `:`, una raya) y, si no tiene, entre dos palabras. Entre todas
las formas de cortar se elige la que, por este orden: deja menos segundos
fuera de `min`–`max`; corta menos veces dentro de una frase; y deja las
escenas más cerca de `target_min`–`target_max`. El texto de cada escena son
sus frases enteras y su duración queda en `storyboard.json` (`duration`).
En el proyecto, los dos formatos declaran `min` 4, `target_min` 5,
`target_max` 7 y `max` 8: escenas de unos 6 s, nunca de más de 8 salvo una
frase que no se pueda partir.

La descripción visual de cada escena se llama **Visual Truth**: lo que tiene que
verse, sin instrucciones para ningún backend. Sus campos son
`visible_subject`, `visible_action`, `visible_environment`, `time_context`,
`key_objects`, `spatial_relationships`, `continuity_links`, `abstract_source`,
`filmable_interpretation`, `visual_constraints` y `visual_truth_status`. El
prompt se monta con la plantilla `prompts/templates/storyboard.txt`: el texto
de cada escena (`storyboard_scene.txt`), el tono y el formato del perfil, la
tarea (`prompts/tasks/storyboard.txt`), los criterios de diseño del tono
(`prompts/criteria/storyboard/`) y el ejemplo de respuesta
(`storyboard_example.json`).

- **En inglés.** Ollama escribe en inglés todos los campos (salvo `scene` y
  `visual_truth_status`): Flux y Wan trabajan en inglés y así el prompt de la
  imagen no mezcla idiomas, sin otra llamada para traducir. El texto de cada
  escena (`text`) sigue siendo el del guion.
- `filmable_interpretation` es la imagen completa en una o dos frases (sujeto,
  acción, entorno, luz y atmósfera) y es lo que recibe Flux;
  `visual_constraints` se deja vacío.
- Los criterios piden no proponer objetos con letras (libros abiertos,
  periódicos, carteles, pantallas, etiquetas…) y mostrar sin letras lo que
  hable de leer o estudiar.
- **Con protagonista** («Personaje aleatorio» o «Mis personajes»). El prompt lleva al final el bloque
  `prompts/templates/storyboard_protagonist.txt` con la `description` del
  personaje (`{descripcion}`): las escenas cuyo texto habla de esa persona la
  muestran como sujeto principal, y cada escena lleva el campo
  `uses_protagonist` (verdadero o falso). El esquema fijo de la respuesta lo
  declara también: como prohíbe cualquier otro campo, pedirlo solo en el prompt
  deja a Ollama atascado dentro de un texto (pasó en J2: 3 h y 448 000
  caracteres). `StoryboardValidator` exige un verdadero o falso en cada escena
  y `storyboard.json` lo guarda. Con «Escena según el guion», el prompt, el
  esquema y las llamadas son los de siempre.

---

## 16. Imágenes

`ImageBuilder` (`app/modules/images/`) genera una imagen por escena del
storyboard, del tamaño `video_style.width` × `video_style.height` del perfil.
Cada escena recorre esta cadena:

```text
escena del storyboard (Visual Truth)
    ↓  StoryboardSceneAdapter            + el image_guidance del formato (config/formats.json)
Visual Intelligence                      análisis → razonamiento → síntesis
    ↓
EffectiveVisualBrief
    ↓  CinematicDirectionOrchestrator    composición, fotografía, luz, color, movimiento, continuidad
Prompt Translation                       plantilla de escena (prompts/image/scene.txt)
    ↓  ComfyUIAdapter + ImagePromptSystem    + identidad visual y reglas (prompts/image/)
ComfyUI + Flux                           config/comfyui_flux_workflow_api.json
    ↓
control de calidad                       ImageQualityFlowCoordinator
    ↓
images/scene_*.png + images/images_manifest.json
```

| Etapa | Dónde | Qué hace |
|---|---|---|
| Visual Intelligence | `app/visual_intelligence/` (`analysis/`, `reasoning/`, `synthesis/`) | Interpreta la escena: qué es importante, qué intención tiene, qué la une a las demás y qué conflictos hay. El resultado es un `EffectiveVisualBrief` |
| Dirección cinematográfica | `app/cinematic_direction/` y los directores de `app/*_direction/` | Convierte el brief en decisiones de composición, fotografía, luz, color, movimiento y continuidad |
| Traducción a prompt | `app/prompt_translation/` | Escribe la parte de la escena con la plantilla `prompts/image/scene.txt` (ver abajo); no reinterpreta la escena |
| Backend | `app/backend_adapters/`, `app/modules/images/backends/comfyui_backend.py` | Adapta el prompt a ComfyUI y lanza el workflow de Flux |

- **La escena.** La plantilla `prompts/image/scene.txt`
  (`{filmable_interpretation}, {visual_constraints}`) dice qué campos del
  storyboard forman la escena; admite `visible_subject`, `visible_action`,
  `visible_environment`, `time_context`, `key_objects`,
  `spatial_relationships`, `filmable_interpretation` y `visual_constraints`.
  Cada campo entra entero (sin partirlo por las comas ni recortarlo); un valor
  que ya dice otro no se repite; y los objetos con letras de
  `prompts/image/text_free_objects.json` se cambian por su sustituto visual
  («an open book» → «a closed leather-bound book with a plain cover»). A
  `visual_constraints` se le añade la guía de formato (`image_guidance`). Si la
  escena no cabe en el presupuesto del modelo, la ejecución se para: no se
  recorta. Sin plantilla, `PromptTranslator` compila fragmentos de todos los
  campos por prioridad (lo que hacía antes de I4).
- **Identidad visual y reglas.** `ImagePromptSystem` añade a cada prompt la
  identidad visual del tono (`prompts/image/identity/`), sin las partes que la
  escena ya dice, y las reglas comunes de `prompts/image/rules.json`: las de
  personas o de escenas sin personas (con sus palabras clave, en inglés y
  español), la dirección por tipo de escena (arquitectura, objeto simbólico,
  anatomía, energía, geometría) y la de no poner texto.
- **Semilla (PRV).** `images.seed_mode` del perfil decide. Con `"random"`
  (el de los perfiles del proyecto) cada vídeo de GUION, IMAGEN y VIDEO saca
  **una** semilla al empezar (`app/modules/images/run_seeds.py`) y de ella
  salen las demás: la escena N (Flux o Kontext) usa semilla + N, el retrato del
  protagonista la semilla (escena 0), los reintentos del control de calidad
  parten de ella y el clip de Wan de la escena N usa semilla + N. Así dos
  vídeos del mismo guion son distintos, y la misma semilla repite un vídeo.
  Con `"fixed"`, como antes: la escena N usa `images.seed` + N, el retrato el
  `reference_seed` de su personaje, los reintentos sus propias semillas y Wan
  lo que diga su documento (`seed_mode`). Otro valor es un error CONFIG. La
  semilla sale en la terminal y en el registro («Semilla del vídeo»), en el
  resumen («Semilla») y en el manifiesto de imágenes (`seed` de cada escena,
  la de la imagen aceptada); el de clips ya guardaba la suya. DISEÑO no la usa:
  sus imágenes siguen con `images.seed` + N.
- **Calidad de imagen.** Toda ruta que genera imágenes (GUION, IMAGEN y VIDEO
  en «Proyecto completo», con o sin subtítulos, y DISEÑO) pregunta CALIDAD DE
  IMAGEN. Los modos están en `image_quality` de `config/comfyui.json`
  ([apartado 19](#19-perfiles-y-configuración)) y la petición lleva su `id`
  (`image_quality`). Antes de la primera imagen, `ImageBuilder` toma el modo
  (sin elección, el de `default`), comprueba que exista su LoRA (si no, error
  CONFIG antes de generar nada) y se lo pasa al backend. El backend pone en el
  workflow los `steps` del modo y, si el modo lleva LoRA, añade un nodo
  `LoraLoaderModelOnly` (viene con ComfyUI) entre `UNETLoader` y los nodos que
  usaban su modelo (`ModelSamplingFlux`). **Normal** (20 pasos, sin LoRA)
  manda a ComfyUI exactamente el mismo workflow que antes de J1. **Rápida**
  (8 pasos, `FLUX.1-Turbo-Alpha` con fuerza 1, lo medido en J0a) tarda unas
  2,2 veces menos por imagen en el portátil de 8 GB (41 s frente a 93). La
  semilla no cambia entre modos, pero **la imagen rápida no es la misma que la
  normal**: la composición puede cambiar (en J0a, una mujer pasó a ser un
  hombre) y la LoRA sobre pesos fp8 no repite del todo la imagen (difiere en el
  0,4 % de los píxeles entre dos ejecuciones). Turbo-Alpha tiene la misma
  licencia que Flux dev. El resumen dice «Calidad de imagen» y el registro, los
  pasos y la LoRA.

- **Protagonista (J2).** Con un personaje de «Mis personajes» la petición lleva
  el `id` del personaje (`protagonist`) y el coordinador comprueba, antes de nada, que
  existan el workflow de Kontext, su modelo y el retrato declarado (si no,
  error CONFIG). Antes de la primera escena, `ImageBuilder` hace el retrato de
  referencia con Flux (`prompts/image/protagonist_reference.txt` con la
  `description`, semilla `reference_seed`, la calidad de imagen elegida) y lo
  guarda como `images/protagonista.png`; si el personaje declara
  `reference_image`, usa esa imagen. Las escenas que el storyboard marcó con
  `uses_protagonist` pasan por la misma cadena y el mismo control de calidad,
  pero la imagen la genera **Flux Kontext** (`KontextBackend`,
  `app/modules/images/protagonist.py`) con el workflow
  `config/comfyui_flux_kontext_workflow_api.json` (`LoadImage` del retrato →
  `FluxKontextImageScale` → `VAEEncode` → `ReferenceLatent`) y la instrucción
  `prompts/image/protagonist_kontext.txt`: la `filmable_interpretation` de la
  escena, el `subject` y la `identity` del personaje, y que no mire a cámara ni
  sonría ni copie la pose ni el encuadre del retrato (lo mejor del ensayo de
  J2; Kontext abre los planos cortos). El modelo, los pasos y la guía salen de
  `config/protagonist.json`: Kontext no cambia con CALIDAD DE IMAGEN. El
  retrato se copia a la entrada de ComfyUI (`input/aivc_kontext/<trabajo>/`)
  solo mientras se genera cada escena. El manifiesto guarda en esas escenas la
  instrucción enviada y `protagonist` (personaje y retrato). Las demás escenas van con Flux como siempre. En el portátil
  de 8 GB, ~170 s por escena de Kontext frente a ~90 s de Flux.
- **Menú PROTAGONISTA (OUT).** Sale de `menu` de `config/protagonist.json`,
  en su orden y con sus textos: «1. Escena según el guion» (`none`: la
  petición sin protagonista; cada escena dibuja lo que pida el guion),
  «2. Personaje aleatorio» (`new_per_video`, abajo) y «3. Mis personajes»
  (`characters`), que abre la lista de las fichas de `characters` (con su
  `display_name`) y «Volver» (el de todos los menús, [apartado 3](#3-flujo-de-ejecución)). Si no hay ninguna, dice `empty_message` («Aún no
  hay personajes guardados.») y vuelve a preguntar PROTAGONISTA. La lista
  puede estar vacía (hoy tiene «Hombre», «Mujer», «Alma» y «Juan», cada uno
  con su `reference_image` en `assets/personajes/`, versionada con el
  proyecto; con retrato, `reference_seed` es opcional). El resumen dice siempre «Protagonista»: la
  opción y, con una persona, quién («Personaje aleatorio · Hombre de unos 40
  años con cicatriz»).
- **Personaje aleatorio (PRV).** Con «Personaje aleatorio» la petición lleva
  `new_protagonist` y el coordinador comprueba
  Kontext antes de nada; con el guion listo, `NewProtagonistWriter`
  (`app/modules/images/new_protagonist.py`) le pide a Ollama
  (`protagonist` de `config/ai.json`, sin tiempo límite) una ficha con
  `display_name` (español) y `subject`, `description` e `identity` (inglés),
  con el prompt `prompts/image/protagonist_new.txt`: el guion, un punto de
  partida del reparto (una persona y una edad de `new_per_video.casting`, que
  elige la semilla del vídeo; sin él, Ollama tiende a dar siempre el mismo tipo
  de persona) y las descripciones de los personajes fijos, a los que no se
  debe parecer. El esquema de la respuesta declara y exige los cuatro campos.
  Ollama recibe la semilla del vídeo (+1 en cada intento), así que la misma
  semilla pide la misma persona. Si tras `new_per_video.max_attempts` intentos no hay una
  ficha válida (JSON, los cuatro textos, una `description` distinta de las
  fijas), la ejecución se para con un error VALIDATION: **nunca** pasa a un
  personaje fijo ni a «Escena según el guion». La ficha se guarda en `images/protagonista.json`
  (con la forma de las de `config/protagonist.json`: copiarla allí conserva a
  esa persona) y sale en la terminal y en el registro («Personaje aleatorio:
  …», tras «INVENTANDO EL PERSONAJE»); luego todo sigue como
  con un personaje fijo (retrato con la semilla del vídeo, Kontext).
- Ollama no interviene en estas etapas: la imagen parte solo de la Visual
  Truth del storyboard.
- **Control de calidad.** Cada imagen pasa por `ImageQualityFlowCoordinator`
  (`app/visual_quality/`). Comprueba que el archivo exista y no esté vacío y,
  con NudeNet en local (modelo en `models/`), que no haya desnudos; las demás
  comprobaciones de `default_product_quality_checks()` solo fallan si reciben
  una señal explícita. Si una imagen falla, se vuelve a generar; si tras los
  intentos sigue fallando, la ejecución se para y pide revisión manual.
  Ningún resultado rechazado llega al manifiesto.
- **Evidencias.** Cada etapa deja su resultado por escena en
  `images/evidence/`, para poder rastrear de dónde sale cada prompt.

---

## 17. Clips de vídeo (I2V)

En VIDEO (y en GUION → Video) cada imagen se convierte en un clip con Wan
(imagen a vídeo, I2V). Lo hace `generate_video_clips()`
(`app/modules/video_component/clip_batch.py`) con `VideoComponentBuilder`:

```text
imagen de la escena + su Visual Truth
    ↓  SourceImageAnalyzer        qué hay en la imagen
    ↓  MotionIntentBuilder        qué movimiento pide la escena (prompts/video/motion.json)
    ↓  VideoPromptTranslator      prompt de vídeo y negativo (prompts/video/wan*.txt)
    ↓  ComfyUIVideoAdapter        workflow config/comfyui_wan22_ti2v_i2v_workflow_api.json
ComfyUI + Wan
    ↓
video_clips/scene_NNN.mkv + video_clips/video_clips_manifest.json
```

- **Parámetros.** Salen del documento Wan del formato
  (`config/profiles/video/<formato>/wan_i2v_<formato>.json`,
  `"kind": "video_component"`): tamaño de generación, número de fotogramas, FPS,
  semilla, muestreo y `progress_interval_seconds`. Con `images.seed_mode`
  `"random"` del perfil, el clip de la escena N usa la semilla del vídeo + N
  ([apartado 16](#16-imágenes)); si no, la de este documento. Si en un formato hay más de
  uno o ninguno, la ejecución se para con un error.
- **Movimiento.** `MotionIntentBuilder` elige uno de tres niveles (`subtle`,
  `normal`, `intense`) con las palabras clave de `prompts/video/motion.json`:
  una palabra de quietud en la acción o la interpretación de la escena
  («sits», «contempla»…) o una restricción visual estática («static
  composition», «sin movimiento»…) da `subtle`; si no, una de acción intensa
  («runs», «explota»…) da `intense`; otra acción cualquiera, `normal`; sin
  acción, `subtle`. Cada nivel declara allí su movimiento de cámara, intensidad,
  estabilidad y ritmo, que entran en el prompt de Wan con las restricciones de
  conservar y evitar del mismo archivo y, por cada campo de la escena, la línea
  de `motion_storyboard_field.txt` (`{campo}`, `{valor}`). Delante van las
  restricciones de estabilidad de la imagen de origen, que `SourceImageAnalyzer`
  lee de `source_stability_constraints` del mismo `motion.json`.
- **Escenas con personas (J2).** Una cara pequeña cambia a lo largo del clip
  al tamaño de siempre (J0b). Si el documento Wan declara `people`, las
  escenas con personas se generan con su `generation` (en vertical, 576×1024
  en vez de 448×800; ~240 s por clip frente a ~135 s en el portátil de 8 GB).
  Una escena tiene personas si el storyboard marcó en ella al protagonista o si
  su `visible_subject` o su `filmable_interpretation` nombran a una persona con
  las palabras `human_subject_cues` de `prompts/image/rules.json`. **Plan B:**
  si a ese tamaño Wan se queda sin memoria (error `OUT_OF_MEMORY` de ComfyUI),
  la terminal lo avisa y esa escena va con su imagen y un zoom suave
  (`out_of_memory_fallback`: zoom de 1,00 a 1 + `zoom_amount`, escala interna
  `internal_scale` y `fps`; FFmpeg `zoompan` de `MotionBuilder`), tan largo como
  el clip de Wan; cualquier otro error para la ejecución como siempre. Sin
  `people` (el horizontal, de momento), todo sigue igual
  (`app/modules/video_component/people_clips.py`).
- **Progreso.** Mientras Wan genera un clip, la terminal escribe
  «Clip 2/3 · 1 min 30 s» cada `progress_interval_seconds` (30 s) y, al acabar,
  «Clip 2/3 listo · …». Solo informa: no cambia la espera ni los tiempos de Wan.
- **Manifiesto.** `video_clips_manifest.json` guarda, por escena, el clip y cómo
  se generó (prompts, semilla, fotogramas…) con `"kept": true`. Tras montar el
  vídeo final, los `.mkv` (FFV1, sin pérdida y pesados) se borran y su entrada
  pasa a `"kept": false`: el manifiesto sigue diciendo qué se generó, pero no
  apunta a un clip que ya no existe. Montar otra vez desde ese manifiesto da un
  error claro («… se borró tras el render del vídeo final…»). DISEÑO → Video no
  borra su clip.
- **Salida sin pérdida.** Con `delivery.intermediate_output` = `lossless_ffv1`,
  los fotogramas que devuelve ComfyUI se guardan como un clip FFV1 (`.mkv`). Esos
  clips son intermedios: se borran cuando el vídeo final se ha publicado bien.
- **Limpieza de ComfyUI.** Cada clip deja en ComfyUI la copia de su imagen
  (`input/wan_i2v/<trabajo>/`) y sus fotogramas (`output/aivc_wan_lossless/<trabajo>/`),
  y cada imagen de Flux su PNG (`output/aivc_flux/<trabajo>/`). Con
  `cleanup_after_copy` de `config/comfyui.json` (activado), en cuanto se han
  copiado al proyecto se borra la carpeta de ese trabajo y las carpetas vacías
  que creó encima; nada más de ComfyUI. Si ComfyUI aún tiene abierto un
  archivo, el borrado se reintenta (`retry_attempts` veces, con
  `retry_wait_seconds` entre una y otra); si aun así falla, la carpeta se
  apunta en `pending_file` sin aviso en pantalla y la ejecución sigue. Lo
  apuntado se borra al empezar el siguiente vídeo con ComfyUI (`main.py`,
  `clean_pending`, antes de GUION, IMAGEN, VIDEO y DISEÑO) o con «Eliminar
  output» de PROYECTO; solo lo que esté dentro de las carpetas del programa
  (`program_folders`). Si tampoco se puede entonces, un aviso corto
  («… sigue en uso. Puede borrarlo a mano.») y sigue apuntado. Solo si no se
  puede apuntar, el aviso de antes. «Eliminar output», además, vacía las
  carpetas del programa (`clean_program_folders`: `aivc_flux` y
  `aivc_wan_lossless` de `output/`, `wan_i2v` y `aivc_kontext` de `input/`).
  Los reintentos no tocan Ollama ni Wan
  ([apartado 19](#19-perfiles-y-configuración)).
- DISEÑO → Video usa el mismo `VideoComponentBuilder` para su único
  clip ([apartado 7](#7-diseño)).
- La llamada a Wan no tiene tiempo límite, a propósito
  ([AGENTS.md](../AGENTS.md) §8).

---

## 18. Composición del vídeo final

`VideoBuilder` (`app/modules/video/`) monta el MP4 final con un único comando
FFmpeg. Usa `audio/audio_final.mp3`; cada escena dura lo que dice su
`duration` del storyboard (la última acaba con el audio). Si alguna escena no
la tiene o no suman la duración del audio (DISEÑO), el audio se reparte a
partes iguales. Las mismas duraciones (`scene_spans`) valen para todo: cada
imagen fija entra en FFmpeg con la duración de su escena más su fundido (la
última, sin fundido), y el movimiento, el recorte y los fundidos usan esas
mismas. Hasta J1 la imagen entraba con la duración media y, con escenas
desiguales, la pista de vídeo se acababa en la primera escena larga. El grafo de filtros se construye por etapas, siempre en este
orden:

| Etapa | Qué hace | Clave del perfil (`video_style`) |
|---|---|---|
| Movimiento | Imagen fija: zoom o desplazamiento (`zoompan`). Clip I2V: se alarga hasta la duración de la escena (ver abajo); no lleva movimiento añadido | `motion` (solo se lee si el montaje lleva imágenes fijas: los perfiles de guion e imagen lo declaran; el de vídeo, que solo monta clips, no) |
| Transiciones | Une las escenas con una transición (`xfade`) del tipo y la duración del perfil | `transitions` |
| Overlays | Superpone vídeos de `assets/videos/overlays/<categoría>/` con mezcla y opacidad | `overlays` |
| Efectos visuales | Otra capa de vídeos superpuestos, de `assets/videos/visual_effects/` | `visual_effects` |
| Fundido | Fundido de entrada y de salida del vídeo completo | `fade` |
| Subtítulos | Pinta el SRT con el perfil de subtítulos ([apartado 14](#14-subtítulos)); no existe en «Proyecto completo sin subtítulos» | — |

- **Clips I2V.** Un clip de Wan dura menos que su escena. Dentro del mismo
  grafo, `I2VClipTransform` lo reproduce hacia delante y hacia atrás sin repetir
  los fotogramas de los extremos, lo repite lo necesario, lo corta a la duración
  exacta de la escena y lo ajusta al tamaño del perfil. No se vuelve a generar.
- **Overlays.** El menú OVERLAYS («Sí» / «No») decide si la etapa se aplica.
  Con «Sí», `OverlaySelector` elige carpeta (categoría) y archivo según el
  perfil: al azar, con pesos y, si hay alternativa, sin repetir el archivo ni la
  categoría de la escena anterior. El texto de la escena no interviene.
- **Efectos visuales.** Tienen la misma forma que los overlays, pero se activan
  solo con `visual_effects.enabled` del perfil.
- **Mezcla de las capas.** El modo `normal` superpone la capa con su
  transparencia. Los demás (`screen`, `add`, `lighten`, `overlay`) no son
  lineales: sobre los planos YUV mezclarían también el color y teñirían la
  imagen (de morado, con los overlays oscuros). Por eso `LayerCompositor` pasa
  la imagen y la capa a `layer_blend.pixel_format` de `config/video.json`
  (`gbrp`, RGB) antes de mezclarlas y vuelve después al `video.pixel_format`
  del perfil, con las opciones de escalado de `layer_blend.scale_flags`
  (`accurate_rnd+full_chroma_int`: con las de serie, cada ida y vuelta
  oscurece un poco la imagen). Sin el archivo o una clave, error CONFIG con la
  ruta.
- **Validación.** El render se escribe primero en un archivo temporal; después
  `VideoValidator` comprueba que su duración no se aleje de la del audio más de
  `validation.max_duration_difference` del perfil (0,2 s) y que **la pista de
  vídeo y la de audio** tampoco se alejen más de
  `validation.max_stream_duration_difference` (0,25 s): un MP4 dura lo que su
  pista más larga, así que la duración del archivo sola no ve un vídeo que se
  queda congelado o en negro. Si no cuadran, error claro («La pista de vídeo
  del vídeo generado dura 5,60 s y debía durar 15,40 s.»). Solo entonces se
  publica como `video/<proyecto>.mp4`. Lo mismo vale para el vídeo final de
  INTRO / OUTRO y para todo lo que publica STUDIO (incluido MONTAJE VÍDEOS),
  con `studio.output.validation.max_stream_duration_difference` de su perfil;
  los vídeos intermedios (clips normalizados) solo miran la duración del
  archivo. Las dos claves son obligatorias (error CONFIG si faltan).
- **INTRO / OUTRO.** Si se eligió, `IntroOutroComposer` añade la intro y el
  outro al vídeo ya validado.
- **Diagnóstico.** Cada render deja `video/ffmpeg_diagnostics.json` con el
  comando y el resultado; si FFmpeg falla, el error remite a ese archivo.

---

## 19. Perfiles y configuración

Todo lo que cambia entre ejecuciones está en `config/` y `prompts/`:

| Ruta | Contenido |
|---|---|
| `config/formats.json` | Los formatos ([apartado 4](#4-formatos)) |
| `config/fonts.json` | Las fuentes de los subtítulos: por cada una, su archivo en `assets/fonts/`, sus alias y, si la tiene, su reserva (otra fuente del catálogo, un solo nivel) |
| `config/ai.json` | Ollama: modelo, cuánto tiempo queda cargado y, por tarea (guion, storyboard y la protagonista nueva, `protagonist`), modelo, razonamiento y opciones (ver abajo) |
| `config/whisper.json` | Whisper: modelo, dispositivo, idioma, tolerancia del redondeo de los tiempos por palabra y carpetas de las cachés de Triton y de CUDA (ver abajo) |
| `config/voice_detection.json` | Detector de voz tras Whisper (SUB-T): `model_path` (Silero VAD, `models/vad/silero_vad.onnx`), cómo lee el modelo (`sample_rate`, `window_samples`, `context_samples`), cuándo hay voz (`speech_threshold`, `silence_threshold`, `min_speech_seconds`, `min_silence_seconds`, `speech_pad_seconds`), cuánto puede adelantarse o quedarse una palabra (`word_start_lead_seconds`, `word_end_margin_seconds`), qué huecos se cierran (`bridge_max_gap_seconds`, `bridge_max_silence_seconds`) y las frases que Whisper inventa (`invented_phrases`). Todas obligatorias: si falta una, error CONFIG que nombra el archivo y la clave |
| `config/word_alignment.json` | Alineador de palabras tras Whisper (SUB-T2): `languages` (por idioma, como lo nombra Whisper, `model_path` y `vocab_path`, dentro del proyecto), `threads`, cómo lee el audio (`sample_rate`, `frame_samples`, `window_seconds`, `window_margin_seconds`), cuánto texto coloca de una vez (`chunk_seconds`, `chunk_margin_seconds`) y cuándo se fía (`unwritten_sound_penalty`, `min_word_score`, `max_unsure_shift_seconds`). Todas obligatorias: si falta una, error CONFIG que nombra el archivo y la clave |
| `config/three_two_words.json` | Modo `three_two_words` (SUB-T): `short_words`, las palabras cortitas que nunca van solas ni cierran un grupo; `can_close_group`, las que de ellas sí pueden cerrar un trozo al partir un grupo largo; `extra_chars`, cuántas letras puede pasar el grupo del máximo para llevarlas con su palabra; `max_group_words`, cuántas palabras caben en un grupo (SUB-T2); y `min_group_seconds`, por debajo del cual un grupo con tiempos se junta con su vecino ([SUBTITLES.md §4](SUBTITLES.md#4-cue_policy-cómo-se-corta-el-texto)). Obligatorias: si falta una, error CONFIG |
| `config/single_line.json` | Modo `single_line` con `cue_policy.sentence_breaks` (MC-L2): `opening_words`, las palabras que abren idea y nunca cierran una línea; `sentence_end_signs`, los signos que cierran frase; y `pause_signs`, los de dentro de la frase donde el corte suena natural. Las palabras cortitas son las de `config/three_two_words.json`. Todas obligatorias: si falta una o no vale, error CONFIG que nombra el archivo y la clave ([SUBTITLES.md §4](SUBTITLES.md#4-cue_policy-cómo-se-corta-el-texto)) |
| `config/numbers_to_words.json` | Números en palabras (NUM1): idiomas que se convierten (`languages`), las palabras de cada número, signo, hora y fecha, las listas de concordancia («veintiuna veces») y `subtitle_split_penalty`, lo que cuesta partir un número entre dos líneas ([SUBTITLES.md, apartado 10](SUBTITLES.md#10-los-números-en-palabras)) |
| `config/voice.json` | Común a todas las voces: `workspace_dir`, la carpeta donde `VoiceBuilder` crea la carpeta de trabajo de cada síntesis (`tmp/voice`, dentro del proyecto e ignorada por Git; nunca el `%TEMP%` del sistema). Obligatoria: si falta o sale de la carpeta del proyecto, error CONFIG que nombra el archivo ([VOICEOVER.md §2](VOICEOVER.md#2-documento-de-voz)) |
| `config/video.json` | Mezcla de los overlays y efectos visuales: `layer_blend.pixel_format` (`gbrp`) y `layer_blend.scale_flags` ([apartado 18](#18-composición-del-vídeo-final)). Obligatoria: si falta, error CONFIG que nombra el archivo |
| `config/translator.json` | TRADUCTOR: carpetas, idioma de Whisper, formatos, frases, traducción y nombres de los archivos ([apartado 21](#21-traductor)). Todas las claves son obligatorias: si falta una o no vale, error CONFIG que nombra el archivo y la clave |
| `config/studio.json` | STUDIO, común a los dos formatos: `video_audio_srt.audio_tail_margin_seconds` (0,1 s), diferencia por debajo de la cual el audio de VIDEO + AUDIO \| SRT cuenta como igual al vídeo, y `word_times.file_suffix` (`_palabras.json`), final del nombre del archivo con el tiempo de cada palabra que se guarda junto a cada SRT de Whisper ([apartado 8](#8-studio)). Obligatorias: si falta una, error CONFIG que nombra el archivo |
| `config/subtitle_safe_areas.json` | Zonas seguras de cada formato (`vertical.keep_out`: lista de zonas `{left, top, right, bottom}`, fracciones del vídeo) para los perfiles con `shrink_to_fit` sin `keep_out` ([SUBTITLES.md §5](SUBTITLES.md#5-render_style-cómo-se-ve)). Si falta o no vale, error CONFIG que nombra el archivo |
| `config/comfyui.json` | ComfyUI: sus carpetas `input/` y `output/`, si se borra lo que deja el programa una vez copiado al proyecto, cómo se reintenta y dónde se apunta lo que no se pudo borrar, las carpetas del programa y los modos de CALIDAD DE IMAGEN (ver abajo) |
| `config/menu_navigation.json` | `back_label`: el texto de «Volver», la última opción de todos los menús menos el principal ([apartado 3](#3-flujo-de-ejecución)), y `single_subtitle_style`: la línea que sale en vez de FAMILIA y PERFIL cuando el formato tiene un solo estilo de subtítulos, con `{style}` donde va su nombre. Obligatorias: si falta una, no es un texto o la segunda no lleva `{style}`, error CONFIG que nombra el archivo y la clave |
| `config/existing_project.json` | PROYECTO con un nombre que ya existe ([apartado 3](#3-flujo-de-ejecución)): `title`, `menu` (las opciones en su orden: `overwrite`, `rename` y `delete_output`, cada una con su `label`), `invalid_option`, los textos de «Eliminar output» (`confirm`, `yes`, `no`, `no_projects`, `deleted`, `kept`, `file_in_use`, `partly_deleted`) y `deleting_folder`, el nombre que lleva un proyecto mientras se borra. Los textos llevan sus campos entre llaves (`{name}`, `{folder}`). Todas las claves son obligatorias: si falta una, no vale o usa un campo que no existe, error CONFIG que nombra el archivo y la clave |
| `config/protagonist.json` | PROTAGONISTA ([apartado 16](#16-imágenes)): `kontext` (`workflow`, `model`, `model_directory`, `steps`, `guidance`) , `menu` (las opciones del menú en su orden, cada una con su `label`: `none`, `new_per_video` y `characters`, que además lleva `title` y `empty_message` de la lista «Mis personajes»; su «Volver» es el de `config/menu_navigation.json`), `new_per_video` (`id` técnico del personaje aleatorio, `max_attempts` de Ollama y `casting`: listas `people` y `ages`, de las que la semilla del vídeo elige el punto de partida) y `characters` (las fichas guardadas; la lista puede estar vacía), cada una con `id` técnico, `display_name` (menú, registro y resumen), `subject`, `description` (storyboard y retrato), `identity` (lo que Kontext conserva), `reference_image` (null: lo genera el programa) y `reference_seed`. Se lee al mostrar el menú PROTAGONISTA. Todas las claves son obligatorias: si falta una o no vale, error CONFIG que nombra el archivo y la clave |
| `config/voice_configs/*.json` | Una voz por documento ([apartado 13](#13-voz-y-música)) |
| `config/comfyui_flux_workflow_api.json`, `config/comfyui_flux_kontext_workflow_api.json`, `config/comfyui_wan22_ti2v_i2v_workflow_api.json` | Workflows de ComfyUI para imágenes (Flux), escenas del protagonista (Flux Kontext) y clips (Wan) |
| `config/profiles/<componente>/<formato>/*.json` | Perfil operacional; en VIDEO, también el documento Wan |
| `config/profiles/<componente>/<formato>/<familia>/subtitulos/*.json` | Perfiles de subtítulos |
| `prompts/` | Todos los textos que se envían a Ollama, Flux y Wan (ver abajo) |

**Prompts** (`prompts/`, leídos con `PromptLibrary`,
`app/shared/prompt_library.py`). Ningún texto que llegue a un modelo está en
el código:

| Carpeta | Contenido |
|---|---|
| `tones/`, `tasks/`, `formats/`, `rules/` | Tono, tarea de cada etapa, formato y reglas de idioma y restricciones |
| `templates/` | Cómo se monta cada petición a Ollama: guion (`script.txt`), reintento y ajuste de extensión (`script_retry*.txt`, `script_length*.txt`), storyboard (`storyboard.txt`, `storyboard_scene.txt`), su ejemplo de respuesta (`storyboard_example.json`) y el bloque del protagonista (`storyboard_protagonist.txt`) |
| `criteria/storyboard/` | Criterios de diseño del storyboard |
| `image/` | Plantilla de la escena (`scene.txt`), objetos con letras y su sustituto (`text_free_objects.json`), identidad visual (`identity/`), reglas (`rules.json`) y, del protagonista, su retrato (`protagonist_reference.txt`), la instrucción de Kontext (`protagonist_kontext.txt`) y la petición de la protagonista nueva a Ollama (`protagonist_new.txt`) |
| `video/` | Prompt y negativo de Wan (`wan.txt`, `wan_negative.txt`) y movimiento de cada clip: textos de cada nivel, palabras clave que lo eligen y restricciones (`motion.json`, `motion_storyboard_field.txt`; [apartado 17](#17-clips-de-vídeo-i2v)) |

- **Marcadores.** Una plantilla marca con `{nombre}` cada dato que rellena el
  programa (`{tema}`, `{palabras}`, `{escenas}`…). Si a una plantilla le
  falta un marcador o tiene uno que el programa no rellena, la ejecución se
  para con un error de configuración (CONFIG) que nombra el archivo.
- **Por tono.** Los textos que dependen del tono (criterios del storyboard e
  identidad visual) van en una carpeta con un archivo por tono
  (`<tono>.txt` o `.json`) y `default` común para los tonos que no tienen el
  suyo.
- **Instantáneas.** `tests/test_prompt_snapshots.py` compara los prompts
  montados con `tests/fixtures/prompt_snapshots/`; si se cambia un prompt a
  propósito, se regeneran con
  `AIVC_UPDATE_PROMPT_SNAPSHOTS=1 python -m pytest tests/test_prompt_snapshots.py`.

**Perfil operacional** (`OperationalProfileKey`). En GUION, IMAGEN y VIDEO
declara:

| Clave | Para qué sirve |
|---|---|
| `component`, `format`, `profile_id` | Identidad: tienen que coincidir con la carpeta |
| `tone` | Archivo de `prompts/tones/` |
| `images.seed_mode` | `"random"`: una semilla nueva en cada vídeo de GUION, IMAGEN y VIDEO; `"fixed"`: la de `images.seed` ([apartado 16](#16-imágenes)) |
| `images.seed` | Semilla fija de las imágenes: la escena N usa `seed` + N (con `seed_mode` `"fixed"` y siempre en DISEÑO; [apartado 16](#16-imágenes)) |
| `duration` | Duración pedida al guion generado, en segundos (IMAGEN y VIDEO: 50 en los perfiles del proyecto; GUION no la lleva) |
| `builders` | Qué etapas puede ejecutar el componente |
| `video_style` | Tamaño, FPS y las etapas del vídeo final ([apartado 18](#18-composición-del-vídeo-final)) |
| `validation` | Diferencia de duración que se tolera en el vídeo final |
| `video`, `audio` | Códecs y calidad del MP4 final |

El control de calidad de las imágenes no tiene clave en el perfil: se aplica
siempre ([apartado 16](#16-imágenes)).

En STUDIO, el perfil operacional solo tiene la identidad y el bloque `studio`
(`input`, `output`, `montage` y `music`; [apartado 8](#8-studio)).

**Ollama** (`config/ai.json`, lo lee `app/providers/ollama_settings.py`). Solo
`model` es obligatorio; lo que no se declara no se envía y Ollama usa su valor
por defecto:

| Clave | Para qué sirve |
|---|---|
| `model` | Modelo de Ollama del storyboard, de DISEÑO y del guion si `script` no declara otro. Tiene que estar instalado (`ollama list`) |
| `keep_alive` | Cuánto tiempo deja Ollama el modelo cargado después de responder: segundos o una duración como `"5m"`. Con `0` lo descarga en cuanto responde y deja la GPU libre para Whisper y ComfyUI; a cambio, cada llamada lo vuelve a cargar (unos 10 s con `qwen3:14b`). Una sección de tarea puede declarar el suyo |
| `script` | Guion por tema: `model`, `think` (`true`, `false` o `null`; con `null` no se envía y decide el modelo: `qwen3` razona antes de escribir) y `duration_margin`, el margen aceptado para su duración: `below` (cuánto más corta puede salir la voz: `0.10`, un 10 %) y `above` (cuánto más larga; `null`, sin tope). **Obligatorio** con guion por tema (lo lee `script_duration_margin`, `app/core/script_length.py`): si falta o no vale, error CONFIG que nombra `config/ai.json` y la clave, antes de llamar a Ollama ([apartado 12](#12-guion)) |
| `storyboard` | Storyboard e interpretación de DISEÑO: `model`, `think` (sin declarar, `false`) y `options`, las opciones de Ollama tal cual. `num_ctx` es el contexto en tokens: con 8192 caben unas 25 escenas |
| `translator` | TRADUCTOR: `model` (`qwen3:14b`), `think` (`false`), `options` (`temperature` `0.2`: la más estable de las cuatro formas que se midieron en T2; sin ella, el 0,6 del modelo cambiaba 8 de 13 frases de una vez a otra) y su propio `keep_alive` (`"5m"`): traduce frase a frase, muchas llamadas seguidas, y con `0` recargaría el modelo en cada una. Al acabar, el traductor pide a Ollama que lo libere (`OllamaProvider.unload`) ([apartado 21](#21-traductor)) |

**Whisper** (`config/whisper.json`, lo lee
`app/modules/subtitles/io/whisper_settings.py`). Todas las claves son
obligatorias; si falta una o no es válida, la ejecución se para con un error de
configuración (CONFIG) que nombra el archivo y la clave:

| Clave | Para qué sirve |
|---|---|
| `model` | Modelo de Whisper (`medium` en el proyecto). Si no está en `model_dir`, Whisper lo descarga ahí la primera vez que se usa |
| `device` | Dónde se ejecuta: `cuda` (la GPU) o `cpu` |
| `language` | Idioma que transcribe (`Spanish`): el de la voz o el del vídeo de STUDIO. TRADUCTOR usa el suyo (`source_language` de `config/translator.json`) |
| `word_overlap_tolerance_seconds` | Solape máximo entre dos palabras seguidas que se toma como redondeo de Whisper (`0.001` = 1 ms; con `0`, cualquier solape descarta la transcripción). Ver [apartado 14](#14-subtítulos) |
| `triton_cache_dir` | Carpeta, relativa y dentro del proyecto, donde Whisper guarda los kernels que Triton compila para los tiempos por palabra (`models/whisper/_cache/triton`, que Git ignora). Se le pasa al proceso de Whisper como `TRITON_CACHE_DIR`; sin ella, Triton los dejaría en la carpeta de usuario (`~/.triton/cache`). Triton la crea la primera vez. Una ruta absoluta o que salga del proyecto es un error CONFIG |
| `cuda_cache_dir` | Carpeta, relativa y dentro del proyecto, donde CUDA guarda los kernels que compila para la GPU mientras trabaja Whisper (`models/whisper/_cache/cuda`, que Git ignora). Se le pasa al proceso de Whisper como `CUDA_CACHE_PATH`, que CUDA lee al arrancar en ese proceso; sin ella, CUDA los dejaría en `%APPDATA%\NVIDIA\ComputeCache`. CUDA no la crea: la crea `SubtitleBuilder` antes de lanzar Whisper (si no puede, error FILESYSTEM). Una ruta absoluta o que salga del proyecto es un error CONFIG |
| `model_dir` | Carpeta, relativa y dentro del proyecto, donde Whisper busca sus modelos (`medium.pt`) y descarga el que falte (`models/whisper/weights`, que Git ignora). `SubtitleBuilder` se la da al comando de Whisper como `--model_dir` en todos los sitios que lo usan (GUION, IMAGEN, VIDEO, STUDIO, EXPORTAR SRT → TRANSCRIBIR y TRADUCTOR); sin ella, Whisper los dejaría en la carpeta de usuario (`~/.cache/whisper`). Whisper la crea. Una ruta absoluta o que salga del proyecto es un error CONFIG |

**ComfyUI** (`config/comfyui.json`, lo lee `app/shared/comfyui_files.py` la
primera vez que se genera una imagen o un clip). Todas las claves son
obligatorias; si falta una o no es válida, error de configuración (CONFIG) con
el archivo y la clave:

| Clave | Para qué sirve |
|---|---|
| `input_directory` | Carpeta `input/` de ComfyUI (`ComfyUI/ComfyUI/input`): ahí se copia la imagen de cada clip de Wan |
| `output_directory` | Carpeta `output/` de ComfyUI (`ComfyUI/ComfyUI/output`): ahí guarda ComfyUI cada imagen y los fotogramas de cada clip |
| `cleanup_after_copy` | `true` (por defecto): al terminar cada imagen o clip, una vez copiado al proyecto, se borra de ComfyUI solo lo que dejó ese trabajo (su carpeta, ver [apartado 17](#17-clips-de-vídeo-i2v)). `false`: se conserva todo, como antes |
| `cleanup.retry_attempts` | Intentos de cada borrado (5; 1 o más): ComfyUI puede tener aún abierto el archivo que se acaba de copiar |
| `cleanup.retry_wait_seconds` | Espera entre dos intentos (1,0 s; 0 o más) |
| `cleanup.pending_file` | JSON donde se apunta la carpeta que no se pudo borrar tras todos los intentos (`logs/comfyui_pendientes.json`, ignorada por Git); se borra al empezar el siguiente vídeo o con «Eliminar output» de PROYECTO, y el archivo desaparece cuando no queda nada |
| `cleanup.program_folders` | Nombres de las carpetas que crea el programa en ComfyUI: `input_directory` (`wan_i2v`, `aivc_kontext`) y `output_directory` (`aivc_flux`, `aivc_wan_lossless`). «Eliminar output» de PROYECTO las vacía y solo se borra lo apuntado que esté dentro de ellas; un test comprueba que el código no usa otras |

**Calidad de imagen** (sección `image_quality` del mismo archivo; la lee
`app/modules/images/image_quality.py` al mostrar el menú y antes de la primera
imagen). Todas las claves son obligatorias; si falta una o no es válida, error
CONFIG con el archivo y la clave ([apartado 16](#16-imágenes)):

| Clave | Para qué sirve |
|---|---|
| `default` | El `id` del modo que se usa si la ejecución no elige ninguno (`normal`) |
| `lora_directory` | Carpeta `models/loras/` de ComfyUI (`ComfyUI/ComfyUI/models/loras`), donde se busca la LoRA de cada modo |
| `modes` | Los modos, en el orden del menú. Cada uno: `id` (identidad técnica: `normal`, `rapida`), `display_name` (menú y resumen: «Normal», «Rápida»), `menu_detail` (entre paréntesis en el menú), `steps` (pasos de Flux: 20 y 8) y `lora` (`null`, o su `file` dentro de `lora_directory` y su `strength`: `FLUX.1-Turbo-Alpha.safetensors` con 1,0). Un modo nuevo con otra LoRA o con otros pasos no requiere tocar Python |

**Cómo se cargan:**

- `ProfileResolver` (`app/shared/profile_resolver.py`) descubre los perfiles
  operacionales leyendo `config/profiles/<componente>/<formato>/`. Reconoce un
  perfil por su contenido, no por el nombre del archivo, y exige que
  `component`, `format` y `profile_id` coincidan con la ruta; un `profile_id`
  repetido es un error. Al cargarlo comprueba además que el tamaño de
  `video_style` cuadre con la orientación del formato.
- `SubtitleProfileResolver` (`app/shared/subtitle_profile_resolver.py`)
  descubre las familias como subcarpetas del formato (una familia sin perfiles no
  aparece) y valida cada perfil al descubrirlo: identidad, `cue_policy` con un
  modo conocido y `render_style` completo. También lee el orden del menú
  (`menu_order`, solo presentación): el de cada perfil, en su JSON, y el de cada
  familia, en `<familia>/familia.json`; lo que no lo declara se queda en su
  posición de hoy (`SubtitleProfileResolver.menu_ordered`). Un valor que no vale
  es un error CONFIG.
- `ConfigManager` (`app/shared/config_manager.py`) recibe la clave
  operacional y la voz que viajan en la petición y da a cada etapa su
  configuración. No lee variables de entorno.
- Un perfil o una familia nuevos son solo archivos: aparecen en el menú sin
  tocar Python.

---

## 20. Programas externos

Todos se ejecutan en el propio equipo. Su instalación y sus modelos están en
[INSTALL.md](INSTALL.md).

| Programa | Para qué | Cómo se usa |
|---|---|---|
| **Ollama** | Guion (IMAGEN y VIDEO), descripción visual del storyboard, interpretación de DISEÑO y traducción de TRADUCTOR | HTTP local (`OllamaProvider`, `app/providers/`); el modelo y sus ajustes están en `config/ai.json` ([apartado 19](#19-perfiles-y-configuración)). Sin tiempo límite |
| **ComfyUI + Flux** | Imágenes | HTTP local (`http://127.0.0.1:8188`) con el workflow de Flux |
| **ComfyUI + Wan** | Clips I2V | El mismo servidor, con el workflow de Wan. Sin tiempo límite |
| **Piper** | Voz | Librería de Python, en el mismo proceso, con el modelo ONNX de cada voz |
| **Chatterbox** y **Kokoro** | Voz | Proceso aparte, con el Python de su entorno en `models/tts/` ([apartado 13](#13-voz-y-música)) |
| **Whisper** (OpenAI) | Transcripción y tiempos por palabra | Proceso aparte (`python -m whisper`); el modelo, el dispositivo y el idioma están en `config/whisper.json` ([apartado 19](#19-perfiles-y-configuración)) |
| **NudeNet** | Control de desnudos en las imágenes | Librería de Python, con su modelo ONNX |
| **FFmpeg** | Mezcla de audio, vídeo final, render de STUDIO, intro/outro y extracción de audio para Whisper | Proceso aparte (`ffmpeg`, `ffprobe`) |

Que Ollama y Wan no tengan tiempo límite es intencionado: con límites se
cortaban generaciones válidas ([AGENTS.md](../AGENTS.md) §8).

---

## 21. TRADUCTOR

Para **entender y escuchar en español vídeos ajenos en inglés** (solo inglés →
español). Uso: [START.md, apartado 8](START.md#8-traductor). Su ruta lleva
el formato elegido, el vídeo ya comprobado, si quiere subtítulos y la voz; con
subtítulos, el estilo elegido viaja en `subtitle_profile_key` (TRS). El perfil
de STUDIO del vídeo final es fijo por formato en `config/translator.json`, que
también dice el estilo por defecto de cada formato. Código en
`app/modules/translator/`, menús en
`app/controllers/interaction/translator_selection.py`.

```text
menú: Traductor → PROYECTO → FORMATO → VIDEO → ¿Quieres subtítulos? → [FAMILIA → PERFIL] → VOZ (el de GUION)
   ↓  TranslatorVideoInput     .mp4 de input/traductor/; orientación (con la rotación) y audio
TranslatorExecutionRequest(profile_format, video, subtitles, voice_config_id | cloned_voice)
   + subtitle_profile_key      con «Sí», el estilo de STUDIO elegido
   ↓  TranslatorExecutionCoordinator
ajustes y prompts               leídos antes de Whisper (un CONFIG para aquí)
   ↓  TranslatorTranscriber     Whisper de STUDIO con source_language («English»)
palabras con tiempo
   ↓  build_split_phrases       cortes en . ? ! y en pausas largas; las de más de 8 s, en dos
frases → <proyecto>_en.srt
   ↓  PhraseTranslator          Ollama, una llamada por frase, con contexto
traducciones comprobadas 1 a 1 → <proyecto>_es.srt y <proyecto>_bilingue.txt
   ↓  Dubber                    VoiceBuilder frase a frase (la voz del menú), atempo, colocación y mezcla
voz en su sitio → <proyecto>_voz_es.mp3; mezcla sobre el inglés bajo (trabajo)
   ↓  DubbedVoiceListener       solo con un estilo que ilumina la palabra: Whisper (voice_language) sobre la voz
   ↓  phrase_word_times         cada palabra de la traducción con su tiempo
   ↓  FinalVideoMaker           subtítulos (si se piden) y render de VIDEO + AUDIO | SRT de STUDIO
video/<proyecto>.mp4, subtitles/<proyecto>.srt y subtitles/<proyecto>_<modo>.srt
   (con palabra activa, también subtitles/<proyecto>_palabras.json)
   ↓
resumen (print_translator_summary)
```

- **Formato.** `config/translator.json` → `formats` dice qué formatos ofrece y
  su nombre en el menú («Vertical», «Horizontal»); la orientación (`portrait`,
  `landscape`) es la de `config/formats.json`. El vídeo tiene que tenerla, con
  el ancho y el alto girados si el vídeo lleva rotación de 90° o 270°
  (`MediaProbe.get_video_rotation`); si no, o si no tiene audio, error claro y
  para antes de abrir el registro. Nunca se deforma.
- **Whisper.** El de STUDIO (`ExternalMediaSubtitlePreparationService`:
  audio con FFmpeg y `SubtitleBuilder`, con sus cachés de Triton y CUDA dentro
  del proyecto) con una `WhisperTranscriptionConfig` cuyo idioma es
  `source_language`; modelo y dispositivo, los de `config/whisper.json`, cuyo
  `language` no cambia. Los archivos de trabajo van a una subcarpeta de
  `work_dir` (`tmp/translator`) que se borra al terminar.
- **Frases** (`phrases.py`). Una frase acaba tras una palabra que termina en
  `end_marks` (quizá seguida de `closing_marks`, como unas comillas), salvo las
  `no_cut_words` («Mr.», «Dr.»…), o antes de un silencio de `pause_seconds`.
  Empieza donde empieza su primera palabra y acaba donde acaba la última. Es la
  unidad que se traduce.
- **Frases largas** (`phrases.py`, T2). Una frase de más de `long_phrases.max_seconds`
  (`8`) se parte en dos antes de traducirla: tras la palabra que acaba en una de
  las `split_marks` (`,` `;` `:`) o que va seguida de un silencio de
  `pause_seconds` (`0.3`), la que deja el corte más cerca de la mitad de la frase
  (con los tiempos de Whisper). Ninguna parte puede durar menos de
  `min_part_seconds` (`2`); si no hay dónde, se queda entera. Una parte que siga
  siendo demasiado larga se parte otra vez. El resumen dice «Frases partidas».
- **Traducción** (`translation.py`). Cada llamada lleva la frase y, como
  contexto, las `context_phrases` de antes (con su español ya aceptado) y de
  después (en inglés); los textos están en `prompts/translator/`. Ollama
  responde un JSON con una clave, `translation` (formato JSON de Ollama). La
  respuesta no vale si no es ese JSON, si está vacía, si tiene más frases que
  el original (un signo de fin seguido de más texto) o si es mucho más larga
  (`max_ratio` × largo del inglés + `slack_characters`) o más corta
  (`min_ratio` × largo del inglés − `slack_characters`; el margen deja crecer
  y encoger las frases cortas): entonces se pide otra vez **esa** frase
  diciendo por qué (`phrase_retry.txt`), hasta `max_attempts` respuestas; si
  no sale, error claro (el SRT en inglés ya está escrito). Ninguna frase se
  pierde, se junta o se corre en silencio. Sin tiempo límite.
- **Doblaje** (`dubbing.py`, T2). Cada frase en español se lee con la voz
  elegida (`VoiceBuilder.build_many`: los mismos backends que GUION, con su
  recorte de bordes; si la voz falla, error claro y nunca cambia de voz) y se
  pasa a WAV mono de `sample_rate_hz`. Chatterbox lee todas las frases en un
  solo proceso, cargando el modelo una vez (`synthesize_many`, CHR); si se
  para, el error dice en qué frase. Las voces sin esa capacidad (Piper,
  Kokoro) leen frase a frase, como antes. Empieza donde empezaba su
  frase en inglés o, si la anterior no ha acabado, justo detrás. Su hueco dura
  hasta que empieza la siguiente frase en inglés (o acaba el vídeo); si no
  cabe, se acelera sin cambiar el tono (`atempo` de FFmpeg) hasta `max_speed`
  (`1.25`) y, si aun así no cabe, empuja a las siguientes: nunca se pisan dos
  frases ni se corta una palabra. La pista de voz se escribe muestra a muestra
  y se guarda sola (`<proyecto>_voz_es.mp3`); el audio original queda debajo
  a `background_volume` (`0.08`; `0` lo quita). Si la voz acaba después que el
  vídeo, el vídeo dura más. El resumen cuenta las frases aceleradas, las
  desplazadas y los segundos añadidos; cada frase (inicio en inglés, duración,
  velocidad, sitio) queda en `registro.txt`.
- **Estilo de subtítulos** (TRS). Con «Sí», los menús FAMILIA y PERFIL son los
  de STUDIO VIDEO + AUDIO | SRT para ese formato
  (`SubtitleSelection.select_studio_video_audio_srt_subtitle_profile`): las
  mismas familias y perfiles, descubiertos en `config/profiles/studio/<formato>/`,
  y «Volver» al final. El estilo por defecto del formato (`subtitle_profile` de
  `config/translator.json`: vertical → «Palabra única», familia `estandar`;
  horizontal → «AIVC | Modo Estándar», familia `aivc`) sale el primero en los dos
  menús (`first`): «1» y «1» pintan lo de siempre. En horizontal, con un solo
  estilo, no hay menús. El estilo por defecto se comprueba antes; si no existe,
  error CONFIG que nombra la clave.
- **Vídeo final** (`final_video.py`, T2). Cada formato nombra su perfil de STUDIO
  (`studio_profile`: `studio_vertical`, `studio_horizontal`); el de subtítulos es
  el elegido (o, si no viaja ninguno, el por defecto). Se resuelven al empezar,
  antes de Whisper. Con subtítulos, el texto es la traducción y cada frase dura
  lo que su voz en español (`subtitles/<proyecto>.srt`). En **todos** los
  estilos cada frase se parte como en GUION (TRS2): `persist_render_subtitle`
  de STUDIO la pasa a los bloques del perfil con su modo de `cue_policy` (sus
  límites de líneas y caracteres), y `subtitles/<proyecto>_<modo>.srt` es lo
  que se pinta. Así todos los bloques salen al tamaño del perfil; «encoger hasta
  caber» queda para una palabra que no cabe sola. Las palabras son las de la
  traducción, con las mayúsculas y los signos que quita el perfil (como en
  GUION). Dos maneras de dar tiempo a los bloques, según el estilo:
  - **Estilo que ilumina la palabra que suena**
    (`StudioWordTimes.lights_up_words`: efecto de palabra dentro de la frase,
    como PREMIUM «Negrita con contorno»). Tras el doblaje, Whisper escucha la
    voz en español (`voice_language`, `word_times.py`); cada palabra **de la
    traducción** (nunca las que escribe Whisper) toma el tiempo de la palabra
    oída que le corresponde dentro de su frase (`difflib`, sin mayúsculas ni
    tildes); las que no se oyen reparten por letras el tiempo que queda entre
    sus vecinas, y todas quedan dentro de su frase, en milisegundos enteros.
    Cada frase es un segmento de esos tiempos, así que ningún bloque junta
    palabras de dos frases: cada uno va de su primera palabra a la última,
    dentro de su frase. Los tiempos se guardan como
    `subtitles/<proyecto>_palabras.json` (`StudioWordTimes.save`) y cada palabra
    se ilumina a su tiempo (`for_srt_video`), con las zonas seguras de
    `config/subtitle_safe_areas.json`. El resumen dice cuántas palabras tomaron
    el tiempo de Whisper.
  - **Cualquier otro estilo** (el por defecto incluido): sin tiempos por
    palabra, el tiempo de cada frase se reparte entre sus bloques por letras,
    de seguido y dentro de la frase (A1, como CONVERTIR). Sin Whisper en
    español. El render es el de VIDEO + AUDIO | SRT
  (`StudioVideoAudioSrtService`: escalado al perfil, subtítulos, contrato de
  salida y validación) con el audio doblado y `freeze_last_frame`, capacidad
  nueva del plan que solo usa el TRADUCTOR: si el audio dura más que el vídeo,
  `tpad` repite el último fotograma (sin ella, todo como antes).
- **Salida** (`output.py`). Los dos SRT tienen los mismos bloques y tiempos
  (los de las frases en inglés); el texto bilingüe pone cada frase con sus
  tiempos y, debajo, en inglés y en español. UTF-8, con finales de línea LF.
  Cada respuesta de Ollama, con su intento y su tiempo, queda en `registro.txt`.

**`config/translator.json`** (lo lee `app/modules/translator/settings.py`).
Todas las claves son obligatorias; si falta una o no vale, error CONFIG que
nombra el archivo y la clave:

| Clave | Para qué sirve |
|---|---|
| `input_dir` | Carpeta de los vídeos (`input/traductor`), relativa y dentro del proyecto |
| `work_dir` | Carpeta de trabajo (`tmp/translator`), relativa y dentro del proyecto |
| `source_language` | Idioma de los vídeos como lo nombra Whisper (`English`) |
| `voice_language` | Idioma de la voz doblada como lo nombra Whisper (`Spanish`): con un estilo que ilumina la palabra, Whisper escucha la voz en él para dar su tiempo a cada palabra |
| `formats` | Formatos del menú, cada uno con su `display_name`, su `studio_profile` (`profile_id` del perfil de STUDIO) y su `subtitle_profile` (`family` y `profile_id`: el estilo por defecto, el primero de FAMILIA y PERFIL); tienen que estar en `config/formats.json` con `orientation` |
| `phrases` | `end_marks` (`.` `?` `!`), `closing_marks` (comillas y paréntesis), `no_cut_words` («Mr.»…, sin distinguir mayúsculas) y `pause_seconds` (`0.8`) |
| `long_phrases` | `max_seconds` (`8`), `min_part_seconds` (`2`; como mucho la mitad de `max_seconds`), `split_marks` (`,` `;` `:`) y `pause_seconds` (`0.3`) |
| `translation` | `context_phrases` (`2`), `max_attempts` (`3`) y `length_check`: `min_ratio` (`0.6`), `max_ratio` (`2.5`) y `slack_characters` (`20`) |
| `dubbing` | `max_speed` (`1.25`; más de 1 y como mucho 2), `background_volume` (`0.08`; de 0 a 1, `0` quita el inglés) y `sample_rate_hz` (`48000`, del audio de trabajo) |
| `output` | Final del nombre de cada archivo (`_en.srt`, `_es.srt`, `_bilingue.txt`, `_voz_es.mp3`) y nombres de los idiomas en el texto bilingüe («Inglés», «Español») |

El modelo de Ollama está en la sección `translator` de `config/ai.json`
([apartado 19](#19-perfiles-y-configuración)).

---

## 22. Qué está en el repositorio

**En Git:**

- El código: `main.py`, `app/`, `certification/` (campaña de certificación de
  la generación de imágenes) y `tools/`.
- La configuración: `config/` y `prompts/`.
- `tests/`.
- `assets/`: las fuentes Anton, Oswald, Poppins SemiBold, Montserrat Medium y Black y Playfair Display SemiBold Italic, sus licencias (`assets/licenses/`) y `assets/README.md`.
- Los `.txt` de `input/` (vacíos), las carpetas de `input/studio/` (con su
  `.gitkeep`) y el README de `input/traductor/`.
- La documentación (`docs/`, README, CHANGELOG, LICENSE), `requirements.txt`
  y las reglas para agentes de IA (`AGENTS.md`).

**Fuera de Git (solo en el equipo):**

- `output/` (proyectos generados) y `logs/`.
- `models/` y `ComfyUI/`: programas y modelos de IA.
- El contenido de `input/studio/`, los vídeos de `input/traductor/` y
  `assets/videos/intro_outro/`.
- La música, los overlays, los efectos visuales y las fuentes Gotham Narrow
  Bold y Uni Sans Heavy ([assets/README.md](../assets/README.md)).
- Secretos (`.env`), entornos virtuales, cachés y archivos temporales.
- Los espacios privados de trabajo de los agentes ([AGENTS.md](../AGENTS.md)).

La documentación y la configuración compartida no llevan rutas personales del
equipo.

---

## 23. Documentación

Cada documento tiene una responsabilidad; los demás lo enlazan en vez de
repetirlo.

| Documento | Responsabilidad |
|---|---|
| [README.md](../README.md) | Qué es el producto y por dónde empezar |
| [INSTALL.md](INSTALL.md) | Instalación y requisitos |
| [START.md](START.md) | Uso: arranque, menús, entradas y resultados |
| ARCHITECTURE.md (este) | Arquitectura interna |
| [SUBTITLES.md](SUBTITLES.md) | Referencia de los perfiles de subtítulos |
| [VOICEOVER.md](VOICEOVER.md) | Voz y duración de la locución |
| [ROADMAP.md](ROADMAP.md) | Estado actual y próximos pasos |
| [CHANGELOG.md](../CHANGELOG.md) | Historia de cambios |
| [AGENTS.md](../AGENTS.md) | Reglas para los agentes de IA que trabajan en el proyecto |

---

## 24. Estado de versión

- **Última versión cerrada:** `v3.1.0` (tag de Git; la anterior, `v3.0.1`).
  Sus cambios están en [CHANGELOG.md](../CHANGELOG.md).
- **Lo que venga después** se anota en el bloque [Unreleased] del CHANGELOG.

---

## 25. Resumen

```text
AI VISUAL COMPOSER
│
├── GUION / IMAGEN / VIDEO      ruta estándar (StandardExecutionCoordinator)
│     guion → voz y audio → subtítulos → storyboard → imágenes → vídeo
│     └── GUION → Diseño        DISEÑO (DesignExecutionCoordinator)
│           una descripción visual → una imagen o un clip
│
├── STUDIO                      material propio (StudioExecutionCoordinator)
│     SOLO VIDEO · SRT + VIDEO · INTRO / OUTRO · MONTAJE VÍDEOS
│     VIDEO + AUDIO | SRT · EXPORTAR SRT
│
└── TRADUCTOR                   vídeo ajeno en inglés (TranslatorExecutionCoordinator)
      Whisper en inglés → frases → Ollama frase a frase → SRT en inglés y en español
      → voz en español frase a frase → vídeo doblado (render de STUDIO)

menús → ApplicationExecutionRequest → run_application() → coordinador
formatos: vertical (9:16) y horizontal (16:9), declarados en config/formats.json
perfiles: OperationalProfileKey + SubtitleProfileKey, descubiertos en config/profiles/
```

---

Copyright © 2026 Juan Bautista Galisteo Marqués.

AI Visual Composer es obra de Juan Bautista Galisteo Marqués, que lo creó y lo
mantiene.
