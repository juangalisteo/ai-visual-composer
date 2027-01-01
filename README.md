<p align="center"><img src="docs/banner.svg" alt="AI Visual Composer · From script to video, with artificial intelligence" width="100%"></p>

<p align="center">
  <b>English</b> · <a href="README.es.md">Español</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-3.1.0-2563EB?style=flat-square&labelColor=131C2E" alt="Version 3.1.0">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2563EB?style=flat-square&labelColor=131C2E" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/Python-3.13-2563EB?style=flat-square&labelColor=131C2E" alt="Python 3.13">
  <img src="https://img.shields.io/badge/license-GPL--3.0-2563EB?style=flat-square&labelColor=131C2E" alt="GPL-3.0 license">
  <a href="https://github.com/juangalisteo/ai-visual-composer/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/juangalisteo/ai-visual-composer/tests.yml?branch=main&label=tests&style=flat-square&labelColor=131C2E" alt="Test status"></a>
</p>

<p align="center">
  <b>AI-assisted audiovisual production system with a data-driven architecture (code/configuration).</b>
</p>

> [!NOTE]
> The program, its menus and the guides in `docs/` are in Spanish.

---

## Contents

- [What it does](#what-it-does)
- [Formats](#formats)
- [Requirements and installation](#requirements-and-installation)
- [Use](#use)
- [More documentation](#more-documentation)
- [Project structure](#project-structure)
- [Technologies](#technologies)
- [Design](#design)
- [Roadmap](#roadmap)
- [Responsible use](#responsible-use)
- [Author](#author)
- [License](#license)

---

## What it does

From a script and your photos, AI Visual Composer generates the voice and the subtitles and composes the final video. It also finishes footage you have already recorded and dubs English videos into Spanish.

| Component | What it does |
|---|---|
| **GUION** (script) | Narrates a text you have written and turns it into a video with your photos, one per scene, with music, subtitles, overlays and intro/outro. |
| **STUDIO** | Finishes your own recorded material (video, audio or SRT): transcribes, draws subtitles, changes the audio, adds intro/outro, joins several videos or exports an SRT. |
| **TRADUCTOR** (translator) | Dubs someone else's English video into Spanish: transcribes it, translates each sentence with local AI and reads it with the chosen voice in its place, with Spanish subtitles if you ask for them. See [START.md §8](docs/START.md#8-traductor). |

The full version, with AI-generated images and clips, characters, scripts written from a topic and the Kokoro voices, is in [Release v3.2.0](https://github.com/juangalisteo/ai-visual-composer/releases/tag/v3.2.0).

## Formats

Two output formats: **vertical 9:16** (Reels, TikTok, YouTube Shorts) and **horizontal 16:9** (YouTube). Full detail in [ARCHITECTURE.md §4](docs/ARCHITECTURE.md#4-formatos).

In horizontal, subtitles always use the system's default style, **AIVC | Modo Estándar**; in vertical you choose the family and the style. See [SUBTITLES.md](docs/SUBTITLES.md).

## Requirements and installation

Windows 10 or 11, Python 3.13 and FFmpeg; depending on what you use, also Ollama, Piper (or Chatterbox, with its own environment) and local Whisper. Full step-by-step guide: **[INSTALL.md](docs/INSTALL.md)**.

## Use

With the environment installed, start it with:

```bat
python main.py
```

What each menu asks, which file goes in each `input/` folder and where the result comes out: **[START.md](docs/START.md)**.

## More documentation

- **[ARCHITECTURE.md](docs/ARCHITECTURE.md)** — how it is built inside.
- **[SUBTITLES.md](docs/SUBTITLES.md)** — subtitle families and profiles.
- **[VOICEOVER.md](docs/VOICEOVER.md)** — voices, pace and reading length.
- **[ROADMAP.md](docs/ROADMAP.md)** — current status and next stages.

## Project structure

```
AI_VISUAL_COMPOSER
├── app/              Application code: menus, coordinators, builders and services
├── assets/           Anton, Oswald, Poppins, Montserrat and Playfair fonts; each person adds their own music and overlays
├── config/           Formats, operational and subtitle profiles, voices
├── docs/             All the project documentation
├── input/            Script and material for STUDIO and TRADUCTOR provided by the user
├── prompts/          Texts of the translation prompts
├── tests/            Automatic tests (pytest)
├── tools/            Development utilities
├── main.py           Starting point of the program
└── requirements.txt  Python dependencies
```

The rules for the AI agents that help with development are in [AGENTS.md](AGENTS.md).

## Technologies

| | |
|---|---|
| **Python** | Application language |
| **FFmpeg / FFprobe** | Processing, inspection and final composition of audio and video |
| **Ollama** | Local language model: the translation in TRADUCTOR |
| **Piper** | Local speech synthesis |
| **Chatterbox Multilingual** (Resemble AI) | A more natural local voice, on the GPU; it can also read with a voice cloned from a recording (`assets/voces_clonadas/`). MIT license; retired project (unmaintained since August 2026); every audio carries an inaudible watermark (Perth). See [VOICEOVER.md §8](docs/VOICEOVER.md#8-licencias-de-las-voces) |
| **OpenAI Whisper** | Transcription and subtitle timing |

## Design

Night-blue background and a single accent colour, blue.

| Colour | Code | Use |
|---|---|---|
| ![#0B1220](https://img.shields.io/badge/%20-0B1220-0B1220?style=flat-square) Background | `#0B1220` | Background of the banner and the logo |
| ![#131C2E](https://img.shields.io/badge/%20-131C2E-131C2E?style=flat-square) Cards | `#131C2E` | Boxes and icon |
| ![#E6EDF7](https://img.shields.io/badge/%20-E6EDF7-E6EDF7?style=flat-square) Text | `#E6EDF7` | "AI" letters and texts |
| ![#94A3B8](https://img.shields.io/badge/%20-94A3B8-94A3B8?style=flat-square) Secondary | `#94A3B8` | Supporting text |
| ![#3B82F6](https://img.shields.io/badge/%20-3B82F6-3B82F6?style=flat-square) Accent | `#3B82F6` | "VC" letters |
| ![#2563EB](https://img.shields.io/badge/%20-2563EB-2563EB?style=flat-square) Badges | `#2563EB` | Badges and subtitle bar |

<p align="center">
  <img src="docs/aivc-logo.svg" alt="AIVC logo" width="320">
  &nbsp;&nbsp;&nbsp;
  <img src="docs/aivc-icon.svg" alt="AIVC icon" width="96">
</p>

- **Logo** ([docs/aivc-logo.svg](docs/aivc-logo.svg)): the letters "AIVC" with the name "AI Visual Composer" below.
- **Icon** ([docs/aivc-icon.svg](docs/aivc-icon.svg)): "AI" over "VC" in a box, for small sizes.

Logo lettering: Inter (Rasmus Andersson), SIL OFL license.

## Roadmap

Visual tuning of the subtitles. Full detail and order in **[ROADMAP.md](docs/ROADMAP.md)**.

## Responsible use

The voice, subtitles and translations in AI Visual Composer are made with artificial intelligence: check the result before publishing it. Clone only your own voice or that of someone who has given you permission (cloned voices in `assets/voces_clonadas/`, see [VOICEOVER.md §9](docs/VOICEOVER.md#9-voces-clonadas)).

## Author

**Juan Bautista Galisteo Marqués** — author and project lead ([@juangalisteo](https://github.com/juangalisteo)).

## License

Released under the **GNU General Public License v3.0** (GPL-3.0-or-later). See the [LICENSE](LICENSE) file.

You may use, study, share and modify AI Visual Composer. If you distribute a modified version,
it must also be released under the GPL and with its source code.

Copyright © 2026 Juan Bautista Galisteo Marqués.
Versions v1.2 and v2.0.0 were released under the MIT license.
