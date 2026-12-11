"""Script words the final audio does not say (CV1e).

With a script (GUION, IMAGEN, VIDEO), the SRT puts the script's words on the
times Whisper heard in the voice (``punctuation._script_aligned_timing``). A
script word with no heard word at all is glued to its neighbours and shares
their time: when the voice skipped a sentence, that made subtitles of a few
milliseconds. The subtitles stay as they are (decision of the owner, CV1e);
this module finds those words so the run warns about them in the terminal
and the record (``SrtOptimizer``).

``config/unheard_script_words.json`` declares every text and value; every key
is required, the code never invents one:

- ``warning_one`` / ``warning_many``: the warning with one or more words
  (fields ``{count}`` and ``{phrase}``);
- ``phrase_max_words``: how many of those words the warning shows;
- ``phrase_cut``: what follows the phrase when it shows fewer words than
  there are;
- ``group_separator``: what goes between two groups of words that are apart
  in the script;
- ``detail``: the line of the record with every word (field ``{words}``).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path
from string import Formatter

from app.modules.subtitles.policies.punctuation import (
    _alignment_key,
    script_tokens,
)
from app.modules.subtitles.policies.timing import SubtitleTiming
from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger


UNHEARD_WORDS_PATH = (
    Path(__file__).resolve().parents[4] / "config" / "unheard_script_words.json"
)
_RESOURCE = "config/unheard_script_words.json"
# Each text: the fields it may use and the ones it must use.
_TEXTS = {
    "warning_one": ({"count", "phrase"}, {"phrase"}),
    "warning_many": ({"count", "phrase"}, {"count", "phrase"}),
    "phrase_cut": (set(), set()),
    "group_separator": (set(), set()),
    "detail": ({"words"}, {"words"}),
}


@dataclass(frozen=True)
class UnheardWordTexts:
    """The texts and values of ``config/unheard_script_words.json``."""

    warning_one: str
    warning_many: str
    phrase_max_words: int
    phrase_cut: str
    group_separator: str
    detail: str

    def warning(self, groups):
        """«AVISO: el audio no dice N palabras del guion: «…»»."""
        count = sum(len(group) for group in groups)
        template = self.warning_one if count == 1 else self.warning_many
        return template.format(count=count, phrase=self._phrase(groups))

    def detail_line(self, groups):
        """Every unheard word, for the record."""
        return self.detail.format(
            words=self.group_separator.join(" ".join(group) for group in groups)
        )

    def _phrase(self, groups):
        pieces = []
        left = self.phrase_max_words
        cut = False
        for group in groups:
            if left <= 0:
                cut = True
                break
            shown = group[:left]
            pieces.append(" ".join(shown))
            left -= len(shown)
            if len(shown) < len(group):
                cut = True
                break
        return self.group_separator.join(pieces) + (self.phrase_cut if cut else "")


def unheard_script_words(script, timing):
    """The groups of consecutive script words Whisper did not hear.

    The same alignment as the SRT (``_script_aligned_timing``): the script's
    words against the timed words, ignoring case, accents and marks. A group
    is a run of script words without any timed word; each word keeps its
    marks as written. Without script words or usable timing, nothing.
    """
    tokens = script_tokens(script)
    if not tokens or not isinstance(timing, SubtitleTiming) or not timing.is_usable():
        return ()
    matcher = SequenceMatcher(
        None,
        [_alignment_key(text) for text, _ in tokens],
        [_alignment_key(word.text) for word in timing.words],
        autojunk=False,
    )
    return tuple(
        tuple(tokens[index][0] for index in range(first, last))
        for tag, first, last, _, _ in matcher.get_opcodes()
        if tag == "delete"
    )


def warn_unheard_script_words(script, timing, path=UNHEARD_WORDS_PATH):
    """Warn in the terminal and the record; return how many words.

    The texts are read first, so a broken file is a CONFIG error even when
    every word is heard.
    """
    texts = load_unheard_word_texts(path)
    groups = unheard_script_words(script, timing)
    if not groups:
        return 0
    ProgressLogger.info(f"\n{texts.warning(groups)}")
    ProgressLogger.detail(texts.detail_line(groups))
    return sum(len(group) for group in groups)


def load_unheard_word_texts(path=UNHEARD_WORDS_PATH):
    """Read and check ``config/unheard_script_words.json``."""
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        raise _config_error(f"no se pudo leer el archivo ({error}).") from error
    except ValueError as error:
        raise _config_error(f"el archivo no es un JSON válido ({error}).") from error
    if not isinstance(document, Mapping):
        raise _config_error("el archivo debe ser un objeto JSON.")
    known = {*_TEXTS, "phrase_max_words"}
    unknown = sorted(str(key) for key in document if key not in known)
    if unknown:
        raise _config_error(
            "no admite " + ", ".join(f"«{key}»" for key in unknown) + ".",
            key=unknown[0],
        )
    values = {key: _text(document, key, *fields) for key, fields in _TEXTS.items()}
    return UnheardWordTexts(
        phrase_max_words=_max_words(document),
        **values,
    )


def _text(document, key, allowed, required):
    if key not in document:
        raise _config_error(f"falta «{key}».", key=key)
    value = document[key]
    fields = None
    if isinstance(value, str) and value:
        try:
            fields = {
                field
                for _, field, _, _ in Formatter().parse(value)
                if field is not None
            }
        except ValueError:
            fields = None
    if fields is None or not required <= fields <= allowed:
        names = ", ".join(f"{{{name}}}" for name in sorted(allowed)) or "ninguno"
        must = ", ".join(f"{{{name}}}" for name in sorted(required))
        rule = f"con {must} y " if must else ""
        raise _config_error(
            f"«{key}» debe ser un texto {rule}sin más campos entre llaves que "
            f"{names}; se recibió {value!r}.",
            key=key,
        )
    return value


def _max_words(document):
    if "phrase_max_words" not in document:
        raise _config_error("falta «phrase_max_words».", key="phrase_max_words")
    value = document["phrase_max_words"]
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise _config_error(
            "«phrase_max_words» debe ser un número entero de palabras mayor que "
            f"cero; se recibió {value!r}.",
            key="phrase_max_words",
        )
    return value


def _config_error(message, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=(
            "Configuración del aviso de palabras del guion que el audio no dice "
            f"no válida: {message}"
        ),
        recommended_action=f"Corrige {_RESOURCE} y vuelve a intentarlo.",
        operation="Cargar los textos del aviso de palabras que no se oyen",
        resource=_RESOURCE,
        technical_metadata={"key": key} if key is not None else None,
    )
