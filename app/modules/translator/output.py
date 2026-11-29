"""The files TRADUCTOR leaves in ``output/<proyecto>/``.

- ``<proyecto><source_subtitles_suffix>`` (``_en.srt``): the English
  phrases, one cue each, with their times. Written right after Whisper, so
  it is there even if the translation stops.
- ``<proyecto><translated_subtitles_suffix>`` (``_es.srt``): the Spanish of
  each phrase, with the same times as the English one.
- ``<proyecto><bilingual_text_suffix>`` (``_bilingue.txt``): each phrase
  with its times, in English and in Spanish, one under the other, with the
  ``source_label`` and ``translated_label`` of ``config/translator.json``.
- ``<proyecto><voice_suffix>`` (``_voz_es.mp3``, T2): the Spanish voice
  alone, each phrase in its place (``dubbing.py``).

UTF-8, lines ending in ``\\n``; times with a decimal comma, as SRT writes
them.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TranslatorOutputNames:
    source_subtitles_suffix: str
    translated_subtitles_suffix: str
    bilingual_text_suffix: str
    voice_suffix: str
    source_label: str
    translated_label: str


@dataclass(frozen=True)
class TranslatorOutputPaths:
    source_subtitles: Path
    translated_subtitles: Path
    bilingual_text: Path
    voice: Path


def output_paths(project, names: TranslatorOutputNames) -> TranslatorOutputPaths:
    base = Path(project.base_path)
    name = project.project_name
    return TranslatorOutputPaths(
        source_subtitles=base / f"{name}{names.source_subtitles_suffix}",
        translated_subtitles=base / f"{name}{names.translated_subtitles_suffix}",
        bilingual_text=base / f"{name}{names.bilingual_text_suffix}",
        voice=base / f"{name}{names.voice_suffix}",
    )


def srt_time(seconds) -> str:
    """``seconds`` as an SRT time, such as ``00:01:02,345``."""
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    whole, ms = divmod(rest, 1000)
    return f"{hours:02}:{minutes:02}:{whole:02},{ms:03}"


def srt_text(cues) -> str:
    """An SRT of ``(start, end, text)`` cues, numbered from 1."""
    blocks = [
        f"{number}\n{srt_time(start)} --> {srt_time(end)}\n{text}\n"
        for number, (start, end, text) in enumerate(cues, start=1)
    ]
    return "\n".join(blocks)


def bilingual_text(translated, names: TranslatorOutputNames) -> str:
    width = max(len(names.source_label), len(names.translated_label)) + 1
    blocks = [
        f"{item.index} · {srt_time(item.start)} → {srt_time(item.end)}\n"
        f"{(names.source_label + ':').ljust(width)} {item.english}\n"
        f"{(names.translated_label + ':').ljust(width)} {item.spanish}\n"
        for item in translated
    ]
    return "\n".join(blocks)


def write_source_subtitles(path, phrases):
    _write(path, srt_text((item.start, item.end, item.text) for item in phrases))


def write_translation(paths: TranslatorOutputPaths, translated, names):
    _write(
        paths.translated_subtitles,
        srt_text((item.start, item.end, item.spanish) for item in translated),
    )
    _write(paths.bilingual_text, bilingual_text(translated, names))


def _write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(path)
