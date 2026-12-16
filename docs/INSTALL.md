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

- VRAM de GPU para la generación local de imagen e I2V;
- RAM del sistema;
- espacio en disco para los modelos de IA;
- espacio en disco para el contenido audiovisual generado.

Los requisitos de hardware reales dependen de los modelos y los perfiles de
generación que se usen.

---

## 2. Componentes necesarios

AI Visual Composer se apoya en los siguientes componentes externos principales:

```text
Python
FFmpeg
Ollama
ComfyUI
Piper ONNX
Chatterbox Multilingual (opcional, con su propio entorno de Python)
Kokoro (opcional, con su propio entorno de Python)
OpenAI Whisper
Modelos Flux
Modelos Wan I2V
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
- `Pillow`: métricas de fuente para el renderizado de subtítulos;
- `nudenet==3.4.2` y `onnxruntime==1.30.0`: control de calidad de imagen
  (filtro de desnudos); `onnxruntime` es también el runtime ONNX que necesita
  Piper;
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
tienen que coincidir. El guion puede usar otro modelo (`script.model`): también
tiene que estar instalado. Qué significa cada clave de `config/ai.json`:
[ARCHITECTURE.md §19](ARCHITECTURE.md#19-perfiles-y-configuración).

Con `keep_alive` a `0` (el valor del proyecto), Ollama descarga el modelo de la
GPU en cuanto responde, para que Whisper y ComfyUI la tengan entera.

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

## 6. ComfyUI

AI Visual Composer usa ComfyUI como runtime local de generación para:

```text
Generación de imagen
Generación de vídeo I2V
```

ComfyUI se mantiene como runtime externo local y no forma parte del
repositorio público.

La estructura local esperada del proyecto es:

```text
AI Visual Composer/
│
├── app/
├── config/
├── assets/
├── main.py
│
└── ComfyUI/
```

La carpeta `ComfyUI/` está excluida de Git.

Instala y configura ComfyUI aparte, dentro del entorno local del proyecto.

El comando normal de arranque en Windows con NVIDIA es:

```powershell
cd ComfyUI
.\run_nvidia_gpu.bat
```

El endpoint local esperado es:

```text
http://127.0.0.1:8188
```

Comprueba que ComfyUI arranca correctamente antes de intentar una generación
real de imagen o de I2V.

---

## 7. Generación de imagen con Flux

AI Visual Composer usa Flux a través de ComfyUI para la generación local de
imagen. El workflow configurado está en `config/comfyui_flux_workflow_api.json`.

Los modelos Flux necesarios deben instalarse en las carpetas de modelos
locales de ComfyUI que correspondan.

Responsabilidades típicas de los modelos:

```text
Modelo Flux
Codificador de texto
VAE
```

Los archivos de modelo quedan excluidos del repositorio público por su
tamaño y por sus condiciones de distribución externa.

Extensiones habituales de estos archivos:

```text
*.safetensors
*.ckpt
*.pt
*.pth
```

No subas archivos de modelo locales al repositorio público.

La configuración de AI Visual Composer y la instalación real de ComfyUI
deben apuntar a archivos de modelo compatibles entre sí.

### LoRA de la calidad de imagen «Rápida»

La CALIDAD DE IMAGEN «2. Rápida» usa la LoRA
[FLUX.1-Turbo-Alpha](https://huggingface.co/alimama-creative/FLUX.1-Turbo-Alpha)
(694 MB, misma licencia que Flux dev) sobre el Flux de siempre, con 8 pasos.
Descárgala en:

```text
ComfyUI/ComfyUI/models/loras/FLUX.1-Turbo-Alpha.safetensors
```

Sin ella, «Normal» funciona igual y «Rápida» se para con un error CONFIG antes
de generar la primera imagen. El archivo y la carpeta se cambian en
`image_quality` de `config/comfyui.json`
([ARCHITECTURE.md, apartado 19](ARCHITECTURE.md#19-perfiles-y-configuración)).

### Flux Kontext (PROTAGONISTA)

Toda opción de PROTAGONISTA menos «1. Escena según el guion» genera las escenas del protagonista con **Flux Kontext
dev**, en GGUF Q4_K_M, a partir de un retrato de referencia. Usa los mismos
codificadores de texto y VAE que Flux, y sus nodos de Kontext vienen con
ComfyUI. Hacen falta tres piezas más:

| Pieza | De dónde | Dónde va |
|---|---|---|
| `flux1-kontext-dev-Q4_K_M.gguf` (6,93 GB; sha256 `ebd4e92c44c47f104ad64e4353692f37addf06eb99420c9b459334d871c8b750`) | [QuantStack/FLUX.1-Kontext-dev-GGUF](https://huggingface.co/QuantStack/FLUX.1-Kontext-dev-GGUF) | `ComfyUI/ComfyUI/models/unet/` |
| Nodo [ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) (Apache-2.0; probado en el commit `6ea2651`) | `git clone` | `ComfyUI/ComfyUI/custom_nodes/ComfyUI-GGUF/` |
| Paquete `gguf` (0.19.0) | `python_embeded\python.exe -m pip install --no-deps gguf==0.19.0` | el Python de ComfyUI |

Después de instalar el nodo, reinicia ComfyUI. El modelo tiene la misma licencia
que Flux dev (FLUX.1 [dev] Non-Commercial License). Sin el modelo, «PROTAGONISTA:
1. Escena según el guion» funciona igual y las demás se paran con un error CONFIG antes de empezar; sin el
nodo, ComfyUI rechaza el workflow al generar la primera escena del protagonista.
El modelo, sus pasos y su guía se cambian en `config/protagonist.json`
([ARCHITECTURE.md, apartado 16](ARCHITECTURE.md#16-imágenes)).

### Control de calidad de imagen (NudeNet)

El control de calidad de las imágenes generadas incluye siempre un filtro de
desnudos (NudeNet), con independencia del perfil. Espera el modelo ONNX en:

```text
models/visual_safety/nudenet-320n.onnx
```

---

## 8. Wan I2V

AI Visual Composer usa Wan a través de ComfyUI para la generación de vídeo
Imagen-a-Vídeo (I2V). El workflow configurado está en
`config/comfyui_wan22_ti2v_i2v_workflow_api.json`.

El workflow configurado se mantiene dentro de la configuración del proyecto.

El modelo externo correspondiente debe instalarse en local, en la carpeta de
modelos de ComfyUI que corresponda.

Los archivos del modelo Wan no se guardan en el repositorio público.

Antes de ejecutar un flujo completo de Vídeo, comprueba que:

```text
ComfyUI arranca correctamente
El modelo Wan está disponible
Los nodos necesarios están disponibles
El workflow configurado se carga correctamente
La generación I2V se puede ejecutar
```

Wan tampoco tiene tiempo límite de respuesta en AI Visual Composer.

---

## 9. Workflows de ComfyUI

AI Visual Composer se comunica con ComfyUI a través de workflows de API
configurados.

La configuración relevante de los workflows se mantiene bajo:

```text
config/
```

Los workflows definen el grafo de generación que espera la aplicación.

No modifiques identificadores de nodo, referencias de modelo ni la estructura
del grafo sin entender cómo AI Visual Composer traduce sus parámetros en
tiempo de ejecución a ese workflow.

Que un workflow se abra correctamente en ComfyUI no demuestra por sí solo que
la integración con la aplicación siga siendo compatible.

La integración real debe comprobarse a través de AI Visual Composer.

---

## 10. Voz: Piper ONNX, Chatterbox y Kokoro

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
nada en la carpeta de usuario ni en el registro de Windows. Kokoro (más abajo)
usa la misma carpeta.

```text
models/tts/
  _tools/uv/uv.exe          uv 0.13.9 (binario suelto), para montar los entornos
  _python/                  Python de los entornos de voz (lo instala uv):
                            3.11 para Chatterbox y 3.12 para Kokoro
  _cache/uv/                caché de uv; los paquetes de cada entorno son enlaces
                            duros a ella, así que no ocupan dos veces y el próximo
                            entorno de voz reutiliza torch sin descargarlo
  _cache/huggingface/, …    cachés del proceso de la voz (sin descargas)
  _cache/cuda/              caché de CUDA del proceso de la voz (sus archivos
                            temporales van a tmp/tts/, también en el proyecto)
  chatterbox/env/           entorno de Chatterbox (Python 3.11.18)
  chatterbox/weights/       pesos del modelo
  kokoro/env/               entorno de Kokoro (Python 3.12.16)
  kokoro/weights/           pesos de Kokoro y sus dos voces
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

Para quitarlo, borra `models\tts\chatterbox\`; para quitar todas las voces con
entorno propio, `models\tts\` entera (en `_python\` hay un enlace de carpeta
que uv crea para cada versión, 3.11 y 3.12; el Explorador de Windows lo borra
como enlace).

### Kokoro (opcional)

Las voces «Kokoro Alex (rápida, GPU)» y «Kokoro Dora (rápida, GPU)» del menú VOZ usan Kokoro 0.9.4
(hexgrad, licencia Apache-2.0). Como Chatterbox, necesita su propio Python
(3.12) con torch: no se instala en el entorno del proyecto. Si eliges una de
sus voces sin montarlo, el programa para con un error CONFIG que nombra la ruta
que falta.

Requisitos: GPU NVIDIA con 1,5 GB libres de VRAM (o solo el procesador, con
`runtime.device` `cpu` en su documento de voz), unos 8 GB de disco (el entorno
en la caché de uv, casi todo torch para Python 3.12, y 0,3 GB de pesos) y
conexión a internet solo durante la instalación.

Pasos, en PowerShell desde la raíz del proyecto:

1. Si no lo hiciste para Chatterbox, descarga uv (paso 1 de Chatterbox).
2. Prepara las mismas variables que para Chatterbox (paso 2).
3. Instala Python 3.12.16, crea el entorno e instala la lista exacta de
   paquetes (`tools/voice_env/kokoro.txt`), sin resolver dependencias:

   ```powershell
   & $uv python install 3.12.16 --no-bin --no-registry
   & $uv venv --python 3.12.16 "$T\kokoro\env"
   & $uv pip install --python "$T\kokoro\env\Scripts\python.exe" --no-deps --index-strategy unsafe-best-match -r tools\voice_env\kokoro.txt
   ```

4. Descarga los pesos (`hexgrad/Kokoro-82M`, la revisión probada) y las dos
   voces en `models\tts\kokoro\weights\`:

   ```powershell
   & "$T\kokoro\env\Scripts\python.exe" -c "from huggingface_hub import snapshot_download; snapshot_download('hexgrad/Kokoro-82M', revision='f3ff3571791e39611d31c381e3a41a3af07b4987', allow_patterns=['config.json', 'kokoro-v1_0.pth', 'voices/em_alex.pt', 'voices/ef_dora.pt'], local_dir=r'models\tts\kokoro\weights')"
   ```

5. Comprueba que el entorno ve la GPU (debe decir `2.8.0+cu128 True`):

   ```powershell
   & "$T\kokoro\env\Scripts\python.exe" -I -c "import torch; print(torch.__version__, torch.cuda.is_available())"
   ```

Las rutas están en `config/voice_configs/kokoro_alex.json` y `kokoro_dora.json`
(`backend_options.runtime`, `model` y `voice`). Cómo funciona y sus ajustes:
[VOICEOVER.md, apartado 8](VOICEOVER.md#8-kokoro). Para quitarlo, borra
`models\tts\kokoro\`.

---

## 11. OpenAI Whisper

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
[ARCHITECTURE.md §19](ARCHITECTURE.md#19-perfiles-y-configuración).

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
  _cache/triton/        caché de Triton (triton_cache_dir, apartado 12)
  _cache/cuda/          caché de CUDA (cuda_cache_dir, apartado 12)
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
Si falta el modelo, todo lo que transcribe con Whisper (GUION, IMAGEN, VIDEO,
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

## 12. Entorno de referencia validado en Windows (Triton)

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

## 13. Assets del proyecto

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

## 14. Configuración

La configuración del sistema se mantiene bajo:

```text
config/
```

Incluye el comportamiento guiado por perfiles y la configuración de
generación.

Familias de perfiles relevantes:

```text
config/profiles/guion/
config/profiles/imagen/
config/profiles/video/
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

## 15. Entradas y salidas locales

AI Visual Composer incluye cuatro archivos de entrada vacíos en tiempo de
ejecución:

```text
input/guion.txt
input/tema.txt
input/guion_imagen.txt
input/guion_video.txt
```

Estos archivos forman parte de la estructura pública del proyecto y están
incluidos al clonar o descargar el repositorio.

Están vacíos a propósito. El usuario escribe en ellos al preparar una
generación local.

Para que tus cambios locales en ellos no salgan en `git status` ni en los
commits, ejecuta `git update-index --skip-worktree input/guion.txt
input/guion_imagen.txt input/guion_video.txt input/tema.txt`; para deshacerlo,
usa `git update-index --no-skip-worktree` con los mismos archivos.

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

## 16. Estado privado de desarrollo

El estado privado de desarrollo y de los agentes de IA (`AGENT_AI/`,
`CODEX/`, `.agents/`, `.codex/`) se queda fuera del repositorio público; sus
reglas están en [AGENTS.md](../AGENTS.md).

---

## 17. Entorno y secretos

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

## 18. Comprobación inicial

Tras instalar los componentes necesarios, comprueba el proyecto de Python
antes de hacer pruebas de generación reales, que son costosas.

### Compilación de Python

Ejecuta:

```powershell
python -m compileall app tests certification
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

## 19. Verificación de los runtimes externos

Antes de la primera generación completa, comprueba cada runtime externo por
separado.

### Ollama

```powershell
ollama list
```

Confirma que el modelo de lenguaje configurado está disponible.

### ComfyUI

Arranca:

```powershell
cd ComfyUI
.\run_nvidia_gpu.bat
```

Confirma que el servidor local está disponible en:

```text
http://127.0.0.1:8188
```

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

## 20. Primera ejecución real

Que las dependencias se importen sin error no demuestra por sí solo que la
instalación esté completa.

Tras la instalación, haz una ejecución real controlada con AI Visual
Composer.

Esa ejecución debe confirmar las partes del sistema que necesite la ruta
elegida.

Según el flujo, puede incluir:

```text
Ollama
   ↓
Procesado del guion
   ↓
VoiceBuilder con Piper ONNX
   ↓
Whisper / tiempos de subtítulos
   ↓
Storyboard
   ↓
ComfyUI
   ↓
Flux
   ↓
Wan I2V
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

## 21. Arranque normal

Una vez completadas la instalación y la comprobación inicial, el uso diario
no repite este procedimiento: el orden de arranque y los comandos están en
[START.md](START.md).

---

## 22. Lista de comprobación de la instalación

Antes de considerar lista la instalación local:

```text
[ ] Entorno de Python compatible disponible
[ ] Entorno virtual creado
[ ] requirements.txt instalado
[ ] FFmpeg disponible
[ ] FFprobe disponible
[ ] Ollama instalado
[ ] Modelo de Ollama configurado disponible
[ ] ComfyUI instalado en local
[ ] Requisitos de Flux disponibles en ComfyUI
[ ] Requisitos de Wan I2V disponibles en ComfyUI
[ ] Workflows de ComfyUI necesarios compatibles
[ ] Recursos de voz de Piper provistos en models/audio/piper/
[ ] Entorno y pesos de Chatterbox en models/tts/, si usas esa voz
[ ] Entorno y pesos de Kokoro en models/tts/, si usas sus voces
[ ] Modelo de NudeNet provisto en models/visual_safety/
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
