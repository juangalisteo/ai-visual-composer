# Instalación de AI Visual Composer

Este documento explica la instalación y configuración inicial del entorno
necesario para ejecutar AI Visual Composer.

Para el uso normal una vez instalado, ver [START.md](START.md).

Otros documentos:

| Para saber… | Documento |
|---|---|
| Cómo se usa el programa (menús, carpetas de entrada, resultados) | [START.md](START.md) |
| Cómo está construido por dentro | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Qué familias y perfiles de subtítulos hay y cómo se ven | [SUBTITLES.md](SUBTITLES.md) |
| Cómo se genera la voz y cuánto dura un guion | [VOICEOVER.md](VOICEOVER.md) |

---

## 1. Requisitos del sistema

AI Visual Composer está pensado para ejecutarse en local.

Entorno recomendado:

```text
Sistema operativo: Windows
Python: entorno 3.x moderno
GPU: NVIDIA
Aceleración de GPU: entorno compatible con CUDA
```

El sistema necesita además suficiente:

- VRAM de GPU para Whisper, Ollama y la voz Chatterbox;
- RAM del sistema;
- espacio en disco para los modelos de IA;
- espacio en disco para el contenido audiovisual generado.

Los requisitos de hardware reales dependen de los modelos que se usen.

---

## 2. Componentes necesarios

AI Visual Composer se apoya en los siguientes componentes externos principales:

```text
Python
FFmpeg
Ollama
Piper ONNX
Chatterbox Multilingual (opcional, con su propio entorno de Python)
OpenAI Whisper
```

Cada componente cumple una función distinta: no son dependencias
intercambiables entre sí.

---

## 3. Entorno Python

Abre una terminal en la raíz del proyecto.

Comprueba Python:

```powershell
python --version
```

Crea un entorno virtual:

```powershell
python -m venv .venv
```

Actívalo:

```powershell
.\.venv\Scripts\Activate.ps1
```

Actualiza pip:

```powershell
python -m pip install --upgrade pip
```

Instala las dependencias del proyecto:

```powershell
pip install -r requirements.txt
```

`requirements.txt` lista solo los paquetes de Python que usa directamente AI
Visual Composer:

- `requests`: peticiones HTTP al servicio local de Ollama;
- `Pillow`: métricas de fuente para el renderizado de subtítulos y adaptación
  de tus fotos al tamaño del vídeo;
- `onnxruntime==1.30.0`: el runtime ONNX de Piper, del detector de voz y del
  alineador de palabras (trae `numpy`);
- `piper-tts==1.8.0`: voz local (ver Piper ONNX);
- `openai-whisper`: transcripción y tiempos de subtítulos, invocado como el
  comando `whisper` (ver OpenAI Whisper);
- `pytest`: tests automáticos.

El resto de librerías se instalan como dependencias de estas.

Opcional, para desarrollo: `pre-commit` comprueba ruff y los formatos de archivo antes de cada commit (sin reescribir nada); se instala con `pip install pre-commit` y `pre-commit install`, y no forma parte de `requirements.txt`. Sus entornos y parches van a `.cache/` dentro del proyecto (ignorada por Git), no a la carpeta de usuario: el gancho de Git y las órdenes a mano necesitan unas variables de entorno, que explica [AGENTS.md §10](../AGENTS.md#10-regla-de-la-carpeta).

---

## 4. FFmpeg

AI Visual Composer usa FFmpeg para el procesado audiovisual y la composición
final.

FFmpeg se usa, entre otras, para:

- procesado de audio;
- preparación temporal de vídeo;
- movimiento;
- transiciones;
- overlays;
- efectos visuales;
- fundidos;
- subtítulos;
- codificación final del vídeo.

Comprueba la instalación:

```powershell
ffmpeg -version
```

Comprueba también FFprobe:

```powershell
ffprobe -version
```

Los dos comandos deben estar disponibles desde la terminal.

Se necesita FFmpeg 7.0 o posterior: el montaje de STUDIO usa la opción
`-/filter_complex <archivo>`, que no existe en versiones anteriores.

Si no se reconocen, instala FFmpeg y añade su carpeta de ejecutables al `PATH`
del sistema.

---

## 5. Ollama

AI Visual Composer usa Ollama para la ejecución local de modelos de lenguaje.
Solo lo necesita el TRADUCTOR.

Instala Ollama para Windows con la distribución oficial.

Tras instalarlo, comprueba:

```powershell
ollama --version
```

Comprueba los modelos instalados:

```powershell
ollama list
```

La configuración actual del proyecto (`config/ai.json`) usa:

```text
qwen3:14b
```

Si el modelo configurado no está instalado:

```powershell
ollama pull qwen3:14b
```

El modelo configurado en AI Visual Composer y el modelo instalado en Ollama
tienen que coincidir. El TRADUCTOR (sección `translator`) puede usar otro modelo
(su propio `model`): también tiene que estar instalado. Qué significa cada clave de `config/ai.json`:
[ARCHITECTURE.md §17](ARCHITECTURE.md#17-perfiles-y-configuración).

Con `keep_alive` a `0` (el valor del proyecto), Ollama descarga el modelo de la
GPU en cuanto responde, para que Whisper y la voz la tengan entera.

Para el uso normal basta con abrir la aplicación de Ollama para Windows ya
instalada.

También se puede arrancar manualmente desde una terminal:

```powershell
ollama serve
```

Ollama no tiene tiempo límite de respuesta en AI Visual Composer: una
generación puede tardar sin que el programa la corte.

Ver [START.md](START.md) para el procedimiento de arranque normal.

---

## 6. Voz: Piper ONNX y Chatterbox

AI Visual Composer usa Piper ONNX como proveedor de voz local declarativo.
Se instala a través de `requirements.txt` como `piper-tts==1.8.0`.

El proveedor necesita los siguientes recursos locales, provistos de forma
explícita:

```text
models/audio/piper/es_ES_davefx/es_ES-davefx-medium.onnx
models/audio/piper/es_ES_carlfm/es_ES-carlfm-x_low.onnx
```

El runtime comprueba que existen y son válidos antes de cargar el proveedor;
no los descarga durante la síntesis. El catálogo compartido ofrece hoy
Davefx y Carlfm a través de `backend_key="piper_onnx"`.

La síntesis de voz se resuelve con el límite técnico:

```text
Configuración declarativa de voz
→ backend_key
→ TtsBackendRegistry
→ proveedor Piper
→ VoiceBuilder
```

La generación de voz debe validarse finalmente con una ejecución real de AI
Visual Composer.

### Chatterbox Multilingual (opcional)

La voz «Chatterbox (natural, GPU)» del menú VOZ usa Chatterbox Multilingual
(Resemble AI, licencia MIT). Necesita su propio Python (3.11) con torch para
CUDA: no se instala en el entorno del proyecto. Si no lo montas, elige en el
menú una voz de Piper; si eliges Chatterbox sin su entorno, el programa para
con un error CONFIG que nombra la ruta que falta.

Todo va dentro de la carpeta del proyecto, en `models/tts/` (ignorada por Git):
nada en la carpeta de usuario ni en el registro de Windows.

```text
models/tts/
  _tools/uv/uv.exe          uv 0.13.9 (binario suelto), para montar los entornos
  _python/                  Python 3.11 del entorno de voz (lo instala uv)
  _cache/uv/                caché de uv; los paquetes de cada entorno son enlaces
                            duros a ella, así que no ocupan dos veces y el próximo
                            entorno de voz reutiliza torch sin descargarlo
  _cache/huggingface/, …    cachés del proceso de la voz (sin descargas)
  _cache/cuda/              caché de CUDA del proceso de la voz (sus archivos
                            temporales van a tmp/tts/, también en el proyecto)
  chatterbox/env/           entorno de Chatterbox (Python 3.11.18)
  chatterbox/weights/       pesos del modelo
```

Requisitos: GPU NVIDIA con unos 5 GB libres de VRAM (con las RTX 50xx, torch
2.8.0+cu128), unos 11 GB de disco (caché de uv con el entorno, 7,7 GB, y pesos, 3 GB) y
conexión a internet solo durante la instalación.

Pasos, en PowerShell desde la raíz del proyecto:

1. Descarga uv 0.13.9 para Windows
   (`https://github.com/astral-sh/uv/releases/tag/0.13.9`, archivo
   `uv-x86_64-pc-windows-msvc.zip`) y deja `uv.exe` en `models\tts\_tools\uv\`.
2. Prepara las variables de esta terminal (todo dentro de `models\tts`; sin
   lanzadores en la carpeta de usuario ni entradas en el registro):

   ```powershell
   $T = "$PWD\models\tts"
   $env:UV_CACHE_DIR = "$T\_cache\uv"
   $env:UV_PYTHON_INSTALL_DIR = "$T\_python"
   $env:UV_PYTHON_PREFERENCE = "only-managed"
   $env:UV_LINK_MODE = "hardlink"
   $env:UV_PYTHON_INSTALL_BIN = "0"
   $env:UV_PYTHON_INSTALL_REGISTRY = "0"
   $env:UV_NO_CONFIG = "1"
   $env:HF_HOME = "$T\_cache\huggingface"
   $uv = "$T\_tools\uv\uv.exe"
   ```

3. Instala Python 3.11.18, crea el entorno e instala la lista exacta de
   paquetes (`tools/voice_env/chatterbox.txt`), sin resolver dependencias:
   `chatterbox-tts` pide torch 2.6.0, que no funciona en las RTX 50xx.

   ```powershell
   & $uv python install 3.11.18 --no-bin --no-registry
   & $uv venv --python 3.11.18 "$T\chatterbox\env"
   & $uv pip install --python "$T\chatterbox\env\Scripts\python.exe" --no-deps --index-strategy unsafe-best-match -r tools\voice_env\chatterbox.txt
   ```

4. Descarga los pesos (`ResembleAI/chatterbox`, la revisión probada) en
   `models\tts\chatterbox\weights\`:

   ```powershell
   & "$T\chatterbox\env\Scripts\python.exe" -c "from huggingface_hub import snapshot_download; snapshot_download('ResembleAI/chatterbox', revision='5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18', allow_patterns=['ve.pt', 't3_mtl23ls_v2.safetensors', 's3gen.pt', 'grapheme_mtl_merged_expanded_v1.json', 'conds.pt'], local_dir=r'models\tts\chatterbox\weights')"
   ```

5. Comprueba que el entorno ve la GPU (debe decir `2.8.0+cu128 True`):

   ```powershell
   & "$T\chatterbox\env\Scripts\python.exe" -I -c "import torch; print(torch.__version__, torch.cuda.is_available())"
   ```

Las rutas del entorno, de los pesos y de las cachés están en
`config/voice_configs/chatterbox_multilingual.json`
(`backend_options.runtime` y `backend_options.model`): si lo montas en otra
carpeta del proyecto, cambia allí las rutas. Cómo funciona la voz y sus
ajustes: [VOICEOVER.md](VOICEOVER.md).

Para quitarlo, borra `models\tts\` entera (en `_python\` hay un enlace de
carpeta que crea uv; el Explorador de Windows lo borra como enlace).

---

## 7. OpenAI Whisper

AI Visual Composer usa OpenAI Whisper para la transcripción y los tiempos de
los subtítulos, invocado como el comando `whisper`.

Whisper debe estar disponible en el entorno de Python que use AI Visual
Composer.

Comprueba:

```powershell
whisper --help
```

Si Whisper está bien instalado, el comando muestra sus opciones disponibles.

El modelo, el dispositivo y el idioma que usa AI Visual Composer están en
`config/whisper.json` (en el proyecto, `medium`, `cuda` y `Spanish`; el
TRADUCTOR transcribe en inglés, con `source_language` de
`config/translator.json`). Qué significa cada clave:
[ARCHITECTURE.md §17](ARCHITECTURE.md#17-perfiles-y-configuración).

Los modelos de Whisper van dentro del proyecto, en `models/whisper/weights/`
(clave `model_dir` de `config/whisper.json`; Git ignora `models/`). El programa
le da siempre esa carpeta a Whisper (`--model_dir`). Si falta el modelo
(`medium.pt`, 1,5 GB), Whisper lo descarga ahí la primera vez que se usa y
comprueba su SHA-256; si ya lo tenías de antes en la carpeta de usuario
(`~/.cache/whisper`), puedes copiarlo a `models/whisper/weights/` para no
descargarlo otra vez. El programa ya no usa esa carpeta de usuario: puedes
borrarla si ningún otro programa tuyo usa Whisper.

```text
models/whisper/
  weights/medium.pt     el modelo (model_dir)
  _cache/triton/        caché de Triton (triton_cache_dir, apartado 8)
  _cache/cuda/          caché de CUDA (cuda_cache_dir, apartado 8)
```

Whisper depende de FFmpeg, así que FFmpeg también debe estar disponible en el
`PATH` del sistema.

### Detector de voz (Silero VAD)

Whisper acierta qué se dice, pero no siempre cuándo empieza una palabra tras
un silencio, y con música debajo no la distingue de la voz. Después de cada
transcripción, el programa busca dónde está la voz con **Silero VAD**, un
detector de voz pequeño, y pone ahí los tiempos de los subtítulos. Usa
`onnxruntime` y `numpy`, que ya instala `requirements.txt`; solo hace falta su
modelo, que no va en Git (`models/`):

```text
models/vad/silero_vad.onnx      unos 2,2 MB (model_path de config/voice_detection.json)
```

Descárgalo del repositorio oficial de Silero VAD, desde la raíz del proyecto:

```powershell
New-Item -ItemType Directory -Force "models\vad" | Out-Null
curl.exe -L -o "models\vad\silero_vad.onnx" "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx"
```

Licencia: **MIT** (Silero Team, `github.com/snakers4/silero-vad`, archivo
`LICENSE` de ese repositorio), compatible con la GPL-3.0-or-later del proyecto.
Si falta el modelo, todo lo que transcribe con Whisper (GUION,
STUDIO SOLO VIDEO y EXPORTAR SRT · TRANSCRIBIR, TRADUCTOR) se para antes de
empezar con un error que dice qué falta y remite a este apartado: nunca sigue
sin detector. STUDIO SRT + VIDEO no lo necesita (no transcribe).

### Alineador de palabras (wav2vec2)

Silero dice dónde hay voz, pero no qué palabra es. Para que cada palabra salga
cuando se dice, el programa compara sus letras con lo que oye un modelo de voz
en español, **wav2vec2 XLSR-53** convertido a ONNX. Usa `onnxruntime` y `numpy`,
ya instalados; solo hace falta el modelo, que no va en Git (`models/`):

```text
models/alignment/wav2vec2-xlsr-53-es/model.onnx     unos 632 MB
models/alignment/wav2vec2-xlsr-53-es/vocab.json     380 bytes
```

Descárgalos desde la raíz del proyecto (siempre la misma versión):

```powershell
New-Item -ItemType Directory -Force "models\alignment\wav2vec2-xlsr-53-es" | Out-Null
$u = "https://huggingface.co/subiclip/wav2vec2-xlsr-53-es-onnx/resolve/367f244bdd8d4f125d660510adb04798fba8c42a"
curl.exe -L -o "models\alignment\wav2vec2-xlsr-53-es\model.onnx" "$u/model.onnx"
curl.exe -L -o "models\alignment\wav2vec2-xlsr-53-es\vocab.json" "$u/vocab.json"
Get-FileHash "models\alignment\wav2vec2-xlsr-53-es\model.onnx"
```

El SHA-256 de `model.onnx` tiene que ser
`67503BE8FAFC9378862982803EB296A106C296002F26B2AFE5925C7528AB2AA1`.

Licencia: **Apache 2.0**, compatible con la GPL-3.0-or-later del proyecto.
Modelo de Jonatas Grosman (`jonatasgrosman/wav2vec2-large-xlsr-53-spanish`) sobre
XLSR-53 de Meta AI; conversión a ONNX de Subiclip. Trabaja en el procesador, no
en la tarjeta gráfica. Como con Silero, si falta, lo que transcribe en español se
para antes de empezar con un error que remite a este apartado. Un idioma sin
modelo en `config/word_alignment.json` (el inglés de los vídeos del TRADUCTOR)
no lo necesita: sus tiempos se ajustan solo con Silero.

---

## 8. Entorno de referencia validado en Windows (Triton)

El entorno de Windows validado usa `triton-windows` para evitar los avisos de
Whisper sobre el fallback de Triton cuando PyTorch con CUDA ya funciona.

Instala el paquete de Triton para Windows compatible con:

```powershell
python -m pip install -U "triton-windows>=3.7,<3.8"
```

Entorno de referencia validado:

```text
Python: 3.13.12
PyTorch: 2.12.0.dev20260408+cu128
Runtime CUDA de PyTorch: 12.8
CUDA disponible: True
GPU: NVIDIA GeForce RTX 5070 Laptop GPU
triton-windows: 3.7.1.post27
Versión de Triton importada: 3.7.1
```

En este entorno validado, instalar `triton-windows` quitó los avisos de
Whisper sobre el fallo al lanzar el kernel de Triton y su fallback a las
implementaciones más lentas de mediana y DTW.

Triton compila esos kernels la primera vez y los guarda en una caché. El
programa le da a Whisper la carpeta `models/whisper/_cache/triton`, dentro del
proyecto (clave `triton_cache_dir` de `config/whisper.json`), para que no
escriba en la carpeta de usuario (`~/.triton/cache`). Si ya tienes esa carpeta
de usuario de ejecuciones anteriores, el programa no la usa: puedes borrarla.

Mientras Whisper trabaja en la GPU, CUDA también compila algún kernel y lo
guarda en su propia caché. El programa le da la carpeta
`models/whisper/_cache/cuda` (clave `cuda_cache_dir` de `config/whisper.json`)
y la crea antes de lanzar Whisper, porque CUDA no la crea; sin ella, CUDA la
guardaría en `%APPDATA%\NVIDIA\ComputeCache`. Esa carpeta de `%APPDATA%` la
comparten otros programas que usan la GPU, así que no conviene borrarla.

No fue necesaria una instalación completa del CUDA Toolkit porque PyTorch ya
traía un runtime de CUDA funcional en este entorno.

Estas versiones describen el entorno de referencia validado en Windows. No
son un requisito universal del proyecto.

---

## 9. Assets del proyecto

AI Visual Composer usa los assets locales del proyecto bajo:

```text
assets/
```

Con el proyecto solo vienen las fuentes Anton, Oswald, Poppins SemiBold, Montserrat Medium y Black y
Playfair Display SemiBold Italic (SIL OFL; sus licencias, en
`assets/licenses/`). La
música, los overlays, los efectos visuales y las fuentes Gotham Narrow Bold
y Uni Sans Heavy no se reparten: cada persona pone los suyos. Qué va en cada
carpeta, de dónde sacarlo y su licencia: [assets/README.md](../assets/README.md).

Si falta `Gotham Narrow Bold.otf` o `Uni Sans Heavy.otf`, los subtítulos
usan su fuente de reserva, Anton (declarada en `config/fonts.json`), y la
terminal avisa una vez por fuente; para usar la original, pon su archivo en
`assets/fonts/`.

Los assets locales quedan fuera de Git: la música, los overlays, los
efectos visuales, las dos fuentes de arriba y `assets/videos/intro_outro/`.

---

## 10. Configuración

La configuración del sistema se mantiene bajo:

```text
config/
```

Incluye el comportamiento guiado por perfiles y la configuración de cada
herramienta.

Familias de perfiles relevantes:

```text
config/profiles/guion/
config/profiles/studio/
```

Dentro de cada componente y formato, los perfiles de subtítulos se descubren
de forma genérica por familia (una carpeta por familia, por ejemplo
`estandar/` o `design/`); el código no tiene registrada de antemano una
lista cerrada de familias. El detalle de las familias y los perfiles está en
[SUBTITLES.md](SUBTITLES.md).

La configuración debe seguir siendo portable.

No introduzcas rutas absolutas personales en la configuración compartida.

Por ejemplo, evita una configuración pública como:

```text
C:\Users\USUARIO_PERSONAL\Desktop\...
```

La información específica de cada máquina debe quedar privada o fuera del
repositorio público.

---

## 11. Entradas y salidas locales

AI Visual Composer lee el guion de este archivo:

```text
input/guion.txt
```

Forma parte de la estructura pública del proyecto y está incluido al clonar o
descargar el repositorio, vacío a propósito: el usuario escribe en él al preparar
una generación local.

Para que tus cambios en él no salgan en `git status` ni en los commits, ejecuta
`git update-index --skip-worktree input/guion.txt`; para deshacerlo, usa
`git update-index --no-skip-worktree input/guion.txt`.

Los proyectos generados se guardan bajo:

```text
output/
```

El resultado generado en tiempo de ejecución queda fuera del repositorio
público.

No confundas `input/` y `output/`, que son estado local de usuario y
resultado que se puede regenerar o borrar, con la configuración versionada
del proyecto.

---

## 12. Estado privado de desarrollo

El estado privado de desarrollo y de los agentes de IA (`AGENT_AI/`,
`CODEX/`, `.agents/`, `.codex/`) se queda fuera del repositorio público; sus
reglas están en [AGENTS.md](../AGENTS.md).

---

## 13. Entorno y secretos

Los archivos de entorno locales quedan excluidos de Git:

```text
.env
.env.*
```

Se puede versionar una plantilla de ejemplo como:

```text
.env.example
```

Nunca subas al repositorio:

- contraseñas;
- claves de API;
- tokens de acceso;
- credenciales privadas;
- secretos específicos de una máquina.

Aunque AI Visual Composer está pensado sobre todo para ejecución local, la
higiene del repositorio debe seguir protegiendo las credenciales y el estado
privado de cada máquina.

---

## 14. Comprobación inicial

Tras instalar los componentes necesarios, comprueba el proyecto de Python
antes de hacer pruebas de generación reales, que son costosas.

### Compilación de Python

Ejecuta:

```powershell
python -m compileall app tests
```

El comando debe terminar sin errores de compilación.

### Tests automáticos

Ejecuta:

```powershell
python -m pytest
```

El número de tests puede cambiar con el proyecto.

Lo importante es que la suite actual termine sin fallos.

### Comprobación del diff de Git

En un checkout de desarrollo:

```powershell
git diff --check
```

Esto comprueba el diff actual en busca de errores de espacios en blanco.

No valida el comportamiento en tiempo de ejecución.

---

## 15. Verificación de los runtimes externos

Antes de la primera generación completa, comprueba cada runtime externo por
separado.

### Ollama

```powershell
ollama list
```

Confirma que el modelo de lenguaje configurado está disponible.

### FFmpeg

```powershell
ffmpeg -version
ffprobe -version
```

### Whisper

```powershell
whisper --help
```

Hecho esto, vuelve a la raíz del proyecto antes de arrancar AI Visual
Composer.

---

## 16. Primera ejecución real

Que las dependencias se importen sin error no demuestra por sí solo que la
instalación esté completa.

Tras la instalación, haz una ejecución real controlada con AI Visual
Composer.

Esa ejecución debe confirmar las partes del sistema que necesite la ruta
elegida.

Según el flujo, puede incluir:

```text
Guion
   ↓
VoiceBuilder con Piper ONNX
   ↓
Whisper / tiempos de subtítulos
   ↓
Storyboard (corte en escenas)
   ↓
Tus fotos
   ↓
FFmpeg
   ↓
Resultado final
```

No todos los modos de ejecución usan todas las etapas.

Si una etapa externa real no se ha ejecutado todavía, no la consideres
comprobada solo porque las comprobaciones estáticas o los tests automáticos
pasen.

---

## 17. Arranque normal

Una vez completadas la instalación y la comprobación inicial, el uso diario
no repite este procedimiento: el orden de arranque y los comandos están en
[START.md](START.md).

---

## 18. Lista de comprobación de la instalación

Antes de considerar lista la instalación local:

```text
[ ] Entorno de Python compatible disponible
[ ] Entorno virtual creado
[ ] requirements.txt instalado
[ ] FFmpeg disponible
[ ] FFprobe disponible
[ ] Ollama instalado, si usas el TRADUCTOR
[ ] Modelo de Ollama configurado disponible, si usas el TRADUCTOR
[ ] Recursos de voz de Piper provistos en models/audio/piper/
[ ] Entorno y pesos de Chatterbox en models/tts/, si usas esa voz
[ ] Modelo de Whisper en models/whisper/weights/ (o se descarga ahí solo)
[ ] Whisper disponible
[ ] Modelo de Silero VAD en models/vad/silero_vad.onnx
[ ] Modelo wav2vec2 en models/alignment/wav2vec2-xlsr-53-es/ (model.onnx y vocab.json)
[ ] Assets propios en su sitio, si los usas (música, overlays; ver assets/README.md)
[ ] Configuración del proyecto revisada
[ ] La compilación de Python pasa
[ ] Los tests automáticos pasan
[ ] Los runtimes externos arrancan correctamente
[ ] Ejecución real controlada completada
```

---

## Instalación completa

Una vez instalado y comprobado el entorno, usa [START.md](START.md) para el
uso normal.

Mantén fuera del repositorio público los runtimes externos, los modelos
descargados, el resultado generado, los secretos, las rutas personales y el
estado privado de desarrollo.

---

Copyright © 2026 Juan Bautista Galisteo Marqués.

AI Visual Composer es obra de Juan Bautista Galisteo Marqués, que lo creó y
lo mantiene.
