<p align="center"><img src="docs/banner.es.svg" alt="AI Visual Composer · Del guion al vídeo, con inteligencia artificial" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/versi%C3%B3n-3.1.0-2563EB?style=flat-square&labelColor=131C2E" alt="Versión 3.1.0">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2563EB?style=flat-square&labelColor=131C2E" alt="Windows 10 y 11">
  <img src="https://img.shields.io/badge/Python-3.13-2563EB?style=flat-square&labelColor=131C2E" alt="Python 3.13">
  <img src="https://img.shields.io/badge/licencia-GPL--3.0-2563EB?style=flat-square&labelColor=131C2E" alt="Licencia GPL-3.0">
  <a href="https://github.com/juangalisteo/ai-visual-composer/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/juangalisteo/ai-visual-composer/tests.yml?branch=main&label=pruebas&style=flat-square&labelColor=131C2E" alt="Estado de las pruebas"></a>
</p>

<p align="center">
  <b>Sistema de producción audiovisual asistido por inteligencia artificial, con arquitectura guiada por datos (código/configuración).</b>
</p>

---

## Índice

- [Qué hace](#qué-hace)
- [Formatos](#formatos)
- [Requisitos e instalación](#requisitos-e-instalación)
- [Uso](#uso)
- [Más documentación](#más-documentación)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Tecnologías](#tecnologías)
- [Diseño](#diseño)
- [Próximamente](#próximamente)
- [Uso responsable](#uso-responsable)
- [Autor](#autor)
- [Licencia](#licencia)

---

## Qué hace

A partir de un guion, un tema o una descripción visual, AI Visual Composer genera voz, subtítulos, imágenes o clips de vídeo y compone el vídeo final; también termina material propio ya grabado y dobla al español vídeos en inglés.

| Componente | Qué hace |
|---|---|
| **GUION** | Parte de un texto completo escrito por el usuario y lo convierte en un proyecto de Imagen o de Video. |
| **IMAGEN** | A partir de un tema o una idea, escribe el guion con IA y genera el vídeo con imágenes generadas. |
| **VIDEO** | Igual que IMAGEN, pero convierte cada imagen en un clip (imagen a vídeo) antes de componer el vídeo final. |
| **DISEÑO** | Dentro de GUION, genera una sola imagen o un solo clip a partir de una descripción visual directa, sin voz ni subtítulos. |
| **STUDIO** | Termina material propio ya grabado (vídeo, audio o SRT): transcribe, pinta subtítulos, cambia el audio, añade intro/outro, monta varios vídeos o exporta un SRT. |
| **TRADUCTOR** | Dobla al español un vídeo ajeno que habla en inglés: lo transcribe, traduce cada frase con IA en local y la lee con la voz elegida en su sitio, con subtítulos en español si los pides. Ver [START.md §8](docs/START.md#8-traductor). |

## Formatos

Dos formatos de salida: **vertical 9:16** (Reels, TikTok, YouTube Shorts) y **horizontal 16:9** (YouTube). Detalle completo en [ARCHITECTURE.md §4](docs/ARCHITECTURE.md#4-formatos).

En horizontal, los subtítulos llevan siempre el estilo por defecto del sistema, **AIVC | Modo Estándar**; en vertical se elige familia y estilo. Ver [SUBTITLES.md](docs/SUBTITLES.md).

## Requisitos e instalación

Windows 10 u 11, Python 3.13 y FFmpeg; además, según la ruta que uses, Ollama, ComfyUI (Flux y Wan), Piper (o Chatterbox y Kokoro, cada uno con su propio entorno) y Whisper en local. Guía completa, paso a paso: **[INSTALL.md](docs/INSTALL.md)**.

## Uso

Con el entorno instalado, se arranca con:

```bat
python main.py
```

Qué pregunta cada menú, qué archivo va en cada carpeta de `input/` y dónde sale el resultado: **[START.md](docs/START.md)**.

## Más documentación

- **[ARCHITECTURE.md](docs/ARCHITECTURE.md)** — cómo está construido por dentro.
- **[SUBTITLES.md](docs/SUBTITLES.md)** — familias y perfiles de subtítulos.
- **[VOICEOVER.md](docs/VOICEOVER.md)** — voces, ritmo y duración del guion generado.
- **[ROADMAP.md](docs/ROADMAP.md)** — estado actual y próximas etapas.

## Estructura del proyecto

```
AI_VISUAL_COMPOSER
├── app/              Código de la aplicación: menús, coordinadores, builders y servicios
├── assets/           Fuentes Anton, Oswald, Poppins, Montserrat y Playfair; la música y los overlays los pone cada persona
├── certification/    Comprobaciones de certificación real de imagen y vídeo
├── config/           Formatos, perfiles operacionales y de subtítulos, workflows de ComfyUI
├── docs/             Toda la documentación del proyecto
├── input/            Guion, tema y material de STUDIO y del TRADUCTOR que aporta el usuario
├── prompts/          Textos de los prompts de guion, storyboard, imagen y vídeo
├── tests/            Pruebas automáticas (pytest)
├── tools/            Utilidades de desarrollo
├── main.py           Punto de arranque del programa
└── requirements.txt  Dependencias de Python
```

Las reglas para los agentes de IA que colaboran en el desarrollo están en [AGENTS.md](AGENTS.md).

## Tecnologías

| | |
|---|---|
| **Python** | Lenguaje de la aplicación |
| **FFmpeg / FFprobe** | Procesado, inspección y composición final de audio y vídeo |
| **Ollama** | Modelo de lenguaje local: guion, storyboard, dirección cinematográfica y traducción |
| **ComfyUI** (Flux + Wan) | Generación de imágenes y de clips imagen a vídeo (I2V) |
| **Piper** | Síntesis de voz local |
| **Chatterbox Multilingual** (Resemble AI) | Voz local más natural, en la GPU; también lee con una voz clonada de una grabación (`assets/voces_clonadas/`). Licencia MIT; proyecto retirado (sin mantenimiento desde agosto de 2026); cada audio lleva una marca de agua inaudible (Perth). Ver [VOICEOVER.md §9](docs/VOICEOVER.md#9-licencias-de-las-voces) |
| **Kokoro** (hexgrad) | Voz local natural y ligera (Alex y Dora), en la GPU o en el procesador. Licencia Apache-2.0 (código y pesos). Ver [VOICEOVER.md §9](docs/VOICEOVER.md#9-licencias-de-las-voces) |
| **OpenAI Whisper** | Transcripción y ajuste temporal de subtítulos |

## Diseño

Fondo azul noche y un solo color de acento, el azul.

| Color | Código | Uso |
|---|---|---|
| ![#0B1220](https://img.shields.io/badge/%20-0B1220-0B1220?style=flat-square) Fondo | `#0B1220` | Fondo del banner y del logo |
| ![#131C2E](https://img.shields.io/badge/%20-131C2E-131C2E?style=flat-square) Tarjetas | `#131C2E` | Recuadros e icono |
| ![#E6EDF7](https://img.shields.io/badge/%20-E6EDF7-E6EDF7?style=flat-square) Texto | `#E6EDF7` | Letras «AI» y textos |
| ![#94A3B8](https://img.shields.io/badge/%20-94A3B8-94A3B8?style=flat-square) Secundario | `#94A3B8` | Textos de apoyo |
| ![#3B82F6](https://img.shields.io/badge/%20-3B82F6-3B82F6?style=flat-square) Acento | `#3B82F6` | Letras «VC» |
| ![#2563EB](https://img.shields.io/badge/%20-2563EB-2563EB?style=flat-square) Insignias | `#2563EB` | Insignias y barra de subtítulo |

<p align="center">
  <img src="docs/aivc-logo.svg" alt="Logo AIVC" width="320">
  &nbsp;&nbsp;&nbsp;
  <img src="docs/aivc-icon.svg" alt="Icono AIVC" width="96">
</p>

- **Logo** ([docs/aivc-logo.svg](docs/aivc-logo.svg)): las letras «AIVC» con el nombre «AI Visual Composer» debajo.
- **Icono** ([docs/aivc-icon.svg](docs/aivc-icon.svg)): «AI» sobre «VC» en un recuadro, para tamaños pequeños.

Letras del logo: Inter (Rasmus Andersson), licencia SIL OFL.

## Próximamente

Ajuste visual de los subtítulos. Detalle y orden completo en **[ROADMAP.md](docs/ROADMAP.md)**.

## Uso responsable

El contenido que produce AI Visual Composer está generado con inteligencia artificial: revísalo antes de publicarlo. Clona solo tu propia voz o la de alguien que te haya dado su permiso (voces clonadas en `assets/voces_clonadas/`, ver [VOICEOVER.md §10](docs/VOICEOVER.md#10-voces-clonadas)).

## Autor

**Juan Bautista Galisteo Marqués** — autor y responsable del proyecto ([@juangalisteo](https://github.com/juangalisteo)).

## Licencia

Distribuido bajo la **Licencia Pública General de GNU v3.0** (GPL-3.0 o posterior). Consulta el archivo [LICENSE](LICENSE).

Puedes usar, estudiar, compartir y modificar AI Visual Composer. Si repartes una versión modificada,
también debe publicarse con licencia GPL y con su código fuente.

Copyright © 2026 Juan Bautista Galisteo Marqués.
Las versiones v1.2 y v2.0.0 se publicaron con licencia MIT.
