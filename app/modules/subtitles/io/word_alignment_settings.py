"""Word alignment settings declared in ``config/word_alignment.json`` (SUB-T2).

After Whisper, a speech model hears which letter sounds in each frame and
each word is placed where its letters are (``policies/word_alignment.py``):

- ``languages``: by language, as Whisper names it, the ONNX model
  (``model_path``) and its symbols (``vocab_path``), files inside the project
  (``models/alignment/``; Git ignores ``models/``, see docs/INSTALL.md).
  A language not declared is not aligned: it keeps the times fitted to the
  voice (SUB-T).
- ``threads``: how many processor threads the model may use (no more than
  the computer has).
- ``sample_rate``, ``frame_samples``: the audio the model reads and how many
  samples each of its frames holds.
- ``window_seconds`` / ``window_margin_seconds``: the audio is read in
  stretches of that length that share that margin with their neighbours.
- ``chunk_seconds`` / ``chunk_margin_seconds``: how much transcription is
  aligned at once, and how far past the next words it may look.
- ``unwritten_sound_penalty``, ``min_word_score``,
  ``max_unsure_shift_seconds``: see ``policies/word_alignment.py``.

Every key is required: the code never invents a value.
"""

from dataclasses import dataclass
import math
from pathlib import Path

from app.modules.subtitles.io.voice_settings import (
    is_number,
    load_settings_document,
    positive_int,
    project_file,
    require_key,
    seconds,
    settings_error,
)


WORD_ALIGNMENT_SETTINGS_PATH = Path("config/word_alignment.json")
_SUBJECT = "la alineación de palabras"


@dataclass(frozen=True)
class AlignmentModel:
    model_path: Path
    vocab_path: Path


@dataclass(frozen=True)
class WordAlignmentSettings:
    languages: dict[str, AlignmentModel]
    threads: int
    sample_rate: int
    frame_samples: int
    window_seconds: float
    window_margin_seconds: float
    chunk_seconds: float
    chunk_margin_seconds: float
    unwritten_sound_penalty: float
    min_word_score: float
    max_unsure_shift_seconds: float

    @property
    def frame_seconds(self):
        return self.frame_samples / self.sample_rate


def word_alignment_settings(
    path=WORD_ALIGNMENT_SETTINGS_PATH, project_root=None
) -> WordAlignmentSettings:
    path = Path(path)
    document = load_settings_document(path, _SUBJECT)
    window = _positive_seconds(document, "window_seconds", path)
    margin = seconds(document, "window_margin_seconds", path, _SUBJECT)
    if margin * 2 >= window:
        raise settings_error(
            f"En «{path.as_posix()}», «window_margin_seconds» debe ser menos de "
            "la mitad de «window_seconds».",
            "Escriba en «window_margin_seconds» un número menor, por ejemplo 1.0.",
            path,
            _SUBJECT,
            key="window_margin_seconds",
        )
    return WordAlignmentSettings(
        languages=_languages(document, path, project_root),
        threads=positive_int(document, "threads", path, _SUBJECT),
        sample_rate=positive_int(document, "sample_rate", path, _SUBJECT),
        frame_samples=positive_int(document, "frame_samples", path, _SUBJECT),
        window_seconds=window,
        window_margin_seconds=margin,
        chunk_seconds=_positive_seconds(document, "chunk_seconds", path),
        chunk_margin_seconds=seconds(document, "chunk_margin_seconds", path, _SUBJECT),
        unwritten_sound_penalty=_score(
            document, "unwritten_sound_penalty", path, positive=True
        ),
        min_word_score=_score(document, "min_word_score", path, positive=False),
        max_unsure_shift_seconds=seconds(
            document, "max_unsure_shift_seconds", path, _SUBJECT
        ),
    )


def _languages(document, path, project_root):
    declared = require_key(document, "languages", path, _SUBJECT)
    if not isinstance(declared, dict) or not all(
        isinstance(entry, dict) for entry in declared.values()
    ):
        raise settings_error(
            f"En «{path.as_posix()}», «languages» debe decir, por cada idioma, "
            "su modelo.",
            "Escriba en «languages» cada idioma con «model_path» y «vocab_path», "
            "por ejemplo «Spanish».",
            path,
            _SUBJECT,
            key="languages",
        )
    example = "models/alignment/wav2vec2-xlsr-53-es/"
    return {
        language.casefold(): AlignmentModel(
            model_path=project_file(
                entry,
                "model_path",
                path,
                project_root,
                _SUBJECT,
                example + "model.onnx",
            ),
            vocab_path=project_file(
                entry,
                "vocab_path",
                path,
                project_root,
                _SUBJECT,
                example + "vocab.json",
            ),
        )
        for language, entry in declared.items()
    }


def _positive_seconds(document, key, path):
    value = seconds(document, key, path, _SUBJECT)
    if value > 0:
        return value
    raise settings_error(
        f"En «{path.as_posix()}», «{key}» debe ser un número de segundos mayor que 0.",
        f"Escriba en «{key}» un número, por ejemplo 10.0.",
        path,
        _SUBJECT,
        key=key,
    )


def _score(document, key, path, *, positive):
    value = require_key(document, key, path, _SUBJECT)
    if is_number(value) and math.copysign(1, value) == (1 if positive else -1):
        return float(value)
    raise settings_error(
        f"En «{path.as_posix()}», «{key}» debe ser un número "
        f"{'mayor o igual que 0' if positive else 'negativo'}.",
        f"Escriba en «{key}» un número, por ejemplo {'2.0' if positive else '-3.0'}.",
        path,
        _SUBJECT,
        key=key,
    )
