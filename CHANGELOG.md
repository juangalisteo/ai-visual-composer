# Changelog

Aquí se registran los cambios importantes de AI Visual Composer.

---

## [Sin publicar]

### Eliminado

- **IMAGEN, VIDEO y DISEÑO salen del programa.** El menú principal queda en
  «1. Guion · 2. Studio · 3. Traductor». Ya no están el guion escrito por la IA a
  partir de un tema (`input/tema.txt`), los clips de Wan ni la imagen o el clip
  sueltos de DISEÑO (`input/guion_imagen.txt`, `input/guion_video.txt`). GUION
  ya no pregunta DESTINO: después de Guion sale MODO. STUDIO y TRADUCTOR no
  cambian. Salen también los perfiles `imagen` y `video`, el workflow
  y los prompts de Wan, los prompts del guion y la sección `script` de
  `config/ai.json`. La versión completa está en la
  [Release v3.2.0](https://github.com/juangalisteo/ai-visual-composer/releases/tag/v3.2.0).
- **El programa deja de generar imágenes con IA.** GUION hace siempre el vídeo con
  tus fotos («Mis fotos»): ya no salen IMÁGENES, CALIDAD DE IMAGEN ni
  PROTAGONISTA, y ComfyUI (Flux, Turbo-Alpha y Flux Kontext) ya no hace falta para
  nada. Salen los personajes, el control de desnudos (`nudenet`, también de
  `requirements.txt`), los prompts de imagen, `config/comfyui*.json`, la
  configuración de los personajes, `images` de los perfiles de GUION, `image_guidance`
  de `config/formats.json`, el menú de `config/image_source.json` y
  `certification/`. La espera de las fotos queda en «1. Ya están las fotos» (`0`
  cancela). «Eliminar output» ya no toca ComfyUI.
- **El modo «Audio + subtítulos + storyboard» de GUION**, con las descripciones de
  las escenas que hacía Ollama. MODO queda en «1. Proyecto completo · 2. Solo
  audio · 3. Audio + subtítulos · 4. Proyecto completo sin subtítulos · 5. Volver»
  y GUION ya no usa Ollama: solo lo necesita el TRADUCTOR. Salen sus prompts
  (`tones/`, `tasks/`, `formats/`, `templates/` y `criteria/`), la sección
  `storyboard` de `config/ai.json` y `tone` de los perfiles de GUION. Las escenas
  se cortan igual que antes.
- **Las voces de Kokoro (Alex y Dora).** VOZ queda en las voces clonadas,
  Chatterbox, Piper Carlfm y Piper Davefx.
- **El ritmo de las voces (`pacing`)**, un dato que ya no usaba nada: un documento
  de voz que lo declare da error de configuración, como con cualquier clave que no
  existe.

### Añadido

- **«Mis fotos»: el vídeo con tus fotos en lugar de imágenes hechas con IA.**
  En «Proyecto completo» (con o sin subtítulos), las escenas se cortan sin pedir
  descripciones a Ollama. Tras el guion, la voz, los subtítulos y las
  escenas, el programa crea `output/<proyecto>/mis_fotos/` con `escenas.txt`
  (número, tiempos y lo que se dice en cada escena), pide «Mete N fotos
  verticales (9:16)» (u «horizontales (16:9)», según el formato) «llamadas 1, 2,
  3… (JPG o PNG)» y espera con «1. Ya están las fotos». Si faltan,
  sobran, se repiten, tienen otro nombre u otra extensión o no se abren, lo
  dice y vuelve a esperar. Cada foto se adapta al tamaño del formato
  (`video_style` del perfil: 1080×1920 o 1920×1080): se escala hasta cubrir el
  cuadro y se recorta al centro, sin deformar. El vídeo se monta como siempre. Los
  textos, extensiones y carpeta, en `config/image_source.json`. El registro
  dice «Imágenes: mis fotos (N)», y el resumen lo mismo, con el tiempo de
  espera.
- **Los estilos de subtítulos de STUDIO, también en el TRADUCTOR.** Tras
  «¿Quieres subtítulos? Sí» salen FAMILIA y PERFIL con los mismos estilos que
  STUDIO tiene para el formato del vídeo (vertical u horizontal) y «Volver» al
  final. El estilo de siempre del TRADUCTOR (en vertical, ESTILO ESTÁNDAR
  «Palabra única») es el primero de los dos menús:
  «1» y «1» pintan lo de antes. Ese estilo por defecto sigue en
  `config/translator.json` (`subtitle_profile`) y, si no existe, el programa
  para antes de los menús con un error de configuración en español.
- **La palabra que suena, a su tiempo, en la traducción.** Los estilos que
  iluminan la palabra que suena (PREMIUM «Negrita con contorno», «Palabra en
  color»…) iluminan cada palabra de la traducción a su tiempo, fuera de las
  zonas seguras de `config/subtitle_safe_areas.json`. Para saber cuándo suena
  cada palabra, Whisper escucha la voz en español ya doblada
  (`voice_language`, nuevo en `config/translator.json`) y cada palabra de la
  traducción toma el tiempo de la que oyó; las que no oye reparten por letras
  el tiempo que queda entre sus vecinas. Sale
  `subtitles/<proyecto>_palabras.json` junto al SRT, y el resumen dice cuántas
  palabras tomaron el tiempo de Whisper. Con los demás estilos no se escucha
  nada y todo es como antes.
- **Subtítulos del TRADUCTOR del mismo tamaño en todos los estilos.** Cada
  frase de la traducción se parte en trozos como en GUION, con los límites de
  líneas y letras del estilo elegido, en lugar de pintarse entera y encogida:
  ya no salen unos subtítulos grandes y otros pequeños. Cada trozo empieza y
  acaba dentro de su frase. Con palabra activa, cada trozo usa el tiempo de sus
  palabras; con los demás estilos, el tiempo de la frase se reparte entre sus
  trozos según sus letras. Las palabras son las de la traducción, con las
  mayúsculas y los signos que quita el estilo, como en GUION.
- **PRIMADO NEGATIVO: la segunda voz, en amarillo.** En «Con interfaz» y «Sin
  interfaz», un subtítulo de SRT + VIDEO que empieza por `*` (con o sin espacio
  detrás) se pinta en amarillo #F0C50F y sin el `*`; los demás, en blanco. El
  SRT se sigue pintando tal cual (mismas palabras, tiempos y cortes). Color y
  marca en el perfil (`render_style.second_voice`; si falta uno de los dos,
  error en español). Al terminar SOLO VIDEO, la línea `SRT agrupado` del
  resumen dice dónde queda el SRT agrupado que se pintó, para corregirlo,
  marcarlo y usarlo en SRT + VIDEO.

### Cambiado

- **Los números se leen y se subtitulan en palabras, en todo el programa.**
  «2027» se lee y se pinta «dos mil veintisiete»; «25 %», «veinticinco por
  ciento»; «10:30», «diez y media»; «1.º», «primero»; «21 veces», «veintiuna
  veces». La voz clonada leía mal algunos años escritos con cifras. Vale para
  todas las voces, los subtítulos de GUION y TRADUCTOR, y lo que
  escribe Whisper en STUDIO SOLO VIDEO y EXPORTAR SRT → TRANSCRIBIR. No cambian
  `guion.txt`, el `_en.srt` del TRADUCTOR ni un SRT tuyo (SRT + VIDEO, VIDEO +
  AUDIO | SRT y CONVERTIR). «mp3», «H2O» o «COVID-19» se quedan como están. Un
  número no se parte entre dos líneas o grupos si cabe entero. Palabras y listas,
  en `config/numbers_to_words.json`; casos, en `docs/SUBTITLES.md`, apartado 10.
- **«AIVC | Modo Estándar», el estilo de subtítulos por defecto del sistema en
  horizontal.** Es el único horizontal en GUION, STUDIO y TRADUCTOR: el que se llamaba «Modo Conciencia | Línea única», con la misma
  letra, tamaño, posición, sombra y cortes por frases (familia `aivc`, perfil
  `aivc_modo_estandar`). Salen del horizontal «Modo Conciencia | Línea única» y
  los dos de ESTILO ESTÁNDAR, «Línea única» y «Palabra por palabra»; los modos de
  corte siguen en el programa para los próximos estilos. En STUDIO SRT + VIDEO el
  SRT se pinta tal cual. El vertical no cambia.
- **Con un solo estilo de subtítulos en el formato, no se pregunta.** En
  horizontal ya no salen FAMILIA ni PERFIL: se usa el que hay y se dice en una
  línea, «Subtítulos: AIVC | Modo Estándar» (texto en `single_subtitle_style`,
  nuevo y obligatorio en `config/menu_navigation.json`). Con dos o más estilos,
  los menús vuelven solos.
- **«Modo Conciencia | Línea única» (hoy «AIVC | Modo Estándar»): letra más
  grande y cortes por frases.** La mayúscula pasa de 28 a 42 px (`font_size` 28,
  `margin_v` 19, misma altura en pantalla) y cada línea lleva como máximo 42
  letras. Las líneas acaban donde
  acaba la frase si cabe, no juntan el final de una con un trozo de la siguiente y
  no terminan en palabras cortitas ni en las que abren idea («porque», «pero»…;
  lista nueva en `config/single_line.json`). Una línea de menos de 1 s
  (`min_duration`) se alarga en el silencio que la sigue; si no hay bastante y es
  una frase entera («¿Por qué?»), va con el principio de la siguiente o, si no
  cabe, con el trozo final de la anterior. Lo activa `sentence_breaks` en su
  `cue_policy`; los demás estilos salen igual.
- **«Modo Conciencia | Podcast» y «Modo Conciencia | Línea única», en Poppins
  SemiBold** en vez de Oswald («Palabra única» sigue en Oswald). Es más ancha, así
  que cambian el tamaño y el margen para que las mayúsculas midan casi lo mismo
  (Podcast, de 64 a 58 px) y la línea base quede donde estaba: `font_size` 22 y
  `margin_v` 52 (los de Línea única, en el punto anterior). La fuente
  (`Poppins-SemiBold.ttf`, SIL OFL 1.1, de Google Fonts) viene con el proyecto y su
  licencia está en `assets/licenses/OFL_Poppins.txt`.
- **PRIMADO NEGATIVO: «Marco» pasa a ser «Primado Negativo | Con interfaz».**
  Es el estilo de los vídeos con el marco de tira de película: el subtítulo va
  en la franja negra de debajo del clip. Gotham Narrow Bold blanca, sin
  contorno, caja ni sombra, con el texto tal como viene (sin pasar a
  mayúsculas). Cada línea del SRT sale entera en una línea, centrada y sin
  animación. La primera línea está siempre a ~71 % de la altura; si una frase
  no cabe en el ancho (996 px), pasa a dos líneas con la misma letra y la
  segunda va debajo. En SOLO VIDEO cada subtítulo es un grupo de 2–3 palabras
  según la voz (16 letras como máximo), con sus comas y su punto. Archivo e
  identidad renombrados a `primado_negativo_con_interfaz`.
- **PRIMADO NEGATIVO: «Tres palabras» pasa a ser «Primado Negativo | Sin
  interfaz».** Es el estilo de los vídeos a pantalla completa, sin marco.
  Montserrat Medium blanca (viene con el proyecto) en MAYÚSCULAS, con sus
  tildes y con ¿? ¡! y …, sin comas ni puntos, sin contorno ni caja y con una
  sombra negra muy suave para que se lea sobre zonas claras. En SOLO VIDEO,
  grupos de 1 o 2 palabras, a veces 3, según la voz (10 letras como máximo);
  nada en pantalla en los silencios ni en la música. Sin animación. La primera
  línea está siempre a ~70 % de la altura (mayúscula de 34 px); si un grupo no cabe, pasa a dos líneas con la
  misma letra y la segunda va debajo. En SRT + VIDEO se pinta el SRT tal cual,
  en mayúsculas. Archivo e identidad renombrados a
  `primado_negativo_sin_interfaz`.
- **PRIMADO NEGATIVO: «Con interfaz», con la letra más pequeña.** La
  mayúscula mide ~45 px en 1080×1920 (antes, 49 px); la primera línea sigue
  centrada a ~71 % de la altura y, si la frase no cabe, la segunda línea va
  debajo con el interlineado de la letra nueva.

### Corregido

- **TRADUCTOR no cuenta las abreviaturas como frases.** «Sr.», «Mr.» o «Dr.» ya
  no hacen rechazar una traducción por «más frases que el original».
- **Un número con coma va entero en una línea** al cortar subtítulos («uno coma
  cinco»), y un símbolo compartido en un rango se dice una vez al final («cinco
  a diez dólares», «un a dos millones de dólares»).
- **Las voces clonadas aceptan `menu_label` como «{name}»**, sin rechazarlo por
  mostrar un nombre vacío en la comprobación de la plantilla; al releer sin
  `synthesize_many`, cada audio se lee antes de sintetizar el siguiente.
- **INTRO / OUTRO normaliza al `time_base` del vídeo principal**, para que un
  vídeo copiado sin recodificar y su recurso normalizado se puedan concatenar.
- **Un fallo de FFmpeg en STUDIO da un error FFMPEG claro**, no un error interno.
- **SRT + VIDEO y VIDEO + AUDIO | SRT no aplican `roll_up`** al SRT original:
  cada cue se pinta tal cual. Un SRT UTF-8 con BOM se acepta, y el desplazamiento
  `offset` solo cambia las líneas de tiempos, nunca el texto de los subtítulos.
- **Los subtítulos miden la altura de línea como libass.** El recuadro de la
  palabra activa y las líneas de `roll_up` usan el tamaño ASS de la fuente (con
  su escala vertical), no la altura de las métricas de PIL.
- **Los micro-cues fusionados duran al menos el mínimo visible**, y una palabra
  de 0 s al final de una línea ya no devuelve la línea entera a tiempos
  aproximados por letras.
- **`render_style.offset` también desplaza los tiempos por palabra** de los
  efectos, igual que el SRT; `second_voice` conserva color y oculta la marca
  también con `roll_up`.
- **La voz avisa de una configuración mal escrita en el menú VOZ.** Un JSON roto
  o un documento de voz con una clave que falta o sobra da un error CONFIG en
  español que nombra el archivo, en vez de un error interno. `ConfigManager`
  también nombra el archivo al validar la voz elegida.
- **VIDEO + AUDIO | SRT con «2. CON MÚSICA» sin pistas** da el error de recurso
  que falta (con la acción de `assets/README.md`), no un error interno.
- **MONTAJE VÍDEOS centra los clips** al normalizarlos y en las transiciones: el
  relleno vertical usaba `(oh-ih)` en lugar de `(oh-ih)/2`.
- **Cada palabra de los subtítulos sale cuando se dice.** Whisper ponía algunas
  palabras hasta 0,7 s tarde o con 0 s de duración, aunque hubiera voz. Ahora,
  tras Whisper, un modelo de voz en español (wav2vec2, Apache 2.0, fuera de Git:
  paso nuevo en `docs/INSTALL.md`) oye qué letra suena en cada momento y coloca
  ahí cada palabra. Vale para GUION, IMAGEN, VIDEO, STUDIO SOLO VIDEO, EXPORTAR
  SRT → TRANSCRIBIR y la voz en español del TRADUCTOR; SRT + VIDEO sigue
  pintando el SRT tal cual. Valores en `config/word_alignment.json`.
- **«Modo Conciencia | Palabra única» ya no parpadea** (GUION, IMAGEN, VIDEO y
  STUDIO): ninguna palabra se ve menos de 0,2 s. Donde se habla demasiado
  deprisa, se ven dos palabras juntas. Es `cue_policy.min_word_display`, que
  cada estilo puede activar.
- **Grupos de 3 palabras como máximo** en los estilos de `three_two_words`
  (Podcast, Primado Negativo, Tres palabras…): uno de 4 se parte en 2 + 2 («ya
  que / el conocimiento») o, si el corte deja una palabra cortita al final, en
  3 + 1 («y sin una / iniciación»), siempre que la que queda sola no sea cortita.
  «Que» y «ya» sí pueden cerrar un trozo (`max_group_words` y `can_close_group`
  de `config/three_two_words.json`).
- **Ningún grupo de subtítulos parpadea por debajo de 0,2 s.** Con palabras de
  0 s de Whisper, «Y TÚ NO» salía 0,03 s en «Sin interfaz»: no cabía junto al
  grupo siguiente. Ahora un grupo de `three_two_words` más corto que
  `min_group_seconds` (también de 0 s) se junta con el de al lado como antes y,
  si no puede, dura ese mínimo tomando el silencio o el tiempo que le sobra al
  grupo vecino, sin solaparse.
- **«...» escrito con tres puntos ya no se pierde.** Cuenta como «…» en todos los
  estilos: los que quitan los puntos pero dejan «…» lo dejan tal cual.
- **La voz clonada ya no puede saltarse frases.** Chatterbox a veces leía la
  primera frase de un párrafo y se saltaba las demás, y la comprobación con
  Whisper no lo veía. Ahora compara las palabras que oye en cada trozo con las
  del texto (sin mayúsculas, signos ni tildes, con tolerancia a errores pequeños
  de Whisper): si faltan más de las permitidas, el trozo se vuelve a leer con
  otra semilla y, si siguen faltando, el programa para con un error que dice el
  trozo y la frase que falta; nunca sigue con un audio incompleto ni cambia de
  voz. En GUION, IMAGEN, VIDEO y el TRADUCTOR. El registro cuenta las lecturas
  de nuevo por palabras que faltan. Valores y textos en
  `config/cloned_voices.json`.
- **Aviso de palabras del guion que el audio no dice.** Al hacer los
  subtítulos con guion, si Whisper no oye palabras del guion en el audio, la
  terminal y el registro lo avisan («AVISO: el audio no dice N palabras del
  guion: «…»»). Los subtítulos se hacen como antes. Textos en
  `config/unheard_script_words.json`.

---

## [3.1.0] - 2026-12-09

### Resumen

La versión de la voz clonada: el programa lee los vídeos con tu propia voz a
partir de una grabación, en GUION, IMAGEN, VIDEO y el TRADUCTOR, y es la voz por
defecto si hay alguna. Además, cuatro personajes fijos con retrato en «Mis
personajes», «Volver» en todos los menús, subtítulos PREMIUM y una persona
protagonista que se mantiene igual en todas sus escenas.

### Añadido

- **Voces clonadas.** Cada WAV de `assets/voces_clonadas/` es una voz del menú
  VOZ de GUION, IMAGEN, VIDEO y el TRADUCTOR, con el nombre del archivo:
  `Juan.wav` (la voz del autor, en Git con el proyecto) sale como «1. Juan (voz
  clonada)». Las clonadas van primero, por orden alfabético, y detrás las cinco
  de serie; la primera del menú es la voz por defecto. Sin ningún WAV, el menú
  es el de siempre. Las lee Chatterbox con la grabación como referencia,
  preparada una sola vez por vídeo. Antes de crear el proyecto (en el
  TRADUCTOR, antes de Whisper) se comprueba que la grabación existe, se puede
  leer y dura al menos 6 s; si no, el programa para con un error en español y
  nunca cambia de voz por su cuenta.
  - **Volumen:** se iguala al de Chatterbox de serie (objetivo −16,9 LUFS;
    queda en −17,8/−18,1, antes −23,6) sin cortar picos (pico real máximo
    −1,5 dBTP). En el TRADUCTOR, todas las frases llevan la misma ganancia, de
    modo que ninguna queda más floja que otra (antes, hasta 5,2 dB entre
    frases; ahora 1,4).
  - **Ritmo propio medido** (15,17 letras/s y 3,05 palabras/s), con el que se
    calcula la extensión de un guion por tema; las escenas y los subtítulos
    siguen, como siempre, los tiempos reales de la voz.
  - **Sin ruidos ni palabras cortadas:** ver «Corregido».
  - El nombre de la voz sale en el registro y en el resumen. Todo se declara
    en `config/cloned_voices.json`. **Uso responsable:** solo voces propias o
    de alguien que haya dado su permiso (docs/VOICEOVER.md §9).
- **«Mis personajes»: Hombre, Mujer, Alma y Juan, con retrato.** PROTAGONISTA
  → «Mis personajes» muestra «1. Hombre · 2. Mujer · 3. Alma · 4. Juan ·
  5. Volver». Cada ficha de personaje declara su retrato en
  `assets/personajes/` (`reference_image`, en Git con el proyecto): el
  programa no dibuja uno nuevo y Flux Kontext parte de esa imagen en las
  escenas en las que sale la persona. Con retrato, `reference_seed` es
  opcional (los retratos hechos fuera del programa no tienen semilla); si
  falta la imagen, o no hay retrato ni semilla, el programa para con un error
  de configuración en español.
- **«Volver» en todos los menús.** Todos los menús menos el principal llevan
  «Volver» como última opción: vuelve al paso anterior con lo que ya se había
  elegido antes de él, y desde el primer paso de GUION, IMAGEN, VIDEO, STUDIO
  o TRADUCTOR, al menú principal. Ya no hace falta salir con 0 y empezar de
  nuevo por una equivocación. No lo llevan el menú principal, el menú de un
  proyecto que ya existe («Poner otro nombre» ya vuelve al nombre) ni la
  confirmación «¿Eliminar?» (su «No» ya vuelve). «0» sigue cancelando. El
  texto está en `config/menu_navigation.json`; «Mis personajes» usa ya ese
  mismo «Volver».
- **«Eliminar output» en PROYECTO, ahora seguro.** Cuando el nombre del
  proyecto ya existe, el menú tiene tres opciones: «1. Sobrescribir» (borra
  solo ese proyecto, como antes), «2. Poner otro nombre» (como antes) y
  «3. Eliminar output». Esta pregunta una sola vez «¿Eliminar?» con «1. Sí ·
  2. No», sin respuesta por defecto (hay que escribir 1 o 2). Con «Sí» borra
  todos los proyectos de `output/` menos `output/default_project`, que nunca
  se borra, vacía las carpetas que el programa deja en ComfyUI (`aivc_flux` y
  `aivc_wan_lossless` de su `output/`, `wan_i2v` y `aivc_kontext` de su
  `input/`; nada más de ComfyUI) y sigue creando el vídeo con ese nombre. Con
  «No» no borra nada y vuelve a las tres opciones. Si un archivo de un
  proyecto está abierto en otro programa, lo dice, no borra nada (cada
  proyecto se renombra antes de borrarlo y Windows no deja renombrarlo con un
  archivo abierto) y vuelve a las tres opciones. Sale igual en todos los
  componentes que piden nombre de proyecto; el menú principal solo tiene los
  componentes. Textos en `config/existing_project.json`.
- **Cada vídeo es distinto aunque el guion sea el mismo** (GUION, IMAGEN y
  VIDEO). Cada vídeo saca una semilla al empezar y de ella salen las de sus
  imágenes, el retrato de la protagonista y los clips de Wan; sale en el
  registro, en el resumen y en los manifiestos, para poder repetir un vídeo.
  `"seed_mode": "fixed"` en `images` del perfil vuelve a la semilla fija.
  DISEÑO no cambia.
- **PROTAGONISTA «Personaje aleatorio»** (la segunda opción del menú).
  Ollama lee el guion e inventa una
  persona que encaje con la historia y no se parezca a los personajes fijos;
  su ficha se guarda en `images/protagonista.json` del proyecto. Si Ollama no
  da una ficha válida, el vídeo se para con un error (nunca cambia solo a
  otra opción).
- **PROTAGONISTA: la misma persona en todas sus escenas** (GUION, IMAGEN y VIDEO
  en «Proyecto completo», con o sin subtítulos; menú nuevo después de CALIDAD
  DE IMAGEN, «1. No» como siempre). Con «2. Sí», el storyboard marca las
  escenas en las que sale el personaje de la ficha configurada; el
  programa hace su retrato de referencia con Flux y esas escenas las genera
  **Flux Kontext** (GGUF Q4_K_M) a partir del retrato, pidiendo que no mire a
  cámara ni copie la pose del retrato. Cada escena de Kontext tarda ~170 s en
  el portátil de 8 GB. Necesita el modelo y el nodo GGUF de ComfyUI
  ([INSTALL.md](https://github.com/juangalisteo/ai-visual-composer/blob/v3.2.0/docs/INSTALL.md#flux-kontext-protagonista)); sin ellos, «Sí»
  se para con un error CONFIG antes de empezar.
- **Clips con personas a más tamaño en VIDEO (vertical).** Las escenas con
  personas se generan con Wan a 576×1024 en vez de 448×800: la cara ya no
  cambia a lo largo del clip (unos 240 s por clip en vez de 135). Si a ese
  tamaño Wan se queda sin memoria, esa escena va con su imagen y un zoom suave
  en vez de parar el vídeo. Se declara en `people` del documento Wan
  ([ARCHITECTURE.md §17](https://github.com/juangalisteo/ai-visual-composer/blob/v3.2.0/docs/ARCHITECTURE.md)).
- **Familia de subtítulos PREMIUM** (solo vertical, en GUION, IMAGEN, VIDEO y
  STUDIO; la última del menú FAMILIA), con dos perfiles:
  - **«Negrita con contorno»**: Montserrat Black en MAYÚSCULAS, blanca con
    contorno negro grueso y sombra suave, 2–3 palabras cada vez, la palabra
    que suena en amarillo (`#FFE14D`), centrada a ~66 % de la altura (por
    debajo de la boca en los vídeos de cara).
  - **«Cine documental»**: Playfair Display SemiBold cursiva, la frase en una
    o dos líneas bajo una línea fina blanca, con sombra suave, a ~72 % de la
    altura.
  Con texto normal, los dos quedan fuera de las zonas seguras de TikTok e
  Instagram, y una línea que no cabe se encoge (ver más abajo). En SRT + VIDEO
  el SRT se sigue pintando tal cual. Ver
  [SUBTITLES.md](docs/SUBTITLES.md#3-perfiles-por-componente-y-formato).
- **La palabra que suena, a su tiempo en STUDIO SRT + VIDEO.** SOLO VIDEO y
  EXPORTAR SRT → TRANSCRIBIR guardan junto a cada SRT un archivo con el tiempo
  de cada palabra que oyó Whisper (`<nombre>_palabras.json`; el final del
  nombre, en `config/studio.json`). Si SRT + VIDEO lo encuentra junto a su SRT,
  la palabra resaltada (como el amarillo de «Negrita con contorno») se enciende
  cuando suena, en vez de repartirse por letras (antes, hasta 0,4 s antes o
  después). El texto y los tiempos de cada línea siguen tal cual. Si una línea
  se corrigió a mano y sus palabras ya no son las del archivo, esa línea va por
  letras, como antes, y la terminal avisa de cuántas. Sin el archivo, todo como
  antes. VIDEO + AUDIO | SRT hace lo mismo con su SRT. Los SRT que saca Whisper
  no cambian. Ver
  [SUBTITLES.md §8](docs/SUBTITLES.md#8-tiempos-por-palabra-de-los-efectos).
- **Encoger hasta caber**: clave nueva y opcional `shrink_to_fit` en el
  `render_style` de cualquier perfil dinámico. Una línea que no cabe (en más
  líneas de las permitidas, fuera del vídeo o encima de una zona que el perfil
  declara prohibida) se pinta más pequeña, hasta un tamaño mínimo del perfil;
  las demás no cambian. Un valor que no vale es un error CONFIG en español. La
  llevan los 8 perfiles PREMIUM, con las zonas seguras del vídeo vertical: una
  palabra muy larga o una línea de SRT muy larga quedan dentro y la Negrita ya
  no sube a tapar la cara. Las zonas seguras de cada formato están en un solo
  sitio, `config/subtitle_safe_areas.json` (hoy, las del vertical); un perfil
  puede declarar las suyas. Ver
  [SUBTITLES.md §5](docs/SUBTITLES.md#5-render_style-cómo-se-ve).
- **Dos fuentes nuevas** en `assets/fonts/`, archivos fijos oficiales con
  licencia SIL OFL 1.1: `Montserrat-Black.ttf` (repositorio de Montserrat) y
  `PlayfairDisplay-SemiBoldItalic.ttf` (Google Fonts), declaradas en
  `config/fonts.json`. Sus licencias, en `assets/licenses/`. Ver
  [assets/README.md](assets/README.md).
- **Sombra suave y línea fina en los subtítulos dinámicos**: claves nuevas y
  opcionales `shadow_blur` (difumina la sombra sin difuminar el texto) y
  `rule` (una línea fina encima de cada línea) en el `render_style` de
  cualquier perfil. Un valor que no vale es un error CONFIG en español. Sin
  ellas, los subtítulos salen igual que antes. Ver
  [SUBTITLES.md §5](docs/SUBTITLES.md#5-render_style-cómo-se-ve).
- **Orden del menú de subtítulos en la configuración**: `menu_order` en el
  JSON de un perfil y en `<familia>/familia.json` para una familia. Sin él, el
  orden de siempre; un valor que no vale es un error CONFIG.

### Cambiado

- **Menú PROTAGONISTA**: «1. Escena según el guion» (antes «No»: cada escena
  dibuja lo que pida el guion), «2. Personaje aleatorio» (antes «Sí, nueva en
  cada vídeo»; funciona igual) y «3. Mis personajes», que abre la lista de las
  fichas guardadas (con «Volver»). La ficha de
  ejemplo «Mujer de unos 30 años» se quita: la lista queda vacía hasta que
  guardes alguna, y entonces «Mis personajes» dice «Aún no hay personajes
  guardados.» y vuelve a preguntar. El registro y el resumen dicen la opción
  elegida («Protagonista: Personaje aleatorio · Hombre de unos 40 años…»).
- **TRADUCTOR con Chatterbox, unas 5 veces más rápido en la voz.** Antes
  lanzaba un proceso por frase y en cada uno arrancaba Python, importaba torch
  y cargaba el modelo (unos 14 s de cada 18). Ahora lee todas las frases en un
  solo proceso, con una carga (`synthesize_many` del backend y
  `VoiceBuilder.build_many`). Vídeo JIM de 50 s, 9 frases: voz 3 min 56 s →
  47 s; total 6 min → 2 min 14 s. Salen los mismos archivos, con los mismos
  nombres, la misma frecuencia y las mismas pausas; cada frase se trocea,
  recorta y une igual que antes. Si Chatterbox se para, el error dice en qué
  frase; nunca cambia de voz. Piper y Kokoro siguen leyendo frase a frase.
  GUION, IMAGEN y VIDEO ya cargaban Chatterbox una vez por guion: no cambian.
- **«Modo Conciencia | Palabra única» vertical** sube 13 px (`margin_v`
  55 → 57) en GUION, IMAGEN, VIDEO y STUDIO: pisaba hasta 9 px la franja de
  abajo que tapan TikTok e Instagram.
- **La línea fina (`rule`) exige `margin_l` y `margin_r`** y se coloca entre
  ellos, como el texto: antes, sin márgenes en el perfil, usaba 20 px escritos
  en el código, y centrada no tenía en cuenta unos márgenes distintos. «Cine
  documental» no cambia.

### Corregido

- **Voz clonada: ya no se come palabras al principio y al final de cada
  trozo.** El recorte de bordes tiraba como si fueran golpes las sílabas
  sueltas del borde («nosotros», «porque»): 6 de 22 bordes perdían voz. Ahora
  deja 0,25 s de margen y respeta los sonidos cortos (`keep_seconds` y
  `min_sound_seconds` de `config/cloned_voices.json`): Whisper oye todas las
  palabras (0 diferencias en 396). Las voces de serie no cambian.
- **Voz clonada: sin gruñidos ni frases repetidas al final de los trozos.**
  Chatterbox, con una voz clonada, a veces no se callaba al terminar un trozo
  de texto: metía un sonido sin palabras (un gruñido o un murmullo de hasta
  −11 dB) o volvía a leer parte del texto, a veces con palabras inventadas, y
  el recorte de bordes no lo quitaba porque es fuerte. Ahora, después de leer
  la voz, el programa escucha cada trozo con Whisper: si suena algo sin
  palabras tras la última palabra del texto, lo corta y deja el margen de
  siempre (0,25 s); si hay palabras de más o el corte no sería seguro, vuelve
  a leer ese trozo con otra semilla (hasta 3 veces) y, si sigue mal, para con
  un error en español; nunca cambia de voz por su cuenta. Chatterbox y Whisper
  no están nunca a la vez en la GPU. Añade unos 14–27 s a una voz de 30 s y
  17–36 s a una de 60 s, más 50–90 s cada vez que hay que volver a leer un
  trozo (en el TRADUCTOR, todas las frases en un solo paso de Whisper). Solo
  la voz clonada; las voces de serie y STUDIO no cambian. Valores en `segment_check` de `config/cloned_voices.json`.
- **«ADVERTENCIA: No se pudo borrar de ComfyUI …»** cuando ComfyUI aún tenía
  abierta la imagen que el programa acababa de copiar. Ahora el borrado se
  reintenta unas veces con una espera (`retry_attempts` y
  `retry_wait_seconds` de `cleanup` en `config/comfyui.json`); si aun así no
  se puede, la carpeta se apunta (`pending_file`, en `logs/`) y se borra al
  empezar el siguiente vídeo o con «Eliminar output» de PROYECTO, sin aviso
  en pantalla. Solo si tampoco se puede entonces sale un aviso corto. Ollama y WAN siguen
  sin tiempo límite.
- **Una palabra de 0 s de Whisper devolvía su línea al reparto por letras.**
  Whisper escribe a veces una palabra que empieza y acaba en el mismo instante;
  en los perfiles que resaltan la palabra que suena, toda su línea se repartía
  por letras (hasta 0,2 s de desfase). Ahora esa palabra recibe el hueco hasta
  la siguiente, en todas las rutas (SOLO VIDEO, GUION, IMAGEN, VIDEO, SRT + VIDEO
  y VIDEO + AUDIO | SRT), y la línea usa los tiempos de Whisper.
- **Whisper guardaba sus modelos fuera del proyecto.** El programa no le decía
  dónde estaban, así que Whisper los leía y los descargaba en la carpeta de
  usuario (`~/.cache/whisper`). Ahora los busca en `models/whisper/weights/`
  (clave nueva y obligatoria `model_dir` de `config/whisper.json`, ignorada por
  Git; si falta o sale del proyecto, error CONFIG) y, si falta el modelo, lo
  descarga ahí. Vale para todos los sitios que usan Whisper: subtítulos de
  GUION, IMAGEN y VIDEO, STUDIO, EXPORTAR SRT → TRANSCRIBIR y el TRADUCTOR. El
  modelo (`medium`) y los subtítulos que salen no cambian. Ver
  [INSTALL.md §7](docs/INSTALL.md#7-openai-whisper).

---

## [3.0.1] - 2026-11-30

### Resumen

Versión de arreglos: el vídeo de la ruta de imágenes ya no sale cortado y
STUDIO ya no se para con vídeos cuyo sonido no dura lo mismo que la imagen.
Además, una calidad de imagen «Rápida» opcional, unas 2 veces más rápida.

### Añadido

- **CALIDAD DE IMAGEN**, pregunta nueva en toda ruta que genera imágenes con
  Flux (GUION, IMAGEN y VIDEO en «Proyecto completo», con o sin subtítulos, y
  DISEÑO): «1. Normal (mejor calidad)», Flux con 20 pasos, como hasta ahora, o
  «2. Rápida (unas 2 veces más rápida)», Flux con la LoRA FLUX.1-Turbo-Alpha y
  8 pasos (en un portátil de 8 GB, unos 41 s por imagen en vez de 93). La
  semilla es la misma en los dos modos, pero la imagen rápida no es la misma que
  la normal. El resumen dice el modo usado. Los modos están en `image_quality`
  de `config/comfyui.json` (error CONFIG si falta una clave o la LoRA); la LoRA
  va en `ComfyUI/ComfyUI/models/loras/` ([INSTALL.md](docs/INSTALL.md)). Los
  clips de Wan no cambian.

### Corregido

- **El vídeo de la ruta de imágenes se cortaba.** Con escenas de distinta
  duración (lo normal desde la 3.0.0), cada imagen entraba en FFmpeg con la
  duración media y la pista de vídeo se acababa en la primera escena larga: en
  un vídeo de 15,4 s, solo 5,6 s de imagen y el resto congelado o en negro.
  Ahora cada imagen dura lo que su escena. Afectaba al vídeo final de IMAGEN y
  de GUION → Imagen; no a los vídeos hechos con clips (VIDEO y GUION → Video).
- **La validación del vídeo final mira también sus pistas.** Antes solo miraba
  la duración del archivo, que es la del audio, y no vio el corte. Ahora la
  pista de vídeo y la de audio deben durar lo esperado, con la tolerancia
  `max_stream_duration_difference` de cada perfil (0,25 s); si no, error claro.
  Vale para el vídeo final de GUION, IMAGEN y VIDEO, para INTRO / OUTRO y para
  todo lo que publica STUDIO.
- **STUDIO ya no se para con un vídeo cuyo sonido dura más o menos que la
  imagen.** Con la validación de pistas, un vídeo descargado o de móvil con el
  sonido más de 0,25 s más largo o más corto que la imagen acababa en error.
  Ahora manda la imagen: si las pistas ya casi coinciden (dentro de
  `max_stream_duration_difference` del perfil), el vídeo sale como antes; si
  no, sale con la duración de la imagen, con silencio al final si falta sonido
  y con el sonido cortado si sobra. La imagen y los tiempos del SRT no cambian.
  Vale para SOLO VIDEO, SRT + VIDEO, INTRO / OUTRO (también para sus recursos),
  MONTAJE VÍDEOS, VIDEO + AUDIO | SRT y el TRADUCTOR. La copia sin volver a
  codificar solo se usa si las pistas ya coinciden.
- **MONTAJE VÍDEOS con un vídeo de móvil delante.** Muchos vídeos de móvil
  guardan el sonido antes que la imagen; si otro clip del montaje había que
  normalizarlo, la unión sin recodificar mezclaba las pistas y el montaje
  acababa en error. Ahora ese clip también se normaliza.

---

## [3.0.0] - 2026-11-29

### Resumen

Para quien llega de la 2.0: el menú principal pasa de tres componentes a cinco.
**STUDIO** termina material propio ya grabado y el **TRADUCTOR** dobla al
español, en el propio equipo, vídeos ajenos en inglés. La voz deja Edge TTS por
voces locales (Piper, y Chatterbox y Kokoro, más naturales). La generación con
IA es más fiable: guiones de la duración pedida, escenas que acaban al final de
una frase, clips de Wan más largos y todos los prompts en `prompts/`. La
terminal está en español, cada ejecución deja su `registro.txt` y las cachés y
los temporales se quedan dentro del proyecto. Licencia GPL-3.0 o posterior.

### Añadido

- **TRADUCTOR**, nuevo componente del menú principal («5. Traductor»): para
  entender y escuchar en español un vídeo ajeno que habla en inglés (solo
  inglés → español, todo en el equipo). Menús: PROYECTO → FORMATO
  («Vertical» o «Horizontal») → VIDEO (el `.mp4` de `input/traductor/`) →
  «¿Quieres subtítulos?» → VOZ (el mismo menú que en GUION). Si el vídeo no es
  del formato elegido (mirado con su giro) o no tiene audio, para con un aviso
  claro: el vídeo nunca se deforma. Ver
  [START.md §8](docs/START.md#8-traductor).
- TRADUCTOR, transcripción y traducción: Whisper transcribe en inglés
  (`source_language` de `config/translator.json`) y junta las palabras en
  frases (en `.` `?` `!` y en las pausas largas); una frase de más de 8 s se
  parte por la coma o la pausa más cercana a su mitad. Ollama (`qwen3:14b`, en
  local y sin tiempo límite) traduce frase a frase, con las de alrededor como
  contexto, respuesta JSON y temperatura 0,2; cada respuesta se comprueba (una
  sola frase y de un largo razonable) y, si no vale, se pide otra vez esa
  frase, hasta 3 intentos. Ajustes en `config/translator.json` y en la sección
  `translator` de `config/ai.json`. Ver
  [ARCHITECTURE.md §19](docs/ARCHITECTURE.md#19-traductor).
- TRADUCTOR, doblaje y vídeo final: la voz elegida lee cada frase donde
  empezaba en inglés; si no cabe en su hueco, se acelera sin cambiar el tono
  (hasta 1,25 veces) y, si aun así no cabe, retrasa las siguientes: nunca se
  pisan dos frases. El inglés queda de fondo, muy bajo (`background_volume`
  0,08; 0 lo quita). El vídeo final sale con el render de VIDEO + AUDIO | SRT
  de STUDIO (si la voz acaba después, el último fotograma se queda quieto) y,
  si se piden, con subtítulos en español de un perfil fijo por formato
  (vertical «Palabra única», horizontal «Línea única», familia estándar). En
  `output/<proyecto>/`: `<proyecto>_en.srt`, `<proyecto>_es.srt`,
  `<proyecto>_bilingue.txt`, `<proyecto>_voz_es.mp3`, `video/<proyecto>.mp4` y
  sus SRT en `subtitles/`. Con Chatterbox el doblaje es lento (carga el modelo
  en cada frase); Kokoro o Piper son mucho más rápidos.
- Registro de cada ejecución en `output/<proyecto>/registro.txt`: todo lo que
  sale en la terminal, con la hora, y las líneas técnicas que ya no salen en
  pantalla (cómo se monta el vídeo con FFmpeg, transiciones, overlays, de dónde
  salen los tiempos de los subtítulos y de las escenas, la salida de Whisper, la
  carga de la voz). Si no se puede crear, la terminal lo avisa y la ejecución
  sigue. Ver [START.md §9](docs/START.md#9-dónde-sale-el-resultado).
- El resumen de EXPORTAR SRT → TRANSCRIBIR avisa de que el SRT sale con las
  frases largas de Whisper y de que, para pintarlo, conviene pasarlo antes por
  CONVERTIR.
- Insignia con el estado de las pruebas automáticas.
- STUDIO como componente del producto, con sus modos actuales: SOLO VIDEO,
  SRT + VIDEO, INTRO / OUTRO, MONTAJE VÍDEOS, VIDEO + AUDIO | SRT y
  EXPORTAR SRT.
- Perfiles de subtítulos declarados por componente (GUION, IMAGEN, VIDEO,
  STUDIO) y formato, agrupados en 5 familias con 8 modos de presentación
  (cue). Detalle completo en [SUBTITLES.md](docs/SUBTITLES.md).
- Efectos por palabra en los subtítulos: Palabra en color, Palabra en
  recuadro, Palabra aumentada, Revelado progresivo, Máquina de escribir y
  Karaoke continuo. Ver [SUBTITLES.md](docs/SUBTITLES.md).
- Formatos declarados en `config/formats.json`: vertical (9:16) y horizontal
  (16:9), cada uno con sus propios perfiles. Ver
  [ARCHITECTURE.md §4](docs/ARCHITECTURE.md#4-formatos).
- Pausas configurables en la voz, tras cada frase y entre párrafos. Ver
  [VOICEOVER.md](docs/VOICEOVER.md).
- Registro del error interno en `logs/` cuando el programa falla de verdad:
  guarda la fecha, la operación, el tipo, el mensaje y el detalle técnico
  (traceback), y la terminal dice en qué archivo está.
- README en cada carpeta de entrada de STUDIO (`input/studio/*/`).
- Identidad visual propia: logo AIVC, icono, banner y paleta azul.
- Progreso de los clips de vídeo (Wan) en la terminal: «Clip 2/3 · 1 min 30 s»
  cada 30 s y «Clip 2/3 listo» al acabar cada uno.
- Ajustes de Ollama en `config/ai.json`: `keep_alive`, modelo y razonamiento
  (`think`) del guion y opciones del storyboard, como el contexto (`num_ctx`).
  Ver [ARCHITECTURE.md §17](docs/ARCHITECTURE.md#17-perfiles-y-configuración).
- Semilla opcional en cada voz (`seed` en `config/voice_configs/*.json`): con
  ella, Piper da el mismo audio byte a byte en cada ejecución, para rehacer un
  vídeo idéntico. Sin ella, todo sigue igual. Ver
  [VOICEOVER.md §6](docs/VOICEOVER.md#6-repetir-el-mismo-audio-semilla).
- Voz Chatterbox Multilingual (`config/voice_configs/chatterbox_multilingual.json`),
  más natural que Piper: se genera en la GPU con su propio entorno de Python,
  en un proceso aparte que termina al acabar y deja la GPU libre. Su entorno y
  sus pesos van en `models/tts/`, dentro del proyecto; rutas y ajustes en su
  documento de voz; admite la semilla (`seed`). Ver
  [VOICEOVER.md §7](docs/VOICEOVER.md#7-chatterbox-multilingual) e
  [INSTALL.md §6](docs/INSTALL.md#6-voz-piper-onnx-y-chatterbox).
- VIDEO + AUDIO | SRT: nueva opción «3. CORTAR EL VÍDEO DONDE ACABA EL AUDIO»
  en el menú AUDIO MÁS CORTO QUE EL VÍDEO, además de rellenar con silencio o
  con música: el vídeo dura lo que el audio. Ver
  [START.md, VIDEO + AUDIO | SRT](docs/START.md#75-video--audio--srt).
- Voces Kokoro Alex y Kokoro Dora (`config/voice_configs/kokoro_alex.json` y
  `kokoro_dora.json`; Kokoro 0.9.4, Apache-2.0): naturales y ligeras, en un
  proceso aparte como Chatterbox, con su entorno y sus pesos en `models/tts/`;
  rutas, idioma (`lang_code`), voz y velocidad (`speed`) en su documento de voz;
  admiten la semilla (`seed`). Ver
  [VOICEOVER.md §8](https://github.com/juangalisteo/ai-visual-composer/blob/v3.2.0/docs/VOICEOVER.md#8-kokoro).

### Cambiado

- La voz se genera con Piper (voces `piper_davefx` y `piper_carlfm`) en vez
  de Edge TTS.
- Las dos voces de Piper leen algo más despacio que la velocidad normal de su
  modelo. Ver [VOICEOVER.md](docs/VOICEOVER.md).
- Un valor no válido en el documento de una voz es un error de configuración
  que nombra ese documento (`config/voice_configs/…`), también al abrir el
  menú VOZ (antes, en el menú, era un error inesperado).
- Las voces que van en su propio proceso (Chatterbox y Kokoro) guardan la
  caché de CUDA y sus archivos temporales (los de torch también) en carpetas
  del proyecto declaradas en su documento (`backend_options.runtime`:
  `cuda_cache_dir`, `models/tts/_cache/cuda`, y `temp_dir`, `tmp/tts`), y no
  en `%APPDATA%\NVIDIA\ComputeCache` ni en el `%TEMP%` del sistema. Si falta una
  de las dos claves, la voz no se genera y el error CONFIG dice cuál. Ver
  [VOICEOVER.md §7](docs/VOICEOVER.md#7-chatterbox-multilingual).
- La carpeta de trabajo de cada síntesis de voz (todas las voces, Piper
  incluido) se crea dentro del proyecto, en `workspace_dir` de
  `config/voice.json` (`tmp/voice`), y no en el `%TEMP%` del sistema. Sin el
  archivo o la clave, error CONFIG. Ver
  [VOICEOVER.md §2](docs/VOICEOVER.md#2-documento-de-voz).
- Menú VOZ en este orden: «Chatterbox (natural, GPU)», «Piper Carlfm (rápida,
  CPU)», «Piper Davefx (rápida, CPU)», «Kokoro Alex (rápida, GPU)» y «Kokoro
  Dora (rápida, GPU)». El orden lo declara cada documento de voz
  (`menu_order`), no el nombre del archivo.
- Si la voz elegida falla, el error dice qué voz falló, qué pasó y que se puede
  elegir otra en el menú VOZ (antes: «No se pudo generar la voz.»). El
  programa sigue sin cambiar de voz por su cuenta.
- Los subtítulos usan siempre el texto del guion —también en los efectos por
  palabra— y no muestran texto en las pausas de la voz.
- Los MP3 de la voz y de la mezcla final se exportan a 44 100 Hz, para que
  editores como Sony Vegas lean bien su duración.
- La ejecución construye una única petición tipada que resuelven los
  coordinadores (estándar, STUDIO y DISEÑO), en vez de pasar opciones
  sueltas. Ver [ARCHITECTURE.md](docs/ARCHITECTURE.md).
- La terminal y la documentación están en español; el código se mantiene en
  inglés.
- La documentación de referencia, antes en la raíz, vive ahora en `docs/`.
- Licencia cambiada de MIT a GPL-3.0 o posterior; las versiones anteriores siguen con MIT.
- Ollama descarga el modelo de la GPU en cuanto responde (`keep_alive: 0`):
  Whisper y ComfyUI ya no comparten la tarjeta con él.
- El storyboard pide a Ollama un contexto de 8192 tokens, suficiente para unas
  25 escenas (antes, 4096: al límite con 3).
- El guion por tema se pide a Ollama sin razonamiento previo (`think: false`
  en `config/ai.json`): sale unas 4 veces más rápido y más cerca de la
  duración pedida.
- Guion por tema: solo se ajusta si queda corto. El margen está en
  `config/ai.json` (`script.duration_margin`: `below` 0.10, hasta un 10 % menos
  de lo pedido, y `above` null, sin tope por arriba); antes era un ±10 % fijo en
  el código. Se pide a Ollama una sola corrección de extensión (antes de la voz
  o, si no hizo falta, tras medirla); si sigue corto, se queda el mejor de los
  dos guiones y la terminal lo avisa en una línea, sin parar. Sin la clave, error
  CONFIG. Ver [ARCHITECTURE.md §12](docs/ARCHITECTURE.md#12-guion).
- Las escenas del storyboard terminan siempre al final de una frase, con los
  tiempos de la voz (Whisper), y duran lo que digan sus frases dentro de los
  límites `scene_seconds` de cada formato en `config/formats.json`; el vídeo
  final da a cada imagen la duración de su escena. Sustituye a
  `seconds_per_image` de los perfiles (una imagen cada 20 o 30 s, que cambiaba
  a mitad de frase). Ver [ARCHITECTURE.md §15](docs/ARCHITECTURE.md#15-storyboard).
- Escenas de unos 6 s: `scene_seconds` pasa de 4 · 6–8 · 10 a `min` 4,
  `target_min` 5, `target_max` 7 y `max` 8 en los dos formatos; se sigue
  cortando al final de frase.
- Los perfiles de IMAGEN y VIDEO piden 50 s de guion por tema (`duration`;
  antes 10, que eran de prueba).
- El primer prompt del guion por tema pide «unas N palabras; mejor algo más que
  menos» en vez de «N palabras como máximo; es un límite estricto», que llevaba
  a guiones cortos ahora que el margen no tiene tope por arriba. Cambia el texto
  que llega a Ollama (marcador `{palabras}` en `prompts/templates/script.txt`).
- Todos los textos que se envían a Ollama, Flux y Wan están en `prompts/`:
  las plantillas de cada petición (`templates/`, con `{marcadores}` para los
  datos), los criterios del storyboard (`criteria/`), la identidad visual y
  las reglas de la imagen (`image/`) y el prompt y negativo de Wan (`video/`).
  Los que dependen del tono tienen un archivo por tono y uno común. Si falta
  un archivo o un marcador, error de configuración con la ruta. Lo que llega a
  cada modelo no cambia. Ver
  [ARCHITECTURE.md §17](docs/ARCHITECTURE.md#17-perfiles-y-configuración).
- El prompt de cada imagen va en inglés y sin repeticiones: el storyboard
  escribe sus campos en inglés y la escena entra entera, desde la plantilla
  `prompts/image/scene.txt`, en vez de trozos de todos los campos partidos
  por las comas y recortados. La identidad visual no repite lo que ya dice la
  escena. Ver [ARCHITECTURE.md §16](https://github.com/juangalisteo/ai-visual-composer/blob/v3.2.0/docs/ARCHITECTURE.md#16-imágenes).
- El storyboard ya no propone objetos con letras (libros abiertos, periódicos,
  carteles, pantallas…); si alguno llega al prompt de la imagen, se cambia por
  su sustituto de `prompts/image/text_free_objects.json`.
- Cada escena tiene su propia semilla en la imagen (`images.seed` del perfil
  + número de escena) y se puede repetir; antes todas usaban la del workflow.
- Los clips de vídeo (Wan) duran 81 fotogramas a 12 fps (6,75 s) en vez de 49
  (4,08 s), en `frames` de `wan_i2v_<formato>.json`: casi no se repiten en las
  escenas de 6–8 s, a cambio de ~45 s más por clip.
- El movimiento de los clips de Wan (texto de cada nivel, palabras clave que
  lo eligen y restricciones de conservar y evitar) pasa de
  `motion_intent_builder.py` a `prompts/video/motion.json` y
  `motion_storyboard_field.txt`; lo que llega a Wan no cambia. Si falta un
  archivo, un texto o un marcador, error de configuración con la ruta. Ver
  [ARCHITECTURE.md §17](https://github.com/juangalisteo/ai-visual-composer/blob/v3.2.0/docs/ARCHITECTURE.md).
- Las restricciones de estabilidad de la imagen de origen de cada clip de Wan
  (conservar composición, geometría e identidad) pasan de
  `source_image_analysis.py` a `prompts/video/motion.json`
  (`source_stability_constraints`); lo que llega a Wan no cambia.
- El modelo, el dispositivo y el idioma de Whisper (`medium`, `cuda` y
  `Spanish`) se declaran en `config/whisper.json` en vez de estar en el
  código; la transcripción no cambia. Si falta una clave, error de
  configuración con la ruta. Ver
  [ARCHITECTURE.md §17](docs/ARCHITECTURE.md#17-perfiles-y-configuración).

- El programa borra de ComfyUI lo que deja en él (cada imagen de Flux, la
  copia de la imagen de cada clip y sus fotogramas) en cuanto lo ha copiado al
  proyecto, y nada más: cada trabajo usa su propia carpeta. Se desactiva con
  `cleanup_after_copy` en `config/comfyui.json`, que declara también las
  carpetas `input/` y `output/` de ComfyUI. Si un borrado falla, la terminal lo
  avisa y la ejecución sigue (antes, un fallo al limpiar la copia de la imagen
  paraba el clip). Ver [ARCHITECTURE.md §17](docs/ARCHITECTURE.md#17-perfiles-y-configuración).
- La corrección de extensión del guion por tema dice «Esa extensión es el
  presupuesto temporal…» en vez de hablar de un límite (cambia el texto que
  llega a Ollama, en `prompts/templates/script.txt`).
- Los resúmenes de STUDIO tienen el mismo bloque y orden en los seis modos: el
  formato y el perfil de subtítulos por su nombre, las entradas, las
  duraciones, los archivos, «Estado final: <modo> COMPLETADO» y siempre los
  tiempos (antes, SRT + VIDEO decía «Estilo de subtítulos: ORIGINAL»).
- El resumen de GUION sigue el orden real de las etapas y las nombra en español
  (Guion, Voz, Audio, Subtítulos, Storyboard, Imágenes, Clips de vídeo, Vídeo
  final); con clips de vídeo habla de escenas y de la duración de cada una.
- La terminal muestra los pasos, el progreso, los avisos, los errores y el
  resumen; las líneas técnicas van solo a `registro.txt`.
- Los decimales que ve el usuario (terminal, resúmenes, avisos y errores)
  llevan coma: «5,50 s». Los archivos (JSON, SRT, ASS, manifiestos), las líneas
  técnicas del registro y los comandos de FFmpeg siguen con punto.
- SRT + VIDEO y VIDEO + AUDIO | SRT guardan siempre
  `subtitles/<proyecto>_pintado.srt`, el SRT que se pinta: tal cual, con las
  mayúsculas del perfil si las pide (si el perfil no cambia el texto, es una
  copia byte a byte). Sustituye al `<proyecto>_original.srt` de antes, que
  solo salía con mayúsculas y era la copia en mayúsculas, no el original. Ver
  [ARCHITECTURE.md §8](docs/ARCHITECTURE.md#cómo-se-tratan-los-subtítulos-en-studio).
- VIDEO + AUDIO | SRT dice «RENDERIZANDO STUDIO...» mientras trabaja, como los
  demás modos de STUDIO.
- El modo de STUDIO que solo saca un SRT se llama «EXPORTAR SRT» en el menú y
  en el resumen (antes llevaba «➜ VIDEO», aunque no hace ningún vídeo).
- Whisper guarda las cachés de Triton y de CUDA dentro del proyecto
  (`triton_cache_dir` y `cuda_cache_dir` de `config/whisper.json`:
  `models/whisper/_cache/triton` y `models/whisper/_cache/cuda`), y no en
  `~/.triton/cache` ni en `%APPDATA%\NVIDIA\ComputeCache`. Si falta una de las
  dos claves, error CONFIG. Ver
  [INSTALL.md §8](docs/INSTALL.md#8-entorno-de-referencia-validado-en-windows-triton).

### Corregido

- Los mensajes de error de entrada dicen qué falta y qué hacer, en vez de
  mostrarse como un fallo interno.
- El orden de montaje de MONTAJE VÍDEOS acepta `0` para cancelar, como el
  resto de entradas.
- Cada reintento de generación de imagen usa una semilla distinta, en vez de
  repetir siempre la misma imagen.
- Los nombres de los modos de STUDIO son los mismos en el menú, los
  resúmenes y los mensajes de error.
- Whisper ya no añade al SRT frases que no se dijeron en voz (repeticiones
  al final del audio o sobre la música).
- Un error de redondeo en los tiempos de Whisper (una palabra que acaba en
  27,720000000000002 s y la siguiente que empieza en 27,72 s) ya no descarta
  toda la transcripción: un solape de hasta 1 ms
  (`word_overlap_tolerance_seconds` en `config/whisper.json`) se toma como
  redondeo. Antes, los subtítulos de ese vídeo salían sin tiempos por palabra,
  el storyboard estimaba los cortes y SOLO VIDEO de STUDIO se paraba. Ver
  [ARCHITECTURE.md §14](docs/ARCHITECTURE.md#14-subtítulos).
- Los overlays y los efectos visuales ya no tiñen de morado el vídeo: los modos
  de mezcla `screen`, `add`, `lighten` y `overlay` se aplican en RGB y no sobre
  los planos YUV (que también mezclaban el color). El formato de la mezcla y
  las opciones de la conversión están en `config/video.json` (`layer_blend`);
  sin el archivo o una clave, error CONFIG con la ruta. Ver
  [ARCHITECTURE.md §16](docs/ARCHITECTURE.md#16-composición-del-vídeo-final).
- Un proyecto que ya existe no se sobrescribe sin avisar: si
  `output/<proyecto>/` ya existe, el menú PROYECTO pregunta «1. Sobrescribir»
  (se borra solo esa carpeta) o «2. Poner otro nombre»; si el nombre es nuevo,
  no pregunta nada. En todas las rutas (GUION, IMAGEN, VIDEO, DISEÑO y STUDIO).
- Sin pausas largas entre los trozos de Chatterbox (1–2,5 s, con ruido de
  fondo): antes de unirlos se recorta el silencio, el ruido bajo y los golpes
  cortos del principio y del final de cada trozo, según `segment_trim` de su
  documento de voz (−40 dB, obligatorio en Chatterbox). Con el guion de
  prueba, los huecos pasan a 0,3–0,4 s. Piper y Kokoro no cambian. Ver
  [VOICEOVER.md §7](docs/VOICEOVER.md#7-chatterbox-multilingual).
- VIDEO + AUDIO | SRT ya no pregunta «AUDIO MÁS CORTO QUE EL VÍDEO» ni rellena
  el final por unos milisegundos: si el audio es más corto por menos de
  `video_audio_srt.audio_tail_margin_seconds` de `config/studio.json` (0,1 s),
  cuenta como igual. Sin el archivo o la clave, error CONFIG con la ruta.
- CONVERTIR (y cualquier SRT sin tiempos por palabra) reparte el tiempo de cada
  bloque entre sus palabras por letras, no a partes iguales, en «Palabra única»
  y en la ventana deslizante; el resumen de CONVERTIR dice que los tiempos son
  estimados. Ver [SUBTITLES.md §4](docs/SUBTITLES.md).
- MONTAJE VÍDEOS e INTRO / OUTRO ya no codifican dos veces: si no hay
  subtítulos ni música y el vídeo ya tiene el formato de salida del perfil, se
  copia sin volver a codificarlo (más rápido y sin otra pérdida de calidad). Ver
  [ARCHITECTURE.md §8](docs/ARCHITECTURE.md#8-studio).
- El manifiesto de clips (`video_clips_manifest.json`) ya no apunta como si
  existieran a los `.mkv` que se borran tras el vídeo final: cada clip lleva
  `"kept": true` y, al borrarlo, pasa a `"kept": false`.

### Retirado

- El menú ELIMINAR OUTPUT, que con «1» borraba **toda** la carpeta `output/`
  (todos los proyectos) sin pedir confirmación. Los proyectos viejos se borran
  a mano.
- Las variables de entorno `MC_*` (identidad operacional, configuración de
  voz y overlays) y el modo «Solo guion».
- `validation/` y `AGENT_AI/` dejan de versionarse en Git (la evidencia de
  validación y la información privada de los asistentes siguen en el disco).
- El traductor antiguo, que el README anunciaba como componente del producto
  y cuyos archivos nunca llegaron a versionarse. El TRADUCTOR de esta versión
  es nuevo (ver «Añadido»).
- La clave `provider` de `config/ai.json`: nadie la leía (el único proveedor es
  Ollama).
- El zoom y el paneo (`video_style.motion`) de los perfiles de vídeo
  (`perfil_video_<formato>.json`): ese perfil solo monta clips de Wan, que no
  llevan movimiento añadido. `video_style.motion` solo se lee cuando el montaje
  lleva imágenes fijas (perfiles de guion e imagen, que lo conservan).
- El modo «smart» de los overlays, en el que la IA elegía las carpetas y una
  regla por escena usaba dos nombres de carpeta escritos en el código: no se
  podía elegir desde el menú. Los overlays siguen con «Sí» / «No» y eligen
  igual que antes.
- Código y datos que ninguna ruta cargaba: las biblias visuales
  (`config/visual_bibles/`, `app/visual_bibles/`), las intenciones y lecturas
  narrativas (`app/intentions/`, `app/narrative_readings/`, `data/`), el lector
  `app/shared/simple_yaml.py` y el banco de pruebas OVB-001 (`app/benchmarks/`),
  con sus tests, y después sus modelos de dominio (`app/domain/visual_bible.py`,
  `intention.py` y `narrative_reading.py`), que solo usaban esos módulos.
- Dos datos que el montaje del vídeo recibía y ya nadie leía tras quitar el modo
  «smart»: el texto de cada escena que llegaba a los overlays y el registro de
  avisos que se pasaba a `VideoBuilder`. Los avisos del resumen siguen igual.

---

## [V2.0] - 2026-08

### Summary

AI Visual Composer V2.0 establishes the current stable architecture of the platform around three main product components:

```text
AI VISUAL COMPOSER

1. Guion
2. Imagen
3. Video
```

Diseño is maintained as an integrated capability and scalability path rather than a fourth main product component.

V2.0 consolidates the validated audiovisual generation architecture, permanent real-execution baselines, I2V video generation, Motion over generated clips, improved subtitle timing, and the current modular generation workflow.

### Added

- Added permanent V2.0 validation baselines for Guion, Imagen, and Video under `validation/01_VALIDACION_2026-08-24/`.
- Added complete baseline evidence including reports, JSON metrics, CSV metrics, inventories, sample manifests, representative samples, and charts.
- Added validated Video product routing with complete and partial execution modes.
- Added validated I2V clip generation and `video_clips_manifest.json`.
- Added validated Diseño -> Imagen and Diseño -> Video routes through dedicated manual visual inputs.
- Added ping-pong forward/reverse I2V temporal preparation using existing generated clips without regenerating Wan output.
- Added Motion support over generated I2V clips during FFmpeg composition.
- Added provider-neutral real subtitle timing support.
- Added Edge TTS `WordBoundary` metadata capture during voice generation.
- Added Whisper JSON word timestamp preservation during subtitle transcription.
- Added deterministic subtitle timing resolution using:

```text
Edge TTS WordBoundary
        ↓
Whisper Word Timestamps
        ↓
Whisper SRT Timing
```

- Added word-by-word subtitle micro-cue presentation handling for extremely short visual cues.
- Added focused automated tests for real subtitle timing, fallback behavior, word-by-word timing, and micro-cue presentation.

### Changed

- Consolidated the product architecture around Guion, Imagen, and Video.
- Defined Diseño as an integrated visual generation capability instead of an independent main product component.
- Updated the documented console structure to:

```text
AI VISUAL COMPOSER

1. Guion
2. Imagen
3. Video
```

- Updated baseline metadata so each main component has its own permanent validation evidence.
- Homogenized Video baseline metrics with Guion and Imagen for direct comparison.
- Integrated ping-pong/reverse I2V preparation into the validated Video architecture.
- Integrated Motion over generated I2V clips into the FFmpeg composition pipeline.
- Updated word-by-word subtitle rendering to use real word timing when available instead of relying exclusively on mathematical distribution inside Whisper segments.
- Preserved single-line subtitle behavior while allowing richer timing information to participate in subtitle optimization.
- Preserved fallback compatibility when real word timing metadata is unavailable.
- Separated permanent validation evidence from temporary runtime output.
- Reorganized official documentation by responsibility:

```text
README.md       -> Product overview
ARCHITECTURE.md -> Internal architecture
INSTALL.md      -> Initial installation
START.md        -> Daily startup and shutdown
ROADMAP.md      -> Development direction
CHANGELOG.md    -> Version history
validation/     -> Permanent validation evidence
```

### Subtitle Timing

The V2.0 subtitle architecture supports three timing levels:

```text
1. Edge TTS WordBoundary metadata
2. Whisper word timestamps
3. Whisper SRT segment timing
```

Real timing is used when available.

Legacy timing remains available as fallback.

The word-by-word presentation layer also includes micro-cue handling for extremely short subtitle events.

Micro-cue processing operates exclusively on subtitle presentation.

It does not modify:

- spoken words;
- source audio;
- script content;
- image generation;
- I2V generation;
- video generation logic.

### Video

V2.0 includes:

- image generation as source material for Video;
- ComfyUI I2V generation;
- Wan I2V support;
- generated video clip manifests;
- forward/reverse ping-pong temporal preparation;
- Motion over generated I2V clips;
- profile-driven FFmpeg composition;
- transitions;
- overlays;
- visual effects;
- fade;
- subtitles;
- final audiovisual composition.

The validated FFmpeg stage order remains:

```text
Motion
   ↓
Transitions
   ↓
Overlays
   ↓
Visual Effects
   ↓
Fade
   ↓
Subtitles
```

### Diseño

V2.0 preserves Diseño as an integrated capability.

Supported direct visual routes:

```text
Diseño -> Imagen
Diseño -> Video
```

Dedicated inputs:

```text
input/guion_imagen.txt
input/guion_video.txt
```

Diseño -> Imagen produces standalone images.

Diseño -> Video produces standalone generated video clips.

These routes reuse the existing visual generation architecture and do not constitute a fourth main product component.

### Validation

Permanent V2.0 validation evidence contains:

```text
Guion    20 real executions
Imagen    8 real executions
Video     8 real executions
─────────────────────────
Total    36 real executions
```

Stored under:

```text
validation/01_VALIDACION_2026-08-24/guion/
validation/01_VALIDACION_2026-08-24/imagen/
validation/01_VALIDACION_2026-08-24/video/
```

The validation baselines preserve representative evidence from real system executions for future regression analysis and behavioral comparison.

### Automated Verification

Current recovered V2.0 state:

```text
864 automated tests passing
```

Additional verification:

- Python compilation over `app`, `tests`, and `certification`.
- `git diff --check`.
- Dedicated subtitle timing and micro-cue tests passing.

The historical V2.0 baseline was originally closed with:

```text
837 automated tests passing
```

The difference corresponds to the additional subtitle timing and presentation test coverage subsequently integrated into the current V2.0 state.

### Current Status

V2.0 is the current stable version and the reference state of AI Visual Composer.

The V2.0 Git checkpoint and full physical backup preserve this state before the next deep general validation. That later validation will determine real runtime behavior, not whether V2.0 should be preserved.

---

## [V.1] - 2026-08-13

### Summary

V.1 established the first stable general system version before the V2.0 product architecture and validation baseline.

### Changed

- Established AI Visual Composer `V.1` as the official stable general system version.
- Established `PR1` as the first official stable Git reference inside V.1.
- Normalized the public version-reference structure.
- Updated public documentation for the stable system.
- Documented the configured local Ollama model.
- Documented console modes, music selection, smart overlays, neutral overlay fallback, weighted overlay distribution, and category cooldown.
- Integrated Prompt Translator observability and evidence persistence.
- Integrated Visual Quality validation infrastructure.
- Reorganized technical reports and public documentation.
- Added required Edge TTS runtime dependency declaration.
- Updated public project-tree generation.
- Added structured Script Generation output validation.
- Corrected Prompt Translation with deterministic backend/model budget policy.
- Published Visual Intelligence Architecture v1.0.
- Retired transitional Visual Direction runtime components.
- Certified Visual Intelligence performance and runtime behavior.
- Integrated Visual Intelligence into the Image Runtime.
- Consolidated `EffectiveVisualBrief` as the canonical Visual Intelligence contract.
- Implemented Visual Analysis.
- Implemented Visual Reasoning.
- Implemented Visual Synthesis.
- Migrated storyboard generation toward Visual Truth 2.0.
- Migrated runtime narrative interpretation toward Visual Truth 2.0.
- Isolated legacy storyboard compatibility fields.
- Updated repository governance and private development boundaries.

### Visual Intelligence

V.1 established the architecture:

```text
Visual Truth
   ↓
Visual Analysis
   ↓
Visual Reasoning
   ↓
Visual Synthesis
   ↓
EffectiveVisualBrief
   ↓
Cinematic Direction
   ↓
Prompt Translation
```

This architecture became the foundation of the later V2.0 visual generation system.

### Stable Git Reference

`PR1` was established as the first official stable Git reference of the V.1 system.

It served as a stable reference for:

- Git comparison;
- audits;
- optimizations;
- refactors;
- backend experiments;
- architectural evolution.

---

## [1.0.0] - Historical Planning Reference

### Summary

Historical planning reference for the first official AI Visual Composer baseline before adoption of the V.1 stable-version structure.

### Added

- Single cinematic Image Component runtime.
- Runtime adapters for storyboard scenes and generation results.
- Cinematic Direction orchestration.
- Prompt Translator.
- `BackendPrompt`.
- ComfyUI backend integration.
- Visual Quality contracts.
- Visual Quality gate.
- Image validation.
- Retry policy.
- Image Component certification infrastructure.
- Real certification campaign infrastructure.
- AI Visual Composer pipeline selector.

### Changed

- Project identity standardized as AI Visual Composer.
- Repository target standardized as `ai-visual-composer`.
- `ImageBuilder` became the coordinator of the certified Image Component runtime.
- Prompt construction moved toward backend-neutral contracts.
- Documentation was reorganized around official product documentation.
- Repository boundaries were strengthened for local AI models, generated output, logs, secrets, and external runtimes.

### Removed

- Legacy image runtime path.
- Legacy domain adapters.
- Legacy Visual Director runtime.
- Obsolete Visual Director tests.
- Obsolete legacy adapter tests.
- Duplicated temporary documentation.
- Temporary project structure documentation.
- Redundant frozen requirements.
- Generated output and debug logs from the working tree.

### Preserved

- Public video render facade.
- Profile-driven video configuration.
- FFmpeg video composition core.
- Motion.
- Transitions.
- Overlays.
- Visual Effects.
- Fade.
- Subtitles.
- Image manifest compatibility.
- Existing profile system.
- Existing ComfyUI workflow configuration.

### Validated

- Unit test suite.
- Python compilation.
- `git diff --check`.
- Image Component RC0 real smoke campaign.
- Product entry flow through the Image Pipeline.

---

## [0.1.0] - Motor Core Completed

### Summary

Initial stabilization of the modular FFmpeg video composition engine.

### Added

- Profile-driven video configuration.
- Modular video composition pipeline.
- Motion stage.
- Transition stage using FFmpeg `xfade`.
- Overlay stage.
- Visual Effects stage.
- Fade stage.
- Subtitle stage.
- FilterPipeline execution layer.
- CommandPlanBuilder.
- CommandBuilder.
- VideoBuilder public facade.
- Runner execution layer.
- VideoValidator output validation.
- Initial professional project documentation.

### Stabilized

- Visual Effects.
- Overlays.
- Motion.
- Transitions.
- CommandBuilder.
- VideoBuilder.
- FFmpeg input handling.
- `filter_complex` generation.
- Auxiliary input indexing.
- Horizontal rendering.
- Vertical rendering.
- Combined-layer rendering.

---

## Version History

```text
0.1.0
   ↓
1.0.0
   ↓
V.1
   ↓
V2.0
   ↓
3.0.0
   ↓
3.0.1
```

`3.0.1` es la versión estable actual de AI Visual Composer.

---

Copyright © 2026 Juan Bautista Galisteo Marqués.

AI Visual Composer was created and is maintained by Juan Bautista Galisteo Marqués.
