# AGENTS.md — Reglas comunes para agentes de IA

Válido para cualquier agente (Claude Code, Codex u otros). Aquí solo hay
reglas permanentes y comunes. El estado de trabajo no va aquí: ver §7.

**Idioma:** todos los agentes responden siempre en español (chat, informes, bitácoras
y resúmenes).

**Idioma del código y de la terminal:** el código (nombres de funciones, clases,
variables…) va en inglés. Todo lo que ve el usuario en la terminal va en español.
Excepción: los miembros de enum cuyo valor es un dato (carpeta o texto de menú), que
se quedan como el dato.

Cada agente tiene además sus reglas propias, que no repiten lo común:

- Si eres Claude, tus reglas propias están en `AGENT_AI/CLAUDE/AGENT.md`.
- Si eres Codex, lee `AGENT_AI/CODEX/AGENT.md` al empezar.

## 1. Protección del producto

Sin autorización expresa en la tarea, no modifiques código, arquitectura,
comportamiento en ejecución, configuración, perfiles, tests, workflows ni prompts,
y no hagas commit, push, pull, merge, reset ni tags.

Si una tarea autoriza cambios, mantenlos mínimos y dentro de lo pedido, y lista
cada archivo modificado.

## 2. Arquitectura guiada por datos (no negociable)

- El código implementa capacidades genéricas; la configuración declara entidades,
  familias, perfiles, variantes y valores.
- La estructura es el contexto:
  `config/profiles/<componente>/<formato>/[<familia>/]<perfil>.json`.
  Se descubre dinámicamente donde la arquitectura lo permite; Python no registra
  de antemano nombres de familias o perfiles futuros.
- Los IDs técnicos (`profile_id` y equivalentes) son identidad opaca: no se analizan
  (prefijos, sufijos, `split`, regex) para deducir comportamiento ni se construyen
  concatenando nombres.
- `display_name` y las etiquetas de terminal o menú son solo presentación; nunca
  deciden identidad, enrutado, resolución, carga ni comportamiento.
- Un perfil o familia nuevo que use capacidades existentes no requiere tocar Python.
- Una capacidad nueva se implementa de forma genérica y configurable,
  nunca como `if perfil == X`.
- Flujo correcto: estructura/configuración → descubrimiento → identidad técnica →
  validación → capacidades → ejecución.
- Componentes fijos: GUION, IMAGEN, VIDEO, STUDIO.
- `OperationalProfileKey(component, format, profile_id)` y
  `SubtitleProfileKey(component, format, profile_id, family)` son dominios
  separados; no se fusionan.
- Fixtures de test con nombres técnicos (`test_family`, `dummy_profile`), nunca
  nombres que parezcan de producto.
- El acoplamiento nominal heredado se mantiene solo donde esté documentado como
  compatibilidad; no se copia ni se extiende.
- Al tocar identidad, descubrimiento, selectores, cargadores, registros, enrutado
  o integración en ejecución, comprueba que se cumple esta sección y avisa de
  cualquier incumplimiento que encuentres.

## 3. Validación proporcional

- Cambio acotado: tests focales del ámbito + `compileall` del ámbito +
  `git diff --check` (+ validar JSON si se tocó JSON).
- Suite global (`python -m pytest tests -q`) solo al cerrar una fase, ante impacto
  transversal demostrado o si el propietario la pide; una sola vez, con la salida y
  el código de salida capturados en esa misma ejecución.
- No repetir suites por salida truncada, para obtener otro formato o para recuperar
  el código de salida.

## 4. Documentación de cierre

- **Bitácora** (`AGENT_AI/<AGENTE>/BITACORA.md`): entrada de ≤ 15 líneas solo si la
  tarea produjo cambios, hallazgos o decisiones. Solo se añade al final; nunca se
  borra ni se reescribe.
- **Estado** (`AGENT_AI/ESTADO.md`): se actualiza al cerrar cada tarea con cambios
  (rama, línea activa, último resultado, decisiones pendientes, siguiente paso).
- **Puente** (`AGENT_AI/<AGENTE>/PUENTE.md`): solo cuando el propietario lo pida o
  al cerrar un lote. Se regenera desde cero.
- **Informes**: un resultado largo va a `AGENT_AI/<AGENTE>/REPORTS/` o al documento
  vivo de su línea en `AGENT_AI/TRABAJO/`; las demás piezas lo enlazan, no lo copian.
- Las preguntas triviales no requieren cierre.
- Si el prompt del propietario indica otra cosa, prevalece el propietario.

## 5. Publicación y privacidad

- Licencia **GPL-3.0-or-later** (`LICENSE`, texto oficial sin tocar). Autor: Juan Bautista Galisteo
  Marqués (@juangalisteo).

`AGENT_AI/` es privado y está fuera de Git. No se publica ni se incluye en releases.
Si detectas un archivo de `AGENT_AI/` versionado, avísalo sin alterar Git.

## 6. Estructura de `AGENT_AI/`

```text
AGENT_AI/
  ESTADO.md            estado común y siguiente paso
  TRABAJO/             documentos vivos de cada línea de trabajo (comunes)
  <AGENTE>/            CLAUDE, CODEX…: misma estructura en todos
    AGENT.md           reglas propias del agente
    BITACORA.md        historia del agente
    PUENTE.md          resultado para el propietario u otro asistente
    REPORTS/           informes del agente
```

## 7. Dónde está el estado

- Estado actual y siguiente paso: `AGENT_AI/ESTADO.md` (léelo al empezar).
- Líneas de trabajo: `AGENT_AI/TRABAJO/<linea>.md`.
- Historia: `AGENT_AI/<AGENTE>/BITACORA.md` (buscar, no leer entera).
- Cómo redactar prompts: `PROMPTS.md` (en el disco del propietario, fuera de Git).

## 8. Comportamientos intencionados (no cambiar sin preguntar)

Parecen mejorables, pero son así a propósito. No se cambian ni se proponen como
mejora sin preguntar antes al propietario.

- **Ollama y WAN no tienen tiempo límite (timeout).** Con límites como 180 s se
  cortaban generaciones válidas y daba fallos. No añadas timeouts a esas llamadas.
- **STUDIO, SRT + VIDEO usa siempre el SRT tal cual (ORIGINAL, sin Whisper).** Si
  SOLO VIDEO transcribe mal una palabra, el propietario corrige el SRT y usa
  SRT + VIDEO. No es una opción que haya que ofrecer ni "mejorar" (decisión P1 de
  `AGENT_AI/TRABAJO/TERMINADO/FASE_K/LIMPIEZA.md` §3.1).

## 9. Flujo de trabajo con Git

- Cada lote va en su propia rama, `g<n>-<tema>` (minúsculas y guiones; p. ej. `g2-licencia`),
  creada desde `main` al día (`git switch main`, `git pull --ff-only`, `git switch -c <rama>`).
- El ejecutor hace los cambios, las comprobaciones y los commits, sube la rama
  (`git push -u origin <rama>`) y da en su resumen el enlace
  `https://github.com/juangalisteo/ai-visual-composer/compare/main...<rama>?expand=1`.
- El propietario abre el Pull Request, espera las pruebas en verde y el visto bueno del asesor,
  y une con «Create a merge commit».
- Nunca push directo a `main` ni push forzado.
- `main` está protegida en GitHub: solo se cambia por Pull Request con las pruebas en verde;
  GitHub rechaza el push directo y el forzado.

## 10. Regla de la carpeta

- Todo lo que crea el trabajo en el proyecto queda dentro de la carpeta del proyecto: nada en la
  raíz del disco, ni en la carpeta de usuario (`.cache`, `.local`, `AppData`…), ni en el registro
  de Windows (nada de variables de entorno permanentes con `setx` ni en el sistema). Si algo no
  se puede hacer dentro, se para y se pregunta.
- Scripts y temporales de cada lote, en `tmp\<lote>\` (con `TEMP` y `TMP` ahí); se borra al terminar.
- Rutas siempre entre comillas: la carpeta del proyecto tiene espacios.
- **Whisper** lee y descarga sus modelos en `models/whisper/weights/` (`model_dir` de `config/whisper.json`,
  que el programa le pasa siempre como `--model_dir`), nunca en `~/.cache/whisper`.
- **pre-commit** guarda sus entornos, sus clones y sus parches en `.cache/` de la raíz (Git la
  ignora), nunca en `~/.cache/pre-commit`. Para eso necesita, solo en el entorno de la orden:
  `PRE_COMMIT_HOME` (pre-commit), `VIRTUALENV_OVERRIDE_APP_DATA` (virtualenv, que crea los
  entornos), `PIP_CACHE_DIR` (pip, que instala los ganchos) y `TEMP`/`TMP`.
- **En cada `git commit` las pone el gancho**: `.git/hooks/pre-commit` (no va en Git) lleva, justo
  después de la línea `# ID: …`, este bloque. `pre-commit install` regenera el gancho y lo quita:
  después de instalarlo, se vuelve a añadir. Comprobación: `grep -c PRE_COMMIT_HOME .git/hooks/pre-commit`
  da 1 o más.

  ```sh
  PROJECT_ROOT="$(git rev-parse --show-toplevel)"
  export PRE_COMMIT_HOME="$PROJECT_ROOT/.cache/pre-commit"
  export VIRTUALENV_OVERRIDE_APP_DATA="$PROJECT_ROOT/.cache/virtualenv"
  export PIP_CACHE_DIR="$PROJECT_ROOT/.cache/pip"
  export TEMP="$PROJECT_ROOT/.cache/tmp" TMP="$PROJECT_ROOT/.cache/tmp"
  mkdir -p "$TEMP"
  ```

- **A mano** (`pre-commit run`, `pre-commit install`…), desde la raíz del proyecto:
  - Git Bash (`pwd -W` da la ruta de Windows, `C:/…`, que entiende Python):

    ```sh
    R="$(pwd -W)"; mkdir -p "$R/.cache/tmp"; PRE_COMMIT_HOME="$R/.cache/pre-commit" VIRTUALENV_OVERRIDE_APP_DATA="$R/.cache/virtualenv" PIP_CACHE_DIR="$R/.cache/pip" TEMP="$R/.cache/tmp" TMP="$R/.cache/tmp" python -m pre_commit run --all-files
    ```

  - PowerShell (`$env:` vale solo para esa ventana; nunca `setx`):

    ```powershell
    $r = (Get-Location).Path; New-Item -ItemType Directory -Force "$r\.cache\tmp" | Out-Null; $env:PRE_COMMIT_HOME = "$r\.cache\pre-commit"; $env:VIRTUALENV_OVERRIDE_APP_DATA = "$r\.cache\virtualenv"; $env:PIP_CACHE_DIR = "$r\.cache\pip"; $env:TEMP = "$r\.cache\tmp"; $env:TMP = "$r\.cache\tmp"; python -m pre_commit run --all-files
    ```

- Antes de cada `git commit`, `git status --short` sin cambios sin preparar: si los hay, pre-commit
  los aparta en un parche (desde este apartado, dentro de `.cache/pre-commit`).
