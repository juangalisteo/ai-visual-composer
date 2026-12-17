# Guía de uso de AI Visual Composer

Este documento explica cómo se usa el programa en el día a día: cómo se arranca
y se para, qué pregunta cada menú, qué archivo va en cada carpeta de `input/` y
dónde sale el resultado.

Otros documentos:

| Para saber… | Documento |
|---|---|
| Cómo se instala (Python, FFmpeg, Ollama, ComfyUI, modelos) | [INSTALL.md](INSTALL.md) |
| Cómo está construido por dentro | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Qué familias y perfiles de subtítulos hay y cómo se ven | [SUBTITLES.md](SUBTITLES.md) |
| Cómo se genera la voz y cuánto dura un guion | [VOICEOVER.md](VOICEOVER.md) |

---

## 1. Antes de empezar

El programa tiene que estar instalado y comprobado: [INSTALL.md](INSTALL.md).

No todas las rutas necesitan los mismos programas. Piper (voz), Whisper
(transcripción) y FFmpeg se usan sin arrancar nada aparte; Ollama y ComfyUI
tienen que estar en marcha antes de lanzar las rutas que los usan:

| Qué vas a hacer | Ollama | ComfyUI |
|---|---|---|
| GUION: «Solo audio» o «Audio + subtítulos» | No | No |
| GUION: «Audio + subtítulos + storyboard» | Sí | No |
| GUION: «Proyecto completo» o «Proyecto completo sin subtítulos» | Sí | Sí |
| IMAGEN o VIDEO: «Solo audio», «Audio + subtítulos» o «Audio + subtítulos + storyboard» | Sí (escribe el guion) | No |
| IMAGEN o VIDEO: «Proyecto completo» | Sí | Sí |
| DISEÑO | Sí | Sí |
| STUDIO | No | No |
| TRADUCTOR | Sí (traduce) | No |

---

## 2. Arranque

Orden normal:

```text
1. Ollama
2. ComfyUI
3. AI Visual Composer
```

**Ollama.** Abre la aplicación de Ollama. Si no la usas, arráncalo desde una
terminal y déjala abierta:

```powershell
ollama serve
```

**ComfyUI.** En otra terminal, desde la raíz del proyecto (ComfyUI está en la
carpeta local `ComfyUI/`, fuera de Git):

```powershell
cd ComfyUI
.\run_nvidia_gpu.bat
```

Déjala abierta. El programa lo busca en `http://127.0.0.1:8188`.

**AI Visual Composer.** En otra terminal, desde la raíz del proyecto:

```powershell
python main.py
```

Antes del primer menú, el programa comprueba la configuración de formatos; si
está mal, se para con un error y no muestra ningún menú.

---

## 3. Parada

- **Salir desde un menú:** escribe `0` en cualquier menú (también en
  «Nombre:» y en «Introduce el orden de montaje:»). La terminal muestra:

  ```text
  CANCELADO
  La operación fue cancelada por el usuario.
  ```
- **Cortar una ejecución en marcha:** Ctrl+C («La operación fue interrumpida
  por el usuario.»). Lo que estuviera a medias en `output/<proyecto>/` queda
  incompleto.
- **Al terminar:** cierra la terminal de AI Visual Composer, después la de
  ComfyUI y por último Ollama, si ya no los necesitas. No los cierres mientras
  haya una generación en marcha.
- **Las generaciones de Ollama y de los clips de vídeo (Wan) no tienen tiempo
  límite:** una que tarda mucho no es un fallo, solo hay que esperar.

---

## 4. Menú principal y preguntas comunes

```text
AI VISUAL COMPOSER

1. Guion
2. Imagen
3. Video
4. Studio
5. Traductor
```

| Opción | Para qué sirve | Apartado |
|---|---|---|
| Guion | Narrar un texto escrito por ti y hacer con él un proyecto de Imagen o de Video; también abre DISEÑO | [5](#5-guion-imagen-y-video) y [6](#6-diseño) |
| Imagen | Escribir un tema; la IA escribe el guion y el vídeo se hace con imágenes generadas | [5](#5-guion-imagen-y-video) |
| Video | Como Imagen, pero cada imagen se convierte en un clip de vídeo | [5](#5-guion-imagen-y-video) |
| Studio | Terminar vídeos, audios y SRT que ya tienes | [7](#7-studio) |
| Traductor | Entender en español un vídeo que habla en inglés | [8](#8-traductor) |

**«Volver».** Todos los menús menos este llevan «Volver» como última opción
(en los ejemplos de esta guía no se escribe): vuelve al paso anterior con lo
que ya habías elegido antes de él; en el primer paso de cada componente,
vuelve a este menú. No lo llevan el menú de un proyecto que ya existe ni la
confirmación «¿Eliminar?», ni las preguntas de texto («Nombre:» y el orden de
montaje). «0» sigue cancelando.

Tres preguntas salen en casi todas las rutas:

- **FORMATO** («1. Vertical 9:16», «2. Horizontal 16:9»): tamaño y orientación
  del vídeo. Para qué redes sirve cada uno:
  [ARCHITECTURE.md, apartado 4](ARCHITECTURE.md#4-formatos).
- **PROYECTO** («Nombre:»): obligatorio. Es el nombre de la carpeta
  `output/<proyecto>/` y del vídeo final. Los caracteres `< > : " / \ | ? *` se
  quitan del nombre. Si el nombre es nuevo, no pregunta nada más. Si la
  carpeta `output/<proyecto>/` ya existe, pregunta:

  ```text
  El proyecto «X» ya existe.

  1. Sobrescribir
  2. Poner otro nombre
  3. Eliminar output
  ```

  «Sobrescribir» borra solo esa carpeta antes de empezar; «Poner otro nombre»
  vuelve a pedir el nombre; «Eliminar output» borra todos los proyectos viejos
  de una vez ([apartado 9](#eliminar-output)) y sigue con ese nombre.

---

## 5. GUION, IMAGEN y VIDEO

### Qué escribir antes de lanzar

| Componente | Archivo | Qué escribir |
|---|---|---|
| Guion | `input/guion.txt` | El texto completo que se va a narrar |
| Imagen y Video | `input/tema.txt` | Un tema o una idea; la IA escribe el guion |

**Guion escrito por ti.** GUION narra el texto de `input/guion.txt` tal cual:
manda el texto, no se recorta ni se alarga, y la duración del vídeo es la que
dure su lectura. Una línea en blanco entre párrafos hace una pausa en la voz, y
tras cada frase hay otra; los valores están en
[VOICEOVER.md, apartado 5](VOICEOVER.md#5-pausas).

Con un tema, la duración la marca el perfil de Imagen o Video
([VOICEOVER.md, apartado 3](VOICEOVER.md#3-cuánto-dura-un-guion)).

Los cuatro `.txt` de `input/` están vacíos en el repositorio; cómo evitar que
lo que escribas salga en Git: [INSTALL.md](INSTALL.md).

### Menús

GUION pregunta primero el destino:

```text
DESTINO

1. Imagen
2. Video
3. Diseño
```

«Diseño» abre DISEÑO ([apartado 6](#6-diseño)). Con «Imagen» o
«Video», y directamente en Imagen y en Video, siguen estos menús (los que no
corresponden al modo elegido no salen):

```text
MODO → FORMATO → SUBTÍTULOS (FAMILIA → PERFIL) → VOZ → MÚSICA → CALIDAD DE IMAGEN → PROTAGONISTA → OVERLAYS → INTRO / OUTRO → PROYECTO
```

### Modos

| Modo (menú MODO) | Qué obtienes | Pide subtítulos | Pide CALIDAD DE IMAGEN, PROTAGONISTA, OVERLAYS e INTRO / OUTRO |
|---|---|---|---|
| Proyecto completo | El vídeo final con subtítulos | Sí | Sí |
| Solo audio | La locución y el audio con música | No | No |
| Audio + subtítulos | Lo anterior y el SRT | Sí | No |
| Audio + subtítulos + storyboard | Lo anterior y las escenas del vídeo | Sí | No |
| Proyecto completo sin subtítulos | El vídeo final sin texto (solo en GUION) | No | Sí |

Hasta qué etapa llega cada modo: [ARCHITECTURE.md, apartado 6](ARCHITECTURE.md#6-modos-de-ejecución).

### Qué pregunta cada menú

- **SUBTÍTULOS → FAMILIA → PERFIL:** el estilo de los subtítulos. Las familias y
  los perfiles de cada componente y formato están en
  [SUBTITLES.md](SUBTITLES.md#3-perfiles-por-componente-y-formato). En
  horizontal hay un solo estilo y no se pregunta: sale «Subtítulos: AIVC | Modo
  Estándar» y se sigue con el menú siguiente (también en STUDIO y en el
  TRADUCTOR).
- **VOZ:** primero las voces clonadas de `assets/voces_clonadas/`
  («1. Juan (voz clonada)», la voz por defecto); después las de serie:
  «Chatterbox (natural, GPU)», «Piper Carlfm (rápida, CPU)», «Piper Davefx
  (rápida, CPU)», «Kokoro Alex (rápida, GPU)» y «Kokoro Dora (rápida, GPU)».
  Sin voces clonadas, la 1 es Chatterbox
  ([VOICEOVER.md](VOICEOVER.md#1-voces)).
- **MÚSICA:** «1. Aleatoria» (una pista al azar de `assets/music/`, por debajo
  de la voz) o «2. Sin música».
- **CALIDAD DE IMAGEN:** «1. Normal (mejor calidad)», Flux con 20 pasos, como
  siempre; o «2. Rápida (unas 2 veces más rápida)», Flux con la LoRA
  FLUX.1-Turbo-Alpha y 8 pasos (en el portátil de 8 GB, unos 41 s por imagen en
  vez de 93). Cada vídeo saca su propia semilla (sale en el registro), así que
  dos vídeos del mismo guion no se repiten; con `"seed_mode": "fixed"` en
  `images` del perfil, todos usan la misma. La semilla de cada escena es la
  misma en los dos modos, pero la
  imagen rápida **no es la misma** que la normal: la composición puede cambiar.
  La rápida necesita la LoRA en `ComfyUI/ComfyUI/models/loras/`
  ([ARCHITECTURE.md, apartado 16](ARCHITECTURE.md#16-imágenes)). Los clips de
  Wan de VIDEO no cambian.
- **PROTAGONISTA:** «1. Escena según el guion» (la de siempre): cada escena
  dibuja lo que pida el guion. «2. Personaje aleatorio»: Ollama lee el guion e
  inventa una persona que encaje con la historia (edad, rasgos, pelo y ropa),
  distinta en cada vídeo y distinta de tus personajes guardados; su ficha queda
  en `images/protagonista.json`. «3. Mis personajes»: abre la lista de las
  fichas guardadas en `characters` de `config/protagonist.json`, con
  «Volver» al final. Hoy hay cuatro: «1. Hombre», «2. Mujer», «3. Alma» y
  «4. Juan», cada uno con su retrato en `assets/personajes/` (ver el README de
  esa carpeta).
  Si no hubiera ninguna, dice «Aún no hay personajes
  guardados.» y vuelve a preguntar PROTAGONISTA. El registro y el resumen dicen
  la opción elegida y, con una persona, quién («Personaje aleatorio · Hombre de
  unos 40 años con cicatriz»). Con una
  protagonista, el storyboard marca las escenas en las que sale; el programa
  hace primero su retrato de referencia con Flux (`images/protagonista.png`;
  si la ficha declara `reference_image`, usa esa imagen y no dibuja otra) y
  esas escenas las genera **Flux Kontext** a partir del retrato: la misma cara
  en todas. Cada una tarda unos 3 min en el
  portátil de 8 GB (el doble que una Normal, también en «Rápida»). Necesita el
  modelo de Kontext y el nodo GGUF de ComfyUI
  ([INSTALL.md](INSTALL.md#flux-kontext-protagonista)); sin ellos, «2» y «3»
  se paran con un error antes de empezar
  ([ARCHITECTURE.md, apartado 16](ARCHITECTURE.md#16-imágenes)).
- **OVERLAYS:** «1. Sí» superpone vídeos de `assets/videos/overlays/` sobre el
  vídeo final; «2. No», sin ellos.
- La música y los overlays no vienen con el proyecto: pon los tuyos
  ([assets/README.md](../assets/README.md)).
- **INTRO / OUTRO:** «1. NINGUNO», «2. SOLO INTRO», «3. SOLO OUTRO» o
  «4. INTRO + OUTRO». Después, SELECCIONAR INTRO y SELECCIONAR OUTRO listan los
  `.mp4` de `assets/videos/intro_outro/<formato>/intro/` y
  `assets/videos/intro_outro/<formato>/outro/`, donde `<formato>` es `vertical`
  o `horizontal`. Esa carpeta es local (fuera de Git): pon ahí tus intros y
  outros.

---

## 6. DISEÑO

Genera **una sola** imagen o **un solo** clip a partir de una descripción
visual escrita por ti. No hace voz, música, subtítulos ni vídeo final.

```text
Guion → DESTINO: Diseño → DISEÑO: Imagen o Video → FORMATO → CALIDAD DE IMAGEN → PROYECTO
```

| Destino | Archivo | Resultado |
|---|---|---|
| Diseño → Imagen | `input/guion_imagen.txt` | Una imagen en `output/<proyecto>/images/` |
| Diseño → Video | `input/guion_video.txt` | Un clip en `output/<proyecto>/video_clips/` |

La descripción tiene que dar una sola escena; si no, la ejecución se para con
un error. Cómo funciona: [ARCHITECTURE.md, apartado 7](ARCHITECTURE.md#7-diseño).

---

## 7. STUDIO

STUDIO termina material que ya tienes. No usa la IA generativa, así que no
necesita Ollama ni ComfyUI.

```text
ENTRADA

1. SOLO VIDEO
2. SRT + VIDEO
3. INTRO / OUTRO
4. MONTAJE VÍDEOS
5. VIDEO + AUDIO | SRT
6. EXPORTAR SRT
```

### Qué archivo va en cada carpeta

| Modo | Carpeta | Qué poner |
|---|---|---|
| SOLO VIDEO | `input/studio/video/` | Un vídeo `.mp4` con audio |
| SRT + VIDEO | `input/studio/srt_video/` | Un vídeo `.mp4` y un `.srt` |
| INTRO / OUTRO | `input/studio/intro_outro/` | El vídeo `.mp4` al que se añade la intro, el outro o los dos |
| MONTAJE VÍDEOS | `input/studio/montaje_videos/` | Dos o más vídeos `.mp4` |
| VIDEO + AUDIO \| SRT | `input/studio/video_audio_srt/` | Un vídeo `.mp4`, un audio (`.mp3`, `.wav`, `.m4a`, `.aac` o `.flac`) y, si quieres subtítulos, un `.srt` |
| EXPORTAR SRT, TRANSCRIBIR | `input/studio/exportar_srt/transcribir/` | Un `.mp4` o un `.mp3` |
| EXPORTAR SRT, CONVERTIR | `input/studio/exportar_srt/convertir/` | Un `.srt` |

- STUDIO busca los archivos **por extensión**, no por nombre. Si hay uno solo
  del tipo que necesita, lo usa sin preguntar; si hay varios, muestra un menú
  con sus nombres (VIDEO, SRT, AUDIO o MEDIA).
- Un `.srt` tiene que estar en UTF-8 y tener al menos un bloque válido (número,
  tiempos `00:00:01,000 --> 00:00:02,000` y texto).
- Los archivos de entrada no se modifican. El contenido de `input/studio/` no
  se versiona; solo lo están los `README_*.md` de cada carpeta.
- **Manda la imagen.** Un vídeo descargado o de móvil puede traer más o menos
  sonido que imagen. Si la diferencia es pequeña (la tolerancia del perfil,
  0,25 s), el vídeo sale como siempre; si es mayor, sale con la duración de la
  imagen: si falta sonido, el final queda en silencio, y si sobra, se corta. La
  imagen no cambia y los subtítulos de SRT + VIDEO tampoco. Vale para SOLO
  VIDEO, SRT + VIDEO, INTRO / OUTRO, MONTAJE VÍDEOS y el TRADUCTOR.

### Dónde sale el resultado

- Los modos que hacen vídeo lo dejan en `output/<proyecto>/video/<proyecto>.mp4`.
- Los SRT quedan en `output/<proyecto>/subtitles/`. Qué archivo sale en cada
  modo: [ARCHITECTURE.md, apartado 8](ARCHITECTURE.md#cómo-se-tratan-los-subtítulos-en-studio).
- Al terminar, la terminal muestra un resumen con la entrada, el resultado y
  los tiempos.

### 7.1 SOLO VIDEO

```text
ENTRADA → FORMATO → SUBTÍTULOS (FAMILIA → PERFIL) → VIDEO (si hay varios) → MÚSICA → INTRO / OUTRO → PROYECTO
```

Whisper transcribe el audio del vídeo y el texto se corta en líneas según el
perfil de subtítulos elegido antes de pintarlo. El vídeo tiene que tener audio.
MÚSICA («1. Sí», «2. No») añade una pista al azar por debajo del audio
original. INTRO / OUTRO funciona como en el [apartado 5](#qué-pregunta-cada-menú).
Junto a cada SRT deja un archivo con el tiempo de cada palabra
(`<nombre del SRT>_palabras.json`), que sirve para corregir el vídeo con
SRT + VIDEO (apartado 7.2).

### 7.2 SRT + VIDEO

```text
ENTRADA → FORMATO → SUBTÍTULOS (FAMILIA → PERFIL) → VIDEO y SRT (si hay varios) → MÚSICA → INTRO / OUTRO → PROYECTO
```

Pinta tu SRT **tal cual**: mismo texto, mismas líneas y mismos tiempos. No es
una opción del menú. Del perfil elegido solo se toma el aspecto y, si lo
declara, el paso a mayúsculas. Por qué es así:
[ARCHITECTURE.md, apartado 8](ARCHITECTURE.md#cómo-se-tratan-los-subtítulos-en-studio).

**Corregir los subtítulos de un vídeo hecho con SOLO VIDEO.** Si Whisper
escribió mal una palabra:

1. Abre `output/<proyecto>/subtitles/<proyecto>_<modo>.srt`, el SRT que se
   pintó (`<modo>` es el modo de corte del perfil, por ejemplo
   `<proyecto>_single_line.srt`). **No** corrijas `<proyecto>.srt`: es la
   transcripción de Whisper antes de cortarla en líneas.
2. Corrige la palabra y guarda en UTF-8.
3. Pon ese `.srt`, su `<proyecto>_<modo>_palabras.json` y el vídeo original en
   `input/studio/srt_video/` (el archivo de palabras, con el mismo nombre que el
   SRT).
4. Lanza SRT + VIDEO con el mismo perfil de subtítulos.

Con el archivo de palabras al lado, en los perfiles que resaltan la palabra que
suena (como «Negrita con contorno») cada palabra se enciende cuando se oye. La
línea que corregiste ya no coincide con el archivo: en ella la palabra se
reparte por letras, y la terminal avisa («1 línea del SRT no coincide…»). Sin
el archivo, todas las líneas van por letras.

### 7.3 INTRO / OUTRO

```text
ENTRADA → FORMATO → VIDEO (si hay varios) → INTRO / OUTRO → SELECCIONAR INTRO / SELECCIONAR OUTRO → PROYECTO
```

El vídeo va directamente en `input/studio/intro_outro/`, sin subcarpetas. El
menú INTRO / OUTRO ofrece «1. SOLO INTRO», «2. SOLO OUTRO» y
«3. INTRO + OUTRO». Las intros y los outros salen de
`assets/videos/intro_outro/vertical/` o `assets/videos/intro_outro/horizontal/`,
según el FORMATO elegido, cada uno con sus carpetas `intro/` y `outro/`.

### 7.4 MONTAJE VÍDEOS

```text
ENTRADA → FORMATO → VÍDEOS ENCONTRADOS → Introduce el orden de montaje: → TRANSICIONES → MÚSICA → INTRO / OUTRO → PROYECTO
```

VÍDEOS ENCONTRADOS numera los `.mp4` de la carpeta (`[1] nombre.mp4`,
`[2] …`). En «Introduce el orden de montaje:» se escriben los números
separados por espacios, por ejemplo `2 1 3`: al menos dos, sin repetir; los
que no se escriben no entran. TRANSICIONES («1. Sí», «2. No») une los clips con
un fundido corto o uno detrás de otro. El montaje no lleva subtítulos.

### 7.5 VIDEO + AUDIO | SRT

```text
ENTRADA → FORMATO → VIDEO y AUDIO (si hay varios) → SUBTÍTULOS (1. Sí / 2. No) → con «Sí»: SRT y FAMILIA → PERFIL → AUDIO MÁS CORTO QUE EL VÍDEO (solo si lo es) → PROYECTO
```

Cambia el audio del vídeo por el nuevo. Manda la duración del **vídeo**. Si el
audio nuevo es más corto, el menú AUDIO MÁS CORTO QUE EL VÍDEO ofrece rellenar
el final con «1. SIN MÚSICA» (silencio) o «2. CON MÚSICA», o «3. CORTAR EL
VÍDEO DONDE ACABA EL AUDIO» (el vídeo dura lo que el audio; los subtítulos que
caigan después no salen). Si es más corto por
menos de `video_audio_srt.audio_tail_margin_seconds` de `config/studio.json`
(0,1 s), cuenta como igual: no pregunta ni rellena nada. Con subtítulos, pinta
el SRT **tal cual**, igual que [SRT + VIDEO](#72-srt--video), también con su
archivo de palabras: si pones junto al SRT su `<nombre del SRT>_palabras.json`,
la palabra que suena se enciende a su tiempo en las líneas que no corregiste.

<a id="76-exportar-srt---video"></a>

### 7.6 EXPORTAR SRT

No hace ningún vídeo: solo un SRT. El menú MODO ofrece:

| Modo | Menús | Qué hace | Resultado |
|---|---|---|---|
| TRANSCRIBIR | MEDIA (si hay varios) → PROYECTO | Whisper transcribe el `.mp4` o el `.mp3` | `output/<proyecto>/subtitles/<proyecto>.srt` y, al lado, el tiempo de cada palabra (`<proyecto>_palabras.json`) |
| CONVERTIR | SRT (si hay varios) → FORMATO → SUBTÍTULOS (FAMILIA → PERFIL) → PROYECTO | Corta tu SRT en líneas según el perfil elegido | `output/<proyecto>/subtitles/<proyecto>_<modo>.srt` |

TRANSCRIBIR deja las frases de Whisper tal cual: líneas largas (hasta unos 80
caracteres), buenas para corregir el texto. Para pintarlo, pásalo antes por
CONVERTIR (el resumen lo recuerda).

CONVERTIR no tiene la voz: si el perfil parte cada bloque en palabras, reparte
su tiempo por letras y los tiempos son **estimados** (el resumen lo dice). Para
tiempos exactos, usa TRANSCRIBIR o SOLO VIDEO.

---

## 8. TRADUCTOR

Para entender y escuchar en español un vídeo ajeno que habla en inglés.
Escucha el inglés con Whisper, lo corta en frases, traduce cada frase al
español con Ollama, en tu equipo (sin servicios de Internet), y la lee con la
voz que elijas, cada frase donde se decía en inglés. Sale el vídeo doblado,
con subtítulos en español si los pides, además del texto.

1. Pon el vídeo **MP4 en inglés**, con sonido, en `input/traductor/`. Solo
   cuentan los `.mp4` de esa carpeta, no los de sus subcarpetas
   ([su README](../input/traductor/README_TRADUCTOR.md)).
2. Abre el programa y elige `5. Traductor`.
3. **PROYECTO**: el nombre de la carpeta de salida (si ya existe, la misma
   pregunta de siempre: [apartado 4](#4-menú-principal-y-preguntas-comunes)).
4. **FORMATO**: «1. Vertical» o «2. Horizontal», el del vídeo. Si el vídeo es
   del otro formato (se mira el ancho y el alto como lo enseña un reproductor,
   con el giro de los vídeos de móvil), el programa para con un aviso que lo
   dice: el vídeo nunca se deforma. Sin sonido, también para con un aviso.
5. **VIDEO**: si hay un solo vídeo, se coge sin preguntar; si hay varios, se
   elige por su nombre.
6. **¿Quieres subtítulos?**: «1. Sí» o «2. No». Con «Sí», **FAMILIA** y
   **PERFIL**: los mismos estilos que STUDIO tiene para ese formato, con
   «Volver» al final. En vertical, el primero de los dos menús es el estilo de
   siempre del TRADUCTOR (ESTILO ESTÁNDAR, «Palabra única»): «1» y «1» lo dejan
   como antes. En horizontal hay un solo estilo, «AIVC | Modo Estándar», y no se
   pregunta.
7. **VOZ**: el mismo menú que en GUION, con las mismas voces y en el mismo
   orden. Si la voz elegida falla, el programa para con un aviso: nunca cambia
   de voz por su cuenta. Con Chatterbox, el modelo se carga **una vez** para
   todas las frases (unos 20 s la primera, de 2 a 5 s las demás; en un vídeo
   de 50 s con 9 frases, 47 s de voz en vez de 4 min). Si Chatterbox se para,
   el aviso dice en qué frase.

Luego trabaja solo, sin pausas para revisar:

- **Transcripción** con Whisper en inglés (el de GUION y STUDIO sigue en
  español). Las palabras se juntan en frases: una frase acaba en `.` `?` `!`
  (no en «Mr.», «Dr.»…) o donde el que habla hace una pausa larga. Una frase de
  más de 8 segundos se parte en dos por la coma o la pausa más cercana a su
  mitad (si no hay ninguna, se queda entera).
- **Traducción**, frase a frase: cada frase se traduce sabiendo las de
  alrededor, pero Ollama devuelve solo la suya. El programa comprueba que cada
  respuesta sea la traducción de esa frase y nada más; si no, la pide otra vez
  (la pantalla lo dice). Si tras varios intentos no sale, para con un aviso y
  ya ha dejado el SRT en inglés. Ollama no tiene tiempo límite.
- **Voz en español**, frase a frase: cada frase empieza donde empezaba en
  inglés. Si es más larga que su hueco (hasta que empieza la siguiente), se
  acelera un poco sin cambiar el tono (como mucho 1,25 veces); si aun así no
  cabe, retrasa las siguientes. Nunca se pisan dos frases ni se corta una
  palabra; si la voz acaba después que el vídeo, el último fotograma se queda
  quieto lo que haga falta. El inglés suena debajo, muy bajo.
- **Vídeo final**, con el mismo render que STUDIO (tamaño y calidad de su
  perfil vertical u horizontal). Con subtítulos, el texto es siempre la
  traducción, en el estilo elegido. Los estilos que iluminan la palabra que
  suena (PREMIUM «Negrita con contorno», «Palabra en color»…) funcionan como en
  STUDIO SRT + VIDEO: antes del vídeo, Whisper escucha la voz en español para
  saber cuándo suena cada palabra de la traducción (la pantalla lo dice:
  «ESCUCHANDO LA VOZ EN ESPAÑOL»), y la palabra que suena se ilumina a su
  tiempo, fuera de las zonas seguras. En todos los estilos cada frase se parte
  en trozos como en GUION (con los límites de líneas y letras del estilo), así
  que todos los subtítulos salen del mismo tamaño; cada trozo empieza y acaba
  dentro de su frase. Los estilos que no iluminan la palabra reparten el tiempo
  de cada frase entre sus trozos según sus letras.

Sale en `output/<proyecto>/`:

| Archivo | Qué es |
|---|---|
| `<proyecto>_en.srt` | Lo que se dice en inglés, una frase en cada bloque, con sus tiempos |
| `<proyecto>_es.srt` | Las mismas frases en español, con los mismos tiempos |
| `<proyecto>_bilingue.txt` | Cada frase con su tiempo, en inglés y debajo en español, para leerlo de corrido |
| `<proyecto>_voz_es.mp3` | La voz en español sola, cada frase en su sitio |
| `video/<proyecto>.mp4` | El vídeo doblado (con subtítulos si los pediste) |
| `subtitles/<proyecto>.srt` y `subtitles/<proyecto>_<modo>.srt` | Con subtítulos: las frases en español con los tiempos de la voz, y lo que se pinta (cada frase partida en los trozos del estilo) |
| `subtitles/<proyecto>_palabras.json` | Además, con un estilo que ilumina la palabra: cuándo suena cada palabra de la traducción (el mismo archivo de palabras que STUDIO) |
| `registro.txt` | El registro de la ejecución (como en todas las rutas) |

Al final sale el resumen con el formato, el vídeo, cuántas frases y palabras
hay, cuántas se partieron, cuántas hubo que pedir otra vez a Ollama, la voz,
cuántas frases se aceleraron o se retrasaron y cuántos segundos se añadieron,
los subtítulos (y, con palabra que se ilumina, cuántas palabras tomaron el
tiempo que oyó Whisper), los archivos y lo que tardó cada paso.

Los valores (carpetas, idiomas de Whisper, cómo se cortan las frases, cuántas
veces se pide una frase, cuánto se acelera la voz, el volumen del inglés, los
perfiles y el estilo por defecto de cada formato, nombres de los archivos) están en
`config/translator.json`, y el modelo de Ollama en la sección `translator` de
`config/ai.json`: [ARCHITECTURE.md, apartado 21](ARCHITECTURE.md#21-traductor).

---

## 9. Dónde sale el resultado

Todo se escribe en `output/<proyecto>/`. Lo principal de cada ruta:

| Ruta | Resultado principal |
|---|---|
| «Proyecto completo» y «Proyecto completo sin subtítulos» | `video/<proyecto>.mp4` |
| «Solo audio» | `audio/voz.mp3` (locución) y `audio/audio_final.mp3` (con música) |
| «Audio + subtítulos» | Lo anterior y `subtitles/subtitulos.srt` |
| «Audio + subtítulos + storyboard» | Lo anterior y `storyboard/storyboard.json` |
| DISEÑO | Una imagen en `images/` o un clip en `video_clips/` |
| STUDIO | `video/<proyecto>.mp4` y, si hay subtítulos, los SRT de `subtitles/` ([apartado 7](#dónde-sale-el-resultado)) |
| TRADUCTOR | `video/<proyecto>.mp4` (el vídeo doblado), `<proyecto>_voz_es.mp3`, `<proyecto>_en.srt`, `<proyecto>_es.srt` y `<proyecto>_bilingue.txt` ([apartado 8](#8-traductor)) |

Cada ejecución deja además `registro.txt`: lo que salió en la terminal, con la
hora, y los detalles técnicos que no salen en pantalla (cómo se montó el vídeo,
de dónde salen los tiempos de los subtítulos, lo que escribió Whisper…). Si algo
sale raro, ese archivo dice qué pasó.

Lista completa de carpetas y archivos:
[ARCHITECTURE.md, apartado 10](ARCHITECTURE.md#10-salida). `output/` está fuera
de Git: se puede borrar cuando quieras.

### Eliminar output

En PROYECTO, cuando el nombre ya existe, «3. Eliminar output» pregunta una sola
vez:

```text
¿Eliminar?

1. Sí
2. No
```

- No hay respuesta por defecto: hay que escribir 1 o 2.
- **Sí**: borra **todos** los proyectos de `output/` menos
  `output/default_project` (que nunca se borra), vacía las carpetas que el
  programa deja en ComfyUI (`aivc_flux` y `aivc_wan_lossless` de
  `ComfyUI/ComfyUI/output/`, `wan_i2v` y `aivc_kontext` de
  `ComfyUI/ComfyUI/input/`; nada más de ComfyUI) y sigue creando el vídeo con
  el nombre que escribiste.
- **No**: no borra nada y vuelve a las tres opciones.
- Si un archivo de un proyecto está abierto en otro programa (un reproductor,
  un editor de vídeo…), lo dice, **no borra nada** y vuelve a las tres
  opciones: ciérralo y vuelve a intentarlo.
- Si el nombre era `default_project`, esa carpeta se queda y vuelven las tres
  opciones.

---

## 10. Problemas frecuentes

Cuando algo falla, la terminal muestra siempre el mismo bloque: `ERROR`, qué
pasa, la operación y qué hacer. Por ejemplo, en MONTAJE VÍDEOS sin vídeos:

```text
ERROR
No se encontró ningún archivo MP4 en input\studio\montaje_videos.
Operación: STUDIO/montaje_videos
Acción recomendada: Pon en esa carpeta dos o más vídeos .mp4 y vuelve a intentarlo.
```

La tabla recoge los mensajes más frecuentes:

| Lo que ves | Qué hacer |
|---|---|
| «No se pudo completar la solicitud a Ollama.» | Arranca Ollama y comprueba que el modelo esté descargado ([INSTALL.md](INSTALL.md)) |
| «ComfyUI no pudo generar la imagen solicitada.» o «… el clip de video solicitado.» | Comprueba que ComfyUI esté abierto en `http://127.0.0.1:8188` |
| «No se puede sobrescribir el proyecto «X» porque uno de sus archivos está siendo utilizado por otro programa.» | Cierra el programa que tiene abierto ese archivo (reproductor, editor de vídeo…) y vuelve a lanzar |
| «El archivo input/guion.txt está vacío.» o «No existe input/guion.txt.» (lo mismo con `input/tema.txt`) | Escribe el guion en `input/guion.txt` (Guion) o el tema en `input/tema.txt` (Imagen y Video) y vuelve a lanzar |
| «El diseño visual manual está vacío: input/guion_imagen.txt.», «El diseño visual de vídeo está vacío: input/guion_video.txt.» o «No existe el diseño visual …» | Escribe el diseño en ese archivo ([apartado 6](#6-diseño)) y vuelve a lanzar |
| «No hay archivos MP4 disponibles para INTRO en assets/videos/intro_outro/vertical/intro/.» (o para OUTRO, o en `horizontal/`) | Pon al menos un `.mp4` en esa carpeta o elige otra opción en INTRO / OUTRO |
| «No existe la carpeta de música: assets\music», «No se encontraron pistas musicales válidas en: assets\music» o «No existe la carpeta de overlays: assets\videos\overlays» | La música y los overlays no vienen con el proyecto: pon los tuyos ([assets/README.md](../assets/README.md)) o elige «Sin música» u OVERLAYS «No» |
| «No existe la carpeta de entrada STUDIO: input\studio\montaje_videos» (o «… para INTRO / OUTRO: input\studio\intro_outro.», «… VIDEO + AUDIO \| SRT: input\studio\video_audio_srt.», «… EXPORTAR SRT: input\studio\exportar_srt\transcribir») | Crea esa carpeta y pon en ella los archivos del modo ([apartado 7](#qué-archivo-va-en-cada-carpeta)) |
| «No se encontró ningún archivo … en input\studio\…» | Pon el archivo con la extensión correcta en la carpeta del modo ([apartado 7](#qué-archivo-va-en-cada-carpeta)) |
| «El archivo SRT de STUDIO debe estar codificado en UTF-8», «… está vacío» o «… no contiene cues utilizables» | Guarda el `.srt` en UTF-8 y revisa el formato de sus bloques |
| «No se pudo sacar el audio de input\studio\exportar_srt\transcribir\… para transcribirlo.» | El `.mp4` no es un vídeo válido o no tiene sonido: usa otro |
| «Solo se encontró un archivo MP4 en input\studio\montaje_videos.» | Pon en esa carpeta dos o más vídeos `.mp4` y vuelve a lanzar |
| «Selecciona al menos dos clips para MONTAJE VÍDEOS.» | Escribe dos o más números de clip separados por espacios |
| «No existe la carpeta de entrada del TRADUCTOR: input/traductor» o «No hay ningún vídeo MP4 en input/traductor.» | Pon el vídeo `.mp4` en inglés en `input/traductor/` ([apartado 8](#8-traductor)) |
| «El vídeo «X» es horizontal (… × …) y elegiste el formato Vertical.» (o al revés) | Vuelve a lanzar y elige el formato del vídeo: el TRADUCTOR no deforma el vídeo |
| «El vídeo «X» no tiene audio: el TRADUCTOR necesita la voz en inglés.» | Usa un vídeo con sonido |
| «Ollama no dio una traducción válida de la frase N tras 3 intentos …» | Vuelve a lanzar. Si se repite, mira esa frase en `<proyecto>_en.srt` y `registro.txt` (las respuestas de Ollama) |
| «ERROR INTERNO / Se produjo un error interno inesperado. / Operación: Ejecución principal / Diagnóstico técnico: logs/error_interno_….txt» | Es un fallo del programa, no de tus archivos. El detalle queda en ese archivo de `logs/`: avisa, adjunta el archivo (puede incluir rutas de tu equipo) y di qué ruta y qué opciones elegiste. Si no sale la línea «Diagnóstico técnico», el archivo no se pudo guardar: copia las líneas de la terminal |
| «No se puede borrar «X»: uno de sus archivos está abierto en otro programa. No se ha borrado nada; …» | Cierra el programa que tiene abierto ese archivo y vuelve a elegir «3. Eliminar output» en PROYECTO |
| «ADVERTENCIA: No se pudo borrar de ComfyUI «…»: sigue en uso. Puede borrarlo a mano.» | ComfyUI aún tiene abierto ese archivo. El programa lo vuelve a intentar al empezar cada vídeo y con «Eliminar output» de PROYECTO; también puedes borrar esa carpeta a mano con ComfyUI cerrado |
| Una generación tarda mucho | Es normal: Ollama y Wan no tienen tiempo límite. Espera o córtala con Ctrl+C |
| Falta una dependencia o un programa externo | [INSTALL.md](INSTALL.md) |

---

Copyright © 2026 Juan Bautista Galisteo Marqués.

AI Visual Composer es obra de Juan Bautista Galisteo Marqués, que lo creó y lo
mantiene.
