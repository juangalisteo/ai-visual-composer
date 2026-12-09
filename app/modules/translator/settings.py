"""TRADUCTOR settings, declared in ``config/translator.json``.

- ``input_dir``: folder, relative to the project and inside it, with the MP4
  videos in English (``input/traductor``).
- ``formats``: the formats TRADUCTOR offers, each with the ``display_name``
  of its menu option, the ``studio_profile`` (``profile_id`` of the STUDIO
  profile of that format: size, codec and output checks of the final video)
  and the default ``subtitle_profile`` (``family`` and ``profile_id`` of a
  STUDIO subtitle profile of that format): when subtitles are asked for, the
  menus FAMILIA and PERFIL offer every STUDIO style of the format with this
  one first (TRS); they are opaque ids, checked before the menus. Each one must be a format of ``config/formats.json``
  with an ``orientation``: the chosen video must have it (the video is never
  deformed). The menu follows the ``order`` of ``config/formats.json``.
- ``work_dir``: folder, relative to the project and inside it, for the work
  files of one run (the audio for Whisper and its JSON); each run uses its
  own subfolder and removes it at the end.
- ``source_language``: the language of the videos, as Whisper names it
  (``English``). Only TRADUCTOR uses it: the Whisper of GUION and STUDIO keeps
  the ``language`` of ``config/whisper.json``.
- ``voice_language``: the language of the dubbed voice, as Whisper names it
  (``Spanish``). With a subtitle style that lights up the word that sounds,
  Whisper listens to the voice in it to time each word (``word_times.py``).
- ``phrases``: how Whisper's words are joined into phrases
  (``app/modules/translator/phrases.py``): ``end_marks`` (``.`` ``?`` ``!``),
  ``closing_marks`` (quotes or brackets allowed after them), ``no_cut_words``
  (such as ``Mr.``, compared without case) and ``pause_seconds`` (a silence
  this long between two words also ends the phrase).
- ``long_phrases``: how a too long phrase is split before it is translated
  (``phrases.py``): ``max_seconds`` (``8``), ``min_part_seconds`` (no part
  shorter; at most half of ``max_seconds``), ``split_marks`` (``,`` ``;``
  ``:``) and ``pause_seconds`` (a silence this long between two words is also
  a place to cut).
- ``translation``: how each phrase is translated with Ollama
  (``app/modules/translator/translation.py``): ``context_phrases`` (phrases
  given as context before and after it), ``max_attempts`` (answers asked for
  one phrase before stopping with an error) and ``length_check``: an answer
  longer than ``max_ratio`` times the English phrase plus
  ``slack_characters`` (the margin lets a short phrase grow, «OK.» → «De
  acuerdo.»), or shorter than ``min_ratio`` times it minus
  ``slack_characters`` (the same margin lets a short phrase shrink), is not
  taken as the translation of that one phrase. With ``0.6`` and ``20`` an
  answer that keeps only a third of a long phrase is asked again (T2).
- ``dubbing``: how the Spanish voice is put in place (``dubbing.py``, T2):
  ``max_speed`` (a phrase longer than its gap is sped up at most this much,
  more than 1 and at most 2; ``1.25``), ``background_volume`` (the volume of
  the original audio under the voice, from 0 to 1; 0 removes it) and
  ``sample_rate_hz`` (of the work audio).
- ``output``: the end of the name of each file in ``output/<proyecto>/``
  (``source_subtitles_suffix``, ``translated_subtitles_suffix``,
  ``bilingual_text_suffix`` and ``voice_suffix``, after the project name) and the labels of the
  two languages in the bilingual text (``app/modules/translator/output.py``).

Every key is required: the code never invents a value. A missing or invalid
one is a CONFIG error that names the file and the key.
"""

from dataclasses import dataclass
from pathlib import Path

from app.modules.translator.output import TranslatorOutputNames
from app.modules.translator.dubbing import DubbingRules
from app.modules.translator.phrases import LongPhraseRules, PhraseRules
from app.shared.format_catalog import FORMAT_ORIENTATIONS, FormatCatalog
from app.shared.settings_file import (
    display_path,
    load_settings_document,
    require_project_folder,
    require_setting,
    settings_error,
)


TRANSLATOR_SETTINGS_PATH = Path("config/translator.json")
_OPERATION = "Cargar configuración del TRADUCTOR"


@dataclass(frozen=True)
class TranslationRules:
    context_phrases: int
    max_attempts: int
    min_ratio: float
    max_ratio: float
    slack_characters: int


@dataclass(frozen=True)
class TranslatorOutputProfiles:
    """The ids, as declared, of the STUDIO profiles of one format."""

    studio_profile_id: str
    subtitle_family: str
    subtitle_profile_id: str


@dataclass(frozen=True)
class TranslatorFormat:
    """One format TRADUCTOR offers: its technical id, label and orientation."""

    format_id: str
    display_name: str
    orientation: str


class TranslatorSettings:
    """Reads ``config/translator.json`` once, when a value is first needed."""

    def __init__(self, path=TRANSLATOR_SETTINGS_PATH, project_root=None):
        self.path = Path(path)
        self._project_root = project_root
        self._document = None

    def _load(self):
        if self._document is None:
            self._document = load_settings_document(
                self.path, operation=_OPERATION
            )
        return self._document

    def _require(self, keys, example):
        return require_setting(
            self._load(), keys, self.path, operation=_OPERATION, example=example
        )

    def _error(self, keys, message, action):
        name = ".".join(keys)
        return settings_error(
            self.path,
            f"En «{display_path(self.path)}», «{name}» {message}",
            action,
            operation=_OPERATION,
            key=name,
        )

    def input_dir(self) -> Path:
        return require_project_folder(
            self._load(),
            ("input_dir",),
            self.path,
            operation=_OPERATION,
            example="input/traductor",
            project_root=self._project_root,
        )

    def work_dir(self) -> Path:
        return require_project_folder(
            self._load(),
            ("work_dir",),
            self.path,
            operation=_OPERATION,
            example="tmp/translator",
            project_root=self._project_root,
        )

    def source_language(self) -> str:
        keys = ("source_language",)
        value = self._require(keys, '"English"')
        if not isinstance(value, str) or not value.strip():
            raise self._error(
                keys,
                "debe ser un texto no vacío.",
                "Escriba el idioma del vídeo como lo nombra Whisper, por ejemplo «English».",
            )
        return value.strip()

    def voice_language(self) -> str:
        keys = ("voice_language",)
        value = self._require(keys, '"Spanish"')
        if not isinstance(value, str) or not value.strip():
            raise self._error(
                keys,
                "debe ser un texto no vacío.",
                "Escriba el idioma de la voz doblada como lo nombra Whisper, "
                "por ejemplo «Spanish».",
            )
        return value.strip()

    def phrase_rules(self) -> PhraseRules:
        pause_keys = ("phrases", "pause_seconds")
        pause = self._require(pause_keys, "0.8")
        if (
            isinstance(pause, bool)
            or not isinstance(pause, (int, float))
            or not 0 < pause < float("inf")
        ):
            raise self._error(
                pause_keys,
                f"debe ser un número de segundos mayor que 0; se recibió {pause!r}.",
                "Escriba la pausa que corta una frase, por ejemplo 0.8.",
            )
        return PhraseRules(
            end_marks=self._texts(("phrases", "end_marks"), '[".", "?", "!"]'),
            closing_marks=self._texts(
                ("phrases", "closing_marks"), '["\\"", ")"]', allow_empty=True
            ),
            no_cut_words=frozenset(
                word.lower()
                for word in self._texts(
                    ("phrases", "no_cut_words"), '["Mr.", "Dr."]', allow_empty=True
                )
            ),
            pause_seconds=float(pause),
        )

    def long_phrase_rules(self) -> LongPhraseRules:
        max_seconds = self._positive(("long_phrases", "max_seconds"), "8")
        min_part = self._positive(("long_phrases", "min_part_seconds"), "2")
        if min_part * 2 > max_seconds:
            raise self._error(
                ("long_phrases", "min_part_seconds"),
                "no puede ser más de la mitad de «long_phrases.max_seconds»: "
                "ninguna frase se podría partir.",
                "Escriba, por ejemplo, 8 en max_seconds y 2 en min_part_seconds.",
            )
        return LongPhraseRules(
            max_seconds=max_seconds,
            min_part_seconds=min_part,
            split_marks=self._texts(("long_phrases", "split_marks"), '[",", ";", ":"]'),
            pause_seconds=self._positive(("long_phrases", "pause_seconds"), "0.3"),
        )

    def dubbing_rules(self) -> DubbingRules:
        speed_keys = ("dubbing", "max_speed")
        max_speed = self._number(speed_keys, "1.25")
        if not 1 < max_speed <= 2:
            raise self._error(
                speed_keys,
                f"debe ser un número mayor que 1 y como mucho 2; se recibió {max_speed!r}.",
                "Escriba cuánto se puede acelerar una frase, por ejemplo 1.25.",
            )
        volume_keys = ("dubbing", "background_volume")
        volume = self._number(volume_keys, "0.08")
        if volume > 1:
            raise self._error(
                volume_keys,
                f"debe ser un número de 0 a 1; se recibió {volume!r}.",
                "Escriba el volumen del audio original bajo la voz, por ejemplo "
                "0.08 (0 lo quita).",
            )
        return DubbingRules(
            max_speed=max_speed,
            background_volume=volume,
            sample_rate_hz=self._integer(
                ("dubbing", "sample_rate_hz"), "48000", minimum=8000
            ),
        )

    def translation_rules(self) -> TranslationRules:
        min_ratio = self._number(("translation", "length_check", "min_ratio"), "0.6")
        max_ratio = self._number(("translation", "length_check", "max_ratio"), "2.5")
        if max_ratio <= min_ratio:
            raise self._error(
                ("translation", "length_check", "max_ratio"),
                "debe ser mayor que «translation.length_check.min_ratio».",
                "Escriba, por ejemplo, 0.6 en min_ratio y 2.5 en max_ratio.",
            )
        return TranslationRules(
            context_phrases=self._integer(("translation", "context_phrases"), "2", minimum=0),
            max_attempts=self._integer(("translation", "max_attempts"), "3", minimum=1),
            min_ratio=min_ratio,
            max_ratio=max_ratio,
            slack_characters=self._integer(
                ("translation", "length_check", "slack_characters"), "20", minimum=0
            ),
        )

    def output_names(self) -> TranslatorOutputNames:
        suffixes = {}
        for key, example in (
            ("source_subtitles_suffix", "_en.srt"),
            ("translated_subtitles_suffix", "_es.srt"),
            ("bilingual_text_suffix", "_bilingue.txt"),
            ("voice_suffix", "_voz_es.mp3"),
        ):
            value = self._text(("output", key), example)
            if "/" in value or "\\" in value or value in suffixes.values():
                raise self._error(
                    ("output", key),
                    "debe ser un final de nombre de archivo, sin carpetas y "
                    "distinto de los otros.",
                    f"Escriba, por ejemplo, «{example}».",
                )
            suffixes[key] = value
        return TranslatorOutputNames(
            **suffixes,
            source_label=self._text(("output", "source_label"), "Inglés"),
            translated_label=self._text(("output", "translated_label"), "Español"),
        )

    def _text(self, keys, example):
        value = self._require(keys, f"«{example}»")
        if not isinstance(value, str) or not value.strip():
            raise self._error(
                keys,
                "debe ser un texto no vacío.",
                f"Escriba, por ejemplo, «{example}».",
            )
        return value.strip()

    def _number(self, keys, example):
        value = self._require(keys, example)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 <= value < float("inf")
        ):
            raise self._error(
                keys,
                f"debe ser un número mayor o igual que 0; se recibió {value!r}.",
                f"Escriba un número, por ejemplo {example}.",
            )
        return float(value)

    def _positive(self, keys, example):
        value = self._number(keys, example)
        if value <= 0:
            raise self._error(
                keys,
                f"debe ser un número mayor que 0; se recibió {value!r}.",
                f"Escriba un número mayor que 0, por ejemplo {example}.",
            )
        return value

    def _integer(self, keys, example, *, minimum):
        value = self._require(keys, example)
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise self._error(
                keys,
                f"debe ser un número entero mayor o igual que {minimum}; se recibió {value!r}.",
                f"Escriba un número entero, por ejemplo {example}.",
            )
        return value

    def _texts(self, keys, example, *, allow_empty=False):
        value = self._require(keys, example)
        if (
            not isinstance(value, list)
            or (not value and not allow_empty)
            or not all(isinstance(item, str) and item.strip() for item in value)
        ):
            raise self._error(
                keys,
                "debe ser una lista de textos no vacíos"
                + ("." if allow_empty else ", con al menos uno."),
                f"Escriba, por ejemplo, {example}.",
            )
        return tuple(item.strip() for item in value)

    def output_profiles(self, format_id) -> TranslatorOutputProfiles:
        keys = ("formats", format_id)
        return TranslatorOutputProfiles(
            studio_profile_id=self._text((*keys, "studio_profile"), "studio_vertical"),
            subtitle_family=self._text((*keys, "subtitle_profile", "family"), "estandar"),
            subtitle_profile_id=self._text(
                (*keys, "subtitle_profile", "profile_id"),
                "subtitulo_studio_vertical_palabra_por_palabra",
            ),
        )

    def formats(self, format_catalog=None) -> tuple[TranslatorFormat, ...]:
        """The declared formats, in the order of ``config/formats.json``."""
        catalog = format_catalog or FormatCatalog()
        declared = self._require(("formats",), '{"vertical": {"display_name": "Vertical"}}')
        if not isinstance(declared, dict) or not declared:
            raise self._error(
                ("formats",),
                "debe ser un objeto con al menos un formato.",
                'Escriba, por ejemplo, "formats": {"vertical": {"display_name": "Vertical"}}.',
            )
        formats = []
        for format_id in catalog.ordered(tuple(declared)):
            keys = ("formats", format_id)
            entry = declared[format_id]
            name = entry.get("display_name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not name.strip():
                raise self._error(
                    (*keys, "display_name"),
                    "debe ser un texto no vacío.",
                    "Escriba el nombre de la opción del menú, por ejemplo «Vertical».",
                )
            orientation = catalog.orientation(format_id)
            if orientation not in FORMAT_ORIENTATIONS:
                raise self._error(
                    keys,
                    "no es un formato de config/formats.json con «orientation».",
                    "Use un formato declarado en config/formats.json con su "
                    "«orientation» (portrait o landscape).",
                )
            formats.append(TranslatorFormat(format_id, name.strip(), orientation))
        return tuple(formats)
