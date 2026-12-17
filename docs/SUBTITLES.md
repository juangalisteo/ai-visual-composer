# Subtítulos de AI Visual Composer

Este documento es la referencia de los perfiles de subtítulos: qué familias y
perfiles hay, cómo corta cada uno el texto en líneas (`cue_policy`), cómo se ve
(`render_style`) y qué efectos puede llevar.

Otros documentos:

| Para saber… | Documento |
|---|---|
| Qué modos piden subtítulos y cómo viaja una ejecución | [ARCHITECTURE.md](ARCHITECTURE.md), apartados [6](ARCHITECTURE.md#6-modos-de-ejecución) y [8](ARCHITECTURE.md#8-studio) |
| Cómo se transcribe con Whisper y qué frases inventadas se quitan | [ARCHITECTURE.md, apartado 14](ARCHITECTURE.md#14-subtítulos) |
| Cómo se usa el programa | [START.md](START.md) |
| Cómo se genera la voz | [VOICEOVER.md](VOICEOVER.md) |

---

## 1. Perfil de subtítulos

Un perfil de subtítulos es un JSON con su identidad, un bloque `cue_policy`
(cómo se corta el texto en líneas) y un bloque `render_style` (cómo se ve):

```text
config/profiles/<componente>/<formato>/<familia>/subtitulos/<archivo>.json
```

| Clave | Para qué sirve |
|---|---|
| `component`, `format`, `family`, `profile_id` | Identidad (`SubtitleProfileKey`): tienen que coincidir con la carpeta |
| `display_name` | Nombre del perfil en el menú PERFIL; es solo presentación |
| `menu_order` (opcional) | Posición del perfil en el menú PERFIL (entero desde 1); es solo presentación |
| `cue_policy` | Corte del texto en líneas ([apartado 4](#4-cue_policy-cómo-se-corta-el-texto)) |
| `render_style` | Aspecto y efectos ([apartados 5 a 7](#5-render_style-cómo-se-ve)) |

- **Descubrimiento.** `SubtitleProfileResolver`
  (`app/shared/subtitle_profile_resolver.py`) lee las carpetas: cada subcarpeta
  del formato con al menos un perfil es una familia, y cada JSON de su carpeta
  `subtitulos/` es un perfil. Valida cada perfil al descubrirlo (identidad,
  `display_name`, un modo de cue conocido, `text_case` y `render_style`); si uno
  no cumple, o si dos repiten `profile_id`, la ejecución se para con un error.
- **Menú.** Los modos que llevan subtítulos piden:

  ```text
  SUBTÍTULOS

  FAMILIA

  1. MODO CONCIENCIA
  2. ESTILO ESTÁNDAR
  …

  PERFIL

  1. …
  ```

  Las familias salen en este orden: MODO CONCIENCIA, ESTILO ESTÁNDAR, MODO
  MINIMALISTA, ESTILO KARAOKE y PRIMADO NEGATIVO (`app/controllers/interaction/labels.py`);
  una familia nueva sale después, con el nombre de su carpeta en mayúsculas.
  Los perfiles salen por orden alfabético de `display_name`.
- **Un solo estilo, sin menú.** Si el formato tiene un solo estilo (hoy, el
  horizontal), no se preguntan FAMILIA ni PERFIL: se usa ese y sale una línea,
  «Subtítulos: AIVC | Modo Estándar» (texto: `single_subtitle_style` de
  `config/menu_navigation.json`, con `{style}` donde va el nombre). En cuanto
  hay dos o más, vuelven los menús. Vale para todos los componentes, todos los
  modos de STUDIO que pintan o convierten subtítulos y el TRADUCTOR.
- **Orden del menú (`menu_order`).** Una familia puede declarar su posición en
  `<familia>/familia.json` (`{"menu_order": 6}`, junto a la carpeta
  `subtitulos/`; no admite otras claves) y un perfil, en su propio JSON
  (`"menu_order": 1`). Es solo presentación: no cambia la identidad ni qué se
  carga. Lo que no lo declara se queda en la posición de hoy (1, 2, 3…, con el
  orden de arriba); lo que lo declara pasa a esa posición y, si coincide con
  otro, va delante. Un valor que no sea un entero desde 1, o una clave de más en
  `familia.json`, es un error CONFIG con el archivo. Así, PREMIUM sale la última
  y «Negrita con contorno» antes que «Cine documental». En VIDEO + AUDIO |
  SRT, el menú SUBTÍTULOS pregunta antes «1. Sí / 2. No». El TRADUCTOR, tras
  «¿Quieres subtítulos? Sí», ofrece esos mismos menús FAMILIA y PERFIL de
  STUDIO para su formato, con su estilo por defecto el primero
  ([ARCHITECTURE.md, apartado 21](ARCHITECTURE.md#21-traductor)). Qué modos piden
  subtítulos: [ARCHITECTURE.md](ARCHITECTURE.md#6-modos-de-ejecución) (ruta
  estándar) y [ARCHITECTURE.md](ARCHITECTURE.md#8-studio) (STUDIO).
- **Añadir un perfil o una familia** es añadir archivos con modos y efectos que
  ya existen: aparecen en el menú sin tocar Python. Un modo de cue o un efecto
  nuevos son una capacidad nueva
  ([ARCHITECTURE.md, apartado 14](ARCHITECTURE.md#14-subtítulos)).

---

## 2. Familias

| Familia (carpeta) | En el menú | Formatos |
|---|---|---|
| `aivc` | AIVC | horizontal |
| `design` | MODO CONCIENCIA | vertical |
| `estandar` | ESTILO ESTÁNDAR | vertical |
| `minimalista` | MODO MINIMALISTA | vertical |
| `karaoke` | ESTILO KARAOKE | vertical |
| `primado_negativo` | PRIMADO NEGATIVO | vertical, solo STUDIO |
| `premium` | PREMIUM | vertical (la última del menú, `familia.json`) |

La familia `design` (MODO CONCIENCIA) es solo una familia de subtítulos: no
tiene nada que ver con DISEÑO
([ARCHITECTURE.md, apartado 2](ARCHITECTURE.md#2-componentes-y-rutas)).

---

## 3. Perfiles por componente y formato

Cada componente tiene sus propios perfiles. Un perfil con el mismo nombre en
dos componentes tiene el mismo modo de cue y el mismo efecto (salvo «Línea
única» de STUDIO vertical), pero puede tener otros valores (tamaño de letra,
letras por línea…): manda el JSON de cada uno.

**vertical**

| Familia | Perfil | Modo de cue | Efecto | Pintado | Componentes |
|---|---|---|---|---|---|
| MODO CONCIENCIA | Modo Conciencia \| Palabra única | `word_by_word` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| MODO CONCIENCIA | Modo Conciencia \| Podcast | `three_two_words` | — | estático | STUDIO |
| ESTILO ESTÁNDAR | Doble línea | `two_lines` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| ESTILO ESTÁNDAR | Dos palabras | `three_two_words` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| ESTILO ESTÁNDAR | Línea única | `single_line` | — | estático | GUION, IMAGEN, VIDEO |
| ESTILO ESTÁNDAR | Línea única | `three_two_words` | — | estático | STUDIO |
| ESTILO ESTÁNDAR | Palabra única | `word_by_word` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| ESTILO ESTÁNDAR | Tres palabras | `three_two_words` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Caída de palabras | `word_by_word` | `gravity_drop` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Máquina de escribir | `single_line` | `typewriter` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Palabra aumentada | `single_line` | `pop_in_sentence` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Palabra en color | `single_line` | `highlight_in_sentence` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Palabra en recuadro | `single_line` | `active_pill` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Palabra por palabra | `cumulative_line` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Respiración Chunking | `acoustic_burst` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| MODO MINIMALISTA | Revelado progresivo | `single_line` | `alpha_fade` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| ESTILO KARAOKE | Desplazamiento vertical | `roll_up` | — | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| ESTILO KARAOKE | Karaoke continuo | `single_line` | `continuous_karaoke` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| ESTILO KARAOKE | Ventana deslizante | `rolling_window` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |
| PRIMADO NEGATIVO | Primado Negativo \| Con interfaz | `three_two_words` | — | dinámico | STUDIO |
| PRIMADO NEGATIVO | Primado Negativo \| Sin interfaz | `three_two_words` | — | dinámico | STUDIO |
| PREMIUM | Cine documental | `two_lines` | — | dinámico | GUION, IMAGEN, VIDEO, STUDIO |
| PREMIUM | Negrita con contorno | `three_two_words` | `highlight_in_sentence` | dinámico | GUION, IMAGEN, VIDEO, STUDIO |

**horizontal**

| Familia | Perfil | Modo de cue | Efecto | Pintado | Componentes |
|---|---|---|---|---|---|
| AIVC | AIVC \| Modo Estándar | `single_line` | — | estático | GUION, IMAGEN, VIDEO, STUDIO |

En total hay 83 perfiles: 79 verticales y 4 horizontales.

**AIVC | Modo Estándar** (`aivc_modo_estandar`) es el estilo por defecto del
sistema en horizontal y, de momento, el único: GUION, IMAGEN, VIDEO, STUDIO y
TRADUCTOR. Poppins SemiBold blanca con sombra, `font_size` 28, mayúscula de
42 px y línea base a ~972 px de 1080 (`margin_v` 19), 42 letras por línea como
máximo y cortes por frases (`sentence_breaks`,
[§4](#4-cue_policy-cómo-se-corta-el-texto)). En STUDIO SRT + VIDEO lleva la
misma letra, tamaño, posición y sombra, pero el SRT se pinta tal cual, sin
cortes por frases ni agrupar; una línea del SRT que no cabe en el ancho pasa a
dos.

Otro estilo horizontal («AIVC | Modo Conciencia», «AIVC | Modo Premium»…) es un
JSON por componente en la misma carpeta, sin tocar Python:
`config/profiles/<componente>/horizontal/aivc/subtitulos/<profile_id>.json`,
con `family` `aivc` y su propio `profile_id` y `display_name`. Todos los modos
de cue y efectos del [apartado 4](#4-cue_policy-cómo-se-corta-el-texto) en
adelante valen también en horizontal.

**MODO CONCIENCIA** (vertical): «Podcast» va en Poppins SemiBold blanca con
sombra; «Palabra única», en Oswald. «Podcast»: `font_size` 22, mayúscula de
58 px y línea base a ~1521 px de 1920 (`margin_v` 52).

**PREMIUM** (vertical; en el menú, primero «Negrita con contorno» por su
`menu_order`): «Negrita con contorno» es Montserrat Black en MAYÚSCULAS,
blanca con contorno negro y sombra suave, 2–3 palabras (14 letras) centradas a
~66 % de la altura, con la palabra que suena en amarillo `#FFE14D`.
«Cine documental» es Playfair Display SemiBold cursiva, frase en una o dos
líneas, con una línea fina encima (`rule`) y sombra suave, a ~72 % de la
altura. Los dos quedan fuera de las zonas seguras de TikTok e Instagram (12 %
de arriba, 20 % de abajo y 15 % derecho entre el 30 % y el 80 % de la altura)
con texto normal; una palabra de más de ~15 letras en la Negrita, o una línea
de SRT que ocupe tres líneas en Cine, sí entran. En SRT + VIDEO el SRT se pinta
tal cual: para la Negrita conviene un SRT de 2–3 palabras por línea (como el
que saca SOLO VIDEO), y la palabra amarilla se reparte por letras dentro de
cada línea (no hay tiempos por palabra).

**PRIMADO NEGATIVO** (vertical, solo STUDIO): «Con interfaz» es para los
vídeos con el marco de tira de película; el subtítulo va en la franja negra de
debajo del clip. Gotham Narrow Bold blanca, sin contorno, caja ni sombra, con
el texto tal como viene (`bold: false`: la fuente ya es la negrita y con `true`
libass la engruesa más). Cada línea del SRT sale entera en una línea, centrada
y sin efectos: aparece y desaparece con ella. La primera línea está siempre en
el mismo sitio, a ~71 % de la altura (centro de la mayúscula a ~1366 px de
1920; mayúscula de ~45 px: `font_size` 11 con `scale_x` y `scale_y` 105,
`margin_v` 199, que es entero: cada punto mueve ~6,7 px). Si la frase no cabe
en 996 px (`margin_l` y `margin_r` 15), pasa a dos líneas del mismo
tamaño y la segunda va debajo (`alignment` 8: el texto cuelga de `margin_v`).
Va con pintado dinámico porque en el estático `force_style` lee `alignment` con
la numeración antigua de SSA (el 8 queda a media altura y a la izquierda). En
SOLO VIDEO cada subtítulo es un grupo de 2–3 palabras según la voz
(`three_two_words`, 16 letras como máximo, con las reglas de SUB-T), con sus
comas y su punto.

«Sin interfaz» es para los vídeos a pantalla completa (sin marco): Montserrat
Medium en MAYÚSCULAS (`text_case: uppercase`, con sus tildes y con ¿? ¡! y …),
sin comas ni puntos (`remove_commas` y `remove_periods`), blanca, sin contorno
ni caja, con una sombra negra muy suave (`shadow` 1, `back_colour`
`&HB0000000`, `shadow_blur` 2) para que se lea sobre zonas claras. Grupos de
1 o 2 palabras, a veces 3, según la voz (`three_two_words` con las reglas de
SUB-T, 10 letras como máximo); las palabras cortas («de», «la», «que»…) no se
quedan solas y pueden alargar el grupo hasta 6 letras más. Nada en pantalla en
los silencios. Sin animación. La primera línea está siempre a ~70 % de la altura
(centro de la mayúscula a ~1344 px de 1920; mayúscula de 34 px: `font_size` 10
con `scale_x` y `scale_y` 100, `margin_v` 196); si un
grupo no cabe en 996 px, pasa a dos líneas del mismo tamaño y la segunda va
debajo, como en «Con interfaz». En SRT + VIDEO se pinta el SRT tal cual, solo
en mayúsculas (con sus comas, si las tiene). La coma corta el grupo antes de
quitarse. Unos puntos suspensivos escritos con tres puntos («...») cuentan como
«…»: se quedan tal cual aunque el estilo quite los puntos.

**Segunda voz en amarillo (los dos estilos de PRIMADO NEGATIVO).** En estos
vídeos hablan dos personas: una en blanco y otra en amarillo (#F0C50F). Whisper
no sabe quién habla, así que la segunda voz se marca a mano en el SRT y se pinta
con SRT + VIDEO:

1. Haz SOLO VIDEO con el estilo. Al terminar, el resumen de la terminal dice en
   la línea `SRT agrupado` dónde queda el SRT agrupado que se pintó
   (`output/<proyecto>/subtitles/<proyecto>_three_two_words.srt`), ya en trozos
   cortos.
2. Cópialo, corrige lo que haga falta y pon un `*` al principio de cada
   subtítulo de la segunda voz (con o sin espacio detrás). Las palabras, los
   tiempos y los cortes son los tuyos: SRT + VIDEO los pinta tal cual.
3. Haz SRT + VIDEO con esa copia y el mismo estilo. Un subtítulo que empieza por
   `*` sale en amarillo y sin el `*`; los demás, en blanco. En «Sin interfaz»
   también sale en mayúsculas.

```text
5
00:00:05,140 --> 00:00:06,132
Baba Yaga.

6
00:00:09,720 --> 00:00:10,060
*¿El hombre

7
00:00:10,060 --> 00:00:10,620
* del saco?
```

Aquí «Baba Yaga.» sale en blanco y «¿El hombre» y «del saco?», en amarillo. El
color y la marca están en el perfil (`render_style.second_voice`, apartado 5).
En SOLO VIDEO no hay marcas: todo sale en blanco. El `<proyecto>_pintado.srt`
de SRT + VIDEO guarda la copia tal cual, con sus `*`.

**Perfiles iguales a propósito.** En STUDIO vertical, «Línea única» y «Tres
palabras» (ESTILO ESTÁNDAR) tienen hoy la misma configuración. Es
intencionado: son estilos distintos que se ajustarán por separado; no son
duplicados.

**Cómo regenerar la tabla** cuando cambien los perfiles: guardar este código en
un archivo fuera del repositorio y ejecutarlo desde la raíz con
`python -B <archivo>`. Lee los JSON de `config/profiles/` y las etiquetas y el
orden del menú de `labels.py`, e imprime las dos tablas en Markdown:

```python
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
sys.stdout.reconfigure(encoding="utf-8")
from app.controllers.interaction.labels import family_label, presentation_families

COMPONENTS = ("guion", "imagen", "video", "studio")
rows = defaultdict(list)
for path in Path("config/profiles").glob("*/*/*/subtitulos/*.json"):
    profile = json.loads(path.read_text(encoding="utf-8"))
    style = profile["render_style"]
    effects = [style.get(key) for key in ("cue_effect", "word_effect")]
    effect = ", ".join(f"`{name}`" for name in effects if name not in (None, "none"))
    row = (profile["family"], profile["display_name"], profile["cue_policy"]["mode"],
           effect or "—", "dinámico" if style.get("dynamic") else "estático")
    rows[profile["format"], row].append(profile["component"])

for profile_format in sorted({key[0] for key in rows}, reverse=True):
    print(f"\n**{profile_format}**\n")
    print("| Familia | Perfil | Modo de cue | Efecto | Pintado | Componentes |")
    print("|---|---|---|---|---|---|")
    order = presentation_families(sorted({row[0] for fmt, row in rows if fmt == profile_format}))
    keys = sorted((row for fmt, row in rows if fmt == profile_format),
                  key=lambda row: (order.index(row[0]), row[1].casefold(), row[2]))
    for family, name, mode, effect, painting in keys:
        components = sorted(rows[profile_format, (family, name, mode, effect, painting)],
                            key=COMPONENTS.index)
        print(f"| {family_label(family)} | {name.replace('|', chr(92) + '|')} | `{mode}` "
              f"| {effect} | {painting} | {', '.join(c.upper() for c in components)} |")
```

El total sale de contar los archivos:
`git ls-files "config/profiles/*/subtitulos/*.json"`.

---

## 4. `cue_policy`: cómo se corta el texto

`SubtitleCueTransformer` (`app/modules/subtitles/pipeline/cue_transformer.py`)
crea el modelo de corte que pide `cue_policy.mode` a través de
`CueModelRegistry` y aplica después `text_case` a cada línea.

**Claves comunes:**

| Clave | Valores | Para qué sirve |
|---|---|---|
| `mode` | uno de los 8 modos de abajo | Cómo se agrupan las palabras en líneas |
| `text_case` | `original`, `uppercase`, `lowercase` | Mayúsculas o minúsculas del texto pintado |
| `punctuation` | 12 booleanos | Qué signos se quitan del texto pintado: `remove_commas`, `remove_periods`, `remove_colons`, `remove_semicolons`, `remove_question_marks`, `remove_exclamation_marks`, `remove_ellipsis`, `remove_hyphens`, `remove_em_dashes`, `remove_double_quotes`, `remove_single_quotes`, `remove_parentheses`. Tres puntos seguidos («...») cuentan como «…»: van con `remove_ellipsis`, no con `remove_periods` |
| `significant_gap_threshold` | segundos (> 0) | Una pausa de al menos este tiempo entre dos palabras abre un grupo nuevo |
| `max_chars_per_line` | entero (> 0) | Letras que caben en una línea |
| `min_duration`, `max_duration` | segundos | Límites de duración de cada línea cuando el tiempo de una línea del SRT se reparte sin tiempos por palabra |

**Los 8 modos** (`app/modules/subtitles/modes/`):

| Modo | Qué muestra | Claves propias, además de las comunes |
|---|---|---|
| `single_line` | Una línea cada vez, cortada por sentido: corta en las pausas, prefiere cortar en la puntuación y evita acabar una línea en una preposición, un artículo o una conjunción, o dejar una palabra sola al final. Con `sentence_breaks` (MC-L2) sigue las frases, por este orden: ninguna línea dura más de `max_duration`; el final de una frase no se junta con un trozo de la siguiente (sí con la siguiente entera, si cabe); ninguna línea acaba en palabra cortita (`short_words` de `config/three_two_words.json`) ni en una que abre idea (`opening_words` de `config/single_line.json`), salvo que cierre su frase: pasa a la línea siguiente, también después de una pausa; una frase entera no se queda sola menos de `min_duration` en pantalla: va con el principio de la siguiente (dos palabras o más) o, si no cabe o hay una pausa en medio, con el trozo final de la anterior, partida por su mejor corte; si el final de la frase cabe en la línea, la línea llega hasta él; se evitan las líneas de una palabra y las de menos de `min_duration`; y, tras una coma, la línea llega hasta otro signo. Cada línea dura lo que duran sus palabras; si es menos de `min_duration`, se alarga en el silencio que venga después hasta llegar a ese tiempo, sin pisar la línea siguiente | `max_chars_per_line`, `min_duration`, `max_duration`; `sentence_breaks` (opcional; `true` o `false`); `syllabify` (solo con `continuous_karaoke`) |
| `cumulative_line` | Una línea que crece palabra a palabra dentro de cada frase; solo se ve una línea a la vez | Las de `single_line`, sin `sentence_breaks` |
| `three_two_words` | Grupos de 3 y 2 palabras alternos o, con `fixed_chunk_size`, grupos de ese número de palabras. La puntuación cierra el grupo y una palabra acabada en «-mente» va sola. Una palabra cortita (`config/three_two_words.json`: «y», «de», «la»…) nunca va sola ni cierra un grupo: va con la palabra siguiente aunque el grupo pase `max_chars_per_line` hasta `extra_chars`; si ni así cabe, pasa al grupo siguiente (o, si el grupo es solo de cortitas, se lleva la palabra igualmente). Un último grupo de una sola palabra se junta con el anterior si caben en el máximo más `extra_chars`, y un grupo con tiempos más corto que `min_group_seconds` (no da tiempo a leerlo), también si sus palabras duran 0 s, se junta con el siguiente, o con el anterior si cierra frase, si van seguidos y caben. Si no se puede juntar, dura `min_group_seconds`: toma el silencio de después, lo que le sobra del mínimo al grupo siguiente, el silencio de antes y lo que le sobra al anterior, sin solaparse (un grupo de 0 s con silencio detrás de al menos el mínimo, o pegado al siguiente, sigue como antes). Con tiempos por palabra, cada grupo va del inicio de su primera palabra al final de la última: `min_duration` no lo adelanta ni lo solapa con el siguiente (SUB-T). Un grupo tiene como máximo `max_group_words` palabras (3): uno de 4 se parte en 2 + 2 si el primer trozo no acaba en cortita («nada más \| que hablar.»); las de `can_close_group` («que», «ya») sí pueden cerrarlo («ya que \| el conocimiento»). Si no hay corte 2 + 2, va en 3 + 1 cuando la palabra que queda sola no es cortita, y solo ahí el trozo de 3 puede acabar en cualquier cortita («ya se te \| revelará»). Si esa última también es cortita, se queda entero (SUB-T2) | `max_chars_per_line`, `min_duration`, `max_duration`, `fixed_chunk_size` (opcional) |
| `two_lines` | Hasta dos líneas equilibradas en largo | Las de `three_two_words` sin `fixed_chunk_size`; `max_lines` (tiene que ser 2) y `balance_ratio_threshold` (0,5–1,0; si falta, 0,75) |
| `word_by_word` | Una palabra cada vez | `min_duration`, `max_duration`, `micro_cues`, `min_word_display` (opcional) |
| `rolling_window` | Una ventana de hasta `window_size` palabras que avanza una palabra cada vez; empieza por la palabra que suena y, si no cabe en `max_chars_per_line`, pierde palabras por el final | `window_size` (≥ 2), `max_chars_per_line` |
| `roll_up` | Líneas sucesivas de ancho fijo; con pintado dinámico, las últimas `visible_lines` suben como en un rótulo ([apartado 6](#6-pintado-estático-y-dinámico)) | `max_chars_per_line`, `visible_lines` (2, 3 o 4) |
| `acoustic_burst` | Un bloque por cada tramo de voz entre pausas, con un tope de letras | `hard_max_chars` |

`micro_cues` (solo `word_by_word`): `enabled`, `min_frames`,
`min_display_seconds` y `merge_preference` (`next` o `previous`). Con
`enabled: true`, una palabra que se vería menos de `min_frames` fotogramas o de
`min_display_seconds` segundos se alarga o se une a su vecina, sin quitar
palabras. Los fotogramas por segundo salen del perfil operacional
(`video_style.fps`, o `studio.output.fps` en STUDIO).

`min_word_display` (opcional, solo `word_by_word` con tiempos por palabra;
SUB-T2): ninguna palabra se ve menos de `seconds` segundos. Toma el silencio de
después o tiempo de las palabras siguientes, que entonces salen algo más tarde:
nunca antes de su voz ni más de `max_delay_seconds` después. Donde se habla
demasiado deprisa para eso, se juntan dos palabras (las menos posibles, y sin
pasar por encima de un signo si se puede evitar). Con esta clave no se aplica
`micro_cues`. Las dos claves son obligatorias si se declara; si falta o no vale
una, error CONFIG. La llevan los cuatro «Modo Conciencia | Palabra única» (GUION,
IMAGEN, VIDEO y STUDIO), con 0,2 y 0,15; los demás estilos, no.

**Con y sin tiempos por palabra.** Si hay tiempos de Whisper utilizables, el
modo agrupa las palabras con ellos. En GUION, IMAGEN y VIDEO esos tiempos
llegan ya fuera de las pausas que escribió la voz, así que en ellas no queda
texto en pantalla, y las palabras son siempre las del guion, con sus
mayúsculas y signos, aunque Whisper oiga otra cosa
([ARCHITECTURE.md, apartado 14](ARCHITECTURE.md#14-subtítulos)). Si no los hay (EXPORTAR SRT →
CONVERTIR, o la ruta estándar cuando Whisper no da tiempos por palabra), cada
línea del SRT se corta en trozos y su tiempo se reparte entre ellos. En
«Palabra única» (`word_by_word`) y en la ventana deslizante (`rolling_window`)
se reparte entre las palabras **por letras** (letras y números; cada palabra
cuenta al menos 1): una palabra larga dura más que una corta. Son tiempos
**estimados**; los exactos salen de Whisper (TRANSCRIBIR o SOLO VIDEO). Antes
de A1 se repartía a partes iguales (en PRUEBA-GS, hasta 1,1 s de desfase con la
voz). Una palabra de duración 0 se alarga hasta que empieza la línea siguiente, como
mucho `significant_gap_threshold` segundos; las líneas nunca se solapan.

**Un número no se parte si cabe.** Con los números en palabras
([apartado 10](#10-los-números-en-palabras)), «dos mil veintisiete» o
«veinticinco por ciento» van enteros en una línea o grupo cuando caben:

- `three_two_words`: el número cuenta como una sola palabra si cabe en
  `max_chars_per_line` más `extra_chars`, también con `fixed_chunk_size`. Sus
  palabras no pasan por la lista de palabras cortitas, así que la «y» de «diez y
  media» no abre ni cierra un grupo.
- `two_lines`, `roll_up` y `acoustic_burst`: el corte cae antes o después del
  número si cabe en la línea (o en `hard_max_chars`).
- `single_line` y `cumulative_line`: cortar dentro de un número suma
  `subtitle_split_penalty` (`config/numbers_to_words.json`) al coste del corte,
  y con `sentence_breaks` no se corta ahí si hay otro corte que cumpla las
  reglas.

Un número que no cabe se corta entre sus palabras como cualquier texto.
`word_by_word` y `rolling_window` van palabra a palabra: no cambian.

---

## 5. `render_style`: cómo se ve

`SubtitleConfigLoader` (`app/modules/video/config/loaders/subtitle_loader.py`)
valida el bloque al descubrir el perfil.

**Obligatorias:**

| Clave | Valores | Para qué sirve |
|---|---|---|
| `font` | texto | Fuente. `FontManager` traduce los alias de `config/fonts.json` (`anton`, `gotham`, `oswald`, `poppins semibold`, `unisans`, `montserrat black`, `playfair display semibold`…) a las fuentes de `assets/fonts/`; otro nombre se pasa tal cual (y libass lo busca también entre las fuentes instaladas en el sistema). Una fuente variable no sirve para otro grosor: libass solo usa su instancia por defecto; hace falta el archivo fijo de ese grosor. Si falta el archivo de una fuente con reserva declarada (`gotham` y `unisans`), se usa su reserva, Anton, y la terminal avisa |
| `font_size` | entero (> 0) | Tamaño de letra |
| `bold` | booleano | Negrita |
| `primary_colour`, `outline_colour`, `back_colour` | color ASS `&HAABBGGRR` | Texto, contorno y sombra o caja |
| `border_style` | `1` o `3` | 1: contorno y sombra; 3: caja detrás del texto |
| `outline`, `shadow` | entero (≥ 0) | Grosor del contorno y de la sombra |
| `alignment` | 1–9 | Posición, como el teclado numérico (2: abajo en el centro) |
| `margin_v` | entero (≥ 0) | Distancia al borde de arriba o de abajo |
| `offset` | segundos | En la ruta estándar desplaza todos los tiempos del SRT antes de pintarlo. STUDIO exige `0` para no tocar los tiempos del SRT |

**Opcionales** (si faltan, no cambian el aspecto):

| Clave | Valores | Para qué sirve |
|---|---|---|
| `italic`, `underline`, `strikeout` | booleano | Cursiva, subrayado y tachado |
| `secondary_colour` | color ASS | Color de las palabras que no están activas en los efectos por palabra |
| `margin_l`, `margin_r` | entero (≥ 0) | Márgenes izquierdo y derecho |
| `scale_x`, `scale_y` | número, en % (100 = normal) | Ancho y alto de la letra |
| `spacing` | número | Espacio entre letras |
| `dynamic` | booleano | Pintado dinámico ([apartado 6](#6-pintado-estático-y-dinámico)) |
| `cue_effect`, `word_effect` | nombre del efecto o `none` | Efecto de la línea o de la palabra ([apartado 7](#7-efectos-cue_effect-y-word_effect)) |
| `scroll_duration_ms` | entero (> 0) | Con `roll_up` y pintado dinámico: lo que tarda en subir una línea |
| `shadow_blur` | número (> 0) | Sombra suave: la sombra (`shadow`, color `back_colour`) se difumina esta cantidad. Exige `dynamic: true` y `shadow` ≥ 1 |
| `rule` | objeto `{width, thickness, gap, colour}` | Línea fina encima de cada línea mientras se ve: ancho, grosor, separación hasta el texto (números; `gap` puede ser 0) y color ASS. Exige `dynamic: true`, `alignment` 7, 8 o 9 (texto colgado de arriba: la línea no se mueve aunque el texto ocupe más líneas), ningún `cue_effect` y `margin_l` y `margin_r` (la línea se coloca entre ellos, como el texto) |
| `second_voice` | objeto `{marker, primary_colour}` | Segunda voz de un diálogo: un subtítulo cuyo texto empieza por `marker` (texto sin espacios al principio ni al final, p. ej. `*`; puede llevar espacios detrás) se pinta en `primary_colour` (color ASS) y sin la marca. Con pintado dinámico (lo exige); en las rutas sin marcas (SOLO VIDEO) no cambia nada. Un perfil sin `second_voice` pinta la marca como un carácter más (el SRT tal cual). Lo usan los dos estilos de PRIMADO NEGATIVO (`*`, #F0C50F = `&H000FC5F0`) |
| `shrink_to_fit` | objeto `{min_font_size, max_lines, keep_out}` | Encoger hasta caber: una línea que no cabe se pinta más pequeña, como mucho hasta `min_font_size` (número, mayor que 0 y menor que `font_size`, en sus mismas unidades). Cabe si, partida entre los márgenes, ocupa como mucho `max_lines` líneas (entero ≥ 1), no se sale del vídeo y no toca ninguna zona de `keep_out` (lista de zonas `{left, top, right, bottom}`, fracciones del vídeo entre 0 y 1 desde la esquina de arriba a la izquierda). `keep_out` es opcional: si falta, el perfil toma las zonas seguras de su formato de `config/subtitle_safe_areas.json` (abajo); un perfil que las necesite distintas declara las suyas. Exige `dynamic: true` y `margin_l` y `margin_r`; no se combina con `active_pill` |

Un valor que no vale en `shadow_blur`, `rule`, `shrink_to_fit` o `second_voice` para con un
error CONFIG en español que nombra el perfil, la clave y cómo arreglarlo.

**Cómo se pintan** (`AssSubtitleBuilder`): con `shadow_blur`, el estilo va sin
sombra y cada diálogo tiene una copia debajo, en su propia capa, que solo deja
ver la sombra, difuminada (`\blur`); el texto, su contorno y los dibujos siguen
nítidos y suben por encima de todas las copias. libass no dibuja ni la sombra
de un texto sin contorno cuyo relleno es del todo transparente, así que la
copia deja el relleno a 1/255 de opacidad (`\1a&HFE&`), tapado por el texto.
Con `rule`, cada línea lleva un rectángulo (`\p1`) `gap` por encima de
`margin_v`, centrado entre los márgenes o en el margen según `alignment`; con
`shadow_blur`, la línea también tiene su sombra suave. Sin las dos claves el
ASS sale igual que antes, byte a byte.

**Encoger hasta caber** (`ShrinkToFitLayout`,
`app/modules/video/subtitles/shrink_to_fit.py`): para cada línea del SRT mide
con la fuente de verdad (`FontMetricsEngine`, como la mide libass) dónde
quedaría cada línea partida entre los márgenes, con su contorno, su sombra y
el difuminado de la sombra. Si a su tamaño cabe, no cambia nada. Si no, prueba
de mayor a menor y usa el mayor tamaño entero que cabe; si ni el mínimo cabe,
usa el mínimo. A esa línea se le pone `\fs` con el tamaño nuevo y el contorno
(y la sombra normal) en la misma proporción; la sombra suave y la línea fina no
cambian. No se aplica con `roll_up`. Los perfiles PREMIUM lo llevan, sin
`keep_out`, con como mucho 3 líneas: una palabra de 19 letras o una línea de SRT
de 88 letras quedan dentro, y la Negrita no sube a tapar la cara.

**Zonas seguras** (`config/subtitle_safe_areas.json`,
`app/shared/subtitle_safe_areas.py`): las partes del vídeo que tapan los botones
y textos de las redes, una entrada por formato que las usa
(`"vertical": {"keep_out": [ … ]}`, cada zona como en `keep_out`). Hoy solo
vertical, las de TikTok e Instagram: 12 % de arriba, 20 % de abajo y 15 % de la
derecha entre el 30 % y el 80 % de la altura (ningún perfil horizontal usa
`shrink_to_fit`). `SubtitleProfileResolver` las pone al leer el perfil
(`with_format_safe_areas`), así que todas las rutas las ven igual. Si el archivo
falta, no declara el formato o una zona no vale, error CONFIG en español que
nombra el archivo; solo se lee para perfiles con `shrink_to_fit` sin `keep_out`.

Los tamaños y márgenes se escriben en la rejilla de 384 × 288 que libass usa
para un SRT (`shadow_blur`, el grosor y la separación de `rule`, en vertical;
su ancho, en horizontal). Con pintado dinámico se escalan a la resolución real del vídeo
(`AssVisualScaleNormalizer`), así que el mismo valor se ve igual con los dos
pintados.

---

## 6. Pintado estático y dinámico

| | Estático | Dinámico |
|---|---|---|
| Cuándo | `dynamic` falta o es `false` | `dynamic: true` |
| Qué se pinta | El SRT, con el filtro `subtitles` de FFmpeg y un estilo fijo (`force_style`, `SubtitleStyleBuilder`) | Un ASS temporal hecho a partir del SRT final (`AssSubtitleBuilder`), con el filtro `ass` |
| Efectos | No | `cue_effect`, `word_effect` y la subida de `roll_up` |

En los dos casos las fuentes salen de `assets/fonts/`. El ASS dinámico usa como
`PlayResX`/`PlayResY` la resolución del vídeo; no sustituye al SRT, que queda
igual, y se borra al terminar el render, también si falla. Las etiquetas ASS
las escribe solo el programa: en el texto se escapan las barras, las llaves y
los saltos de línea para que nunca se lean como órdenes.

Con `roll_up`, `dynamic: true` y `scroll_duration_ms`, se ven a la vez las
últimas `visible_lines` líneas y cada línea nueva entra por abajo empujando a
las anteriores; tras una pausa de al menos `significant_gap_threshold`, el
bloque empieza vacío.

---

## 7. Efectos: `cue_effect` y `word_effect`

- Un perfil lleva como mucho un efecto: `cue_effect` (de la línea entera) o
  `word_effect` (de cada palabra dentro de la línea), no los dos. `none` o la
  clave ausente es sin efecto.
- Cualquier efecto exige `dynamic: true`; si no, el perfil no pasa la
  validación.
- Las claves de ajuste de cada efecto van también en `render_style`; entre
  paréntesis, el valor si falta.

**`cue_effect`:**

| Efecto | Qué hace | Ajustes |
|---|---|---|
| `gravity_drop` | La línea cae desde arriba y rebota antes de quedarse en su sitio. Una línea de menos de 0,25 s sale sin caída | `drop_height_px` (100), `bounce_elasticity` (0,30; entre 0 y 1) |

**`word_effect`:**

| Efecto | Qué hace | Ajustes |
|---|---|---|
| `highlight_in_sentence` | La palabra que suena va en `primary_colour`; las demás, en `secondary_colour` (o en `primary_colour` si falta) | — |
| `active_pill` | Un recuadro de color detrás de la palabra que suena | `pill_colour` (obligatorio), `pill_padding` (6), `pill_radius` (4) |
| `pop_in_sentence` | La palabra que suena crece y vuelve a su tamaño | `word_pop_scale` (125; entre 100 y 300, en %) |
| `alpha_fade` | Las palabras aparecen una a una con un fundido | `fade_duration_ms` (150) |
| `typewriter` | Las letras aparecen una a una, como a máquina | `typewriter_cursor` (no), `cursor_char` (`_`, un solo carácter) |
| `continuous_karaoke` | La línea se rellena de color sílaba a sílaba | Exige `cue_policy.syllabify: true` |

---

## 8. Tiempos por palabra de los efectos

Los efectos de `word_effect` necesitan saber cuándo suena cada palabra de la
línea. Para cada línea, `AssSubtitleBuilder` usa los tiempos de Whisper si sus
palabras coinciden con las de la línea (mismo número y mismo texto, sin contar
mayúsculas ni signos). Si no, reparte la duración de la línea entre sus
palabras en proporción a sus letras (`approximate_word_timings`), sin cambiar
los tiempos ni el texto de la línea.

| Ruta | De dónde salen los tiempos por palabra |
|---|---|
| GUION, IMAGEN y VIDEO | Del JSON de Whisper (`subtitles/subtitulos_whisper.json`), fuera de las pausas de la voz, y con las palabras del guion, alineadas con Whisper igual que en el SRT: cada palabra del guion emparejada con una de Whisper lleva su tiempo, aunque Whisper la escriba distinta; un tramo en que Whisper oye más o menos palabras que el guion se reparte por letras dentro de su propio tiempo, entre sus vecinas, sin poner texto en las pausas de la voz que caigan dentro (las palabras hasta un final de frase del guion van antes de la pausa); las palabras que Whisper añade no salen |
| STUDIO, SOLO VIDEO | De Whisper; una línea que no coincide se reparte por letras. Guarda además el tiempo de cada palabra junto a cada SRT que saca (ver abajo) |
| STUDIO, SRT + VIDEO | Del archivo de palabras que esté junto al SRT, si lo hay; una línea que no coincide con él (el SRT se corrigió a mano) se reparte por letras, y la terminal avisa de cuántas. Sin archivo, por letras. El SRT se pinta tal cual |
| STUDIO, VIDEO + AUDIO \| SRT | Como SRT + VIDEO: del archivo de palabras junto a su SRT, si lo hay (líneas corregidas por letras, con el mismo aviso); sin archivo, por letras. El SRT se pinta tal cual |

**Archivo de palabras** (`StudioWordTimes`, `app/modules/studio/word_times.py`):
SOLO VIDEO y EXPORTAR SRT ➜ VIDEO: TRANSCRIBIR guardan, junto a cada SRT que
sacan, `<nombre del SRT sin .srt><word_times.file_suffix>` (en
`config/studio.json`, hoy `_palabras.json`; si falta o no acaba en `.json`,
error CONFIG): las palabras que oyó Whisper con su inicio y su fin, en
segundos. Para que SRT + VIDEO o VIDEO + AUDIO | SRT lo usen, se trae a su
carpeta con el SRT y con el mismo nombre (`proyecto_three_two_words.srt` y
`proyecto_three_two_words_palabras.json`). Solo cambia cuándo se enciende cada
palabra dentro de la línea, en los perfiles que la encienden (`word_effect`):
el texto y los tiempos de las líneas no cambian. El archivo guarda los tiempos
tal como los dio Whisper. Un archivo que no se puede leer avisa y todo va por
letras.

**Palabras de 0 s.** Whisper escribe a veces una palabra que empieza y acaba en
el mismo instante. En todas las rutas (`with_time_for_untimed_words`, en
`app/modules/subtitles/policies/timing.py`, que aplica `AssSubtitleBuilder` a los
tiempos que recibe) esa palabra recibe el hueco hasta la siguiente; si la
siguiente empieza en ese mismo instante, 1 ms: no llega a encenderse y la
siguiente se enciende a su hora. Así ninguna línea vuelve al reparto por letras
por una palabra de 0 s.

Cómo se transcribe con Whisper y cómo se quitan las frases que inventa:
[ARCHITECTURE.md, apartado 14](ARCHITECTURE.md#14-subtítulos).

---

## 9. STUDIO: qué SRT se pinta y cuál se corrige

SRT + VIDEO y VIDEO + AUDIO | SRT pintan el SRT tal cual: del perfil solo toman
el aspecto (`render_style`) y `text_case`. SOLO VIDEO pinta un SRT adaptado al
modo de cue del perfil, `<proyecto>_<modo>.srt`; para corregir una palabra se
corrige ese archivo y se pinta con SRT + VIDEO, junto con su
`<proyecto>_<modo>_palabras.json` para que la palabra que suena siga a su
tiempo en las demás líneas ([apartado 8](#8-tiempos-por-palabra-de-los-efectos)). Qué archivo queda en cada caso:
[ARCHITECTURE.md, apartado 8](ARCHITECTURE.md#cómo-se-tratan-los-subtítulos-en-studio).

---

## 10. Los números en palabras

En español, los números escritos con cifras se leen y se pintan en palabras
(NUM1): «2027» es «dos mil veintisiete» en la voz y en los subtítulos. Lo hace
un solo convertidor, `number_words` (`app/shared/number_words.py`), con las
palabras de `config/numbers_to_words.json`; si el archivo falta o no vale, error
CONFIG en español.

| Se escribe | Se lee y se pinta |
|---|---|
| 2027; 1.000, 1 000 o 1,000; 1.250.000 | dos mil veintisiete; mil; un millón doscientos cincuenta mil |
| 2027-2030 o 2027–2030 | dos mil veintisiete a dos mil treinta |
| 3,5 o 3.5; -3; 1/2 | tres coma cinco; menos tres; medio |
| 25 % o 25%; 5 € o 5 euros; 5 $; $5 millones | veinticinco por ciento; cinco euros; cinco dólares; cinco millones de dólares |
| 1.º o 1º; 2.ª; 3er | primero; segunda; tercer |
| 10:30; 10:15; 10:45; 22:00; a las 10.30 | diez y media; diez y cuarto; diez y cuarenta y cinco; veintidós horas; a las diez y media |
| 12/05/2027 | doce de mayo de dos mil veintisiete |
| 1 libro; 21 años; 21 veces; 200 personas | un libro; veintiún años; veintiuna veces; doscientas personas |
| Mateo 13; Mateo 13:4 | Mateo trece; Mateo trece, cuatro |

Se quedan como están las cifras pegadas a letras, o unidas a ellas con un guion,
porque son nombres y no cantidades: «mp3», «H2O», «3D», «4K», «COVID-19»,
«v2.0». Un número de más de 12 cifras, o unos decimales de más de 3, se leen
cifra a cifra.

**Dónde se aplica:**

| Sitio | Qué se convierte |
|---|---|
| GUION, IMAGEN y VIDEO | El texto que lee la voz (las 6 voces), los subtítulos y lo que se dice en cada escena. `guion.txt` se queda como se escribió, con sus cifras |
| Voz clonada | Además, lo que oye Whisper al comprobar cada trozo, para comparar palabras con palabras |
| STUDIO SOLO VIDEO y EXPORTAR SRT → TRANSCRIBIR | Lo que escribe Whisper, antes de colocar cada palabra por su sonido; el registro dice «Números que escribe Whisper, en palabras: …» |
| TRADUCTOR | La traducción: `_es.srt`, la parte española de `_bilingue.txt`, la voz y los subtítulos pintados. `_en.srt` se queda como lo escribe Whisper |

**Dónde no:** un SRT tuyo se respeta tal cual. SRT + VIDEO y VIDEO + AUDIO | SRT
lo pintan como está y EXPORTAR SRT → CONVERTIR no cambia sus cifras. Un SRT que
salió de SOLO VIDEO o de TRANSCRIBIR ya lleva los números en palabras.

Whisper escribe «el 1 de enero» tanto si se dice «uno» como si se dice
«primero»: en SOLO VIDEO y TRANSCRIBIR sale «uno de enero». Si dijiste
«primero», corrige el SRT y píntalo con SRT + VIDEO.
