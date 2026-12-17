"""The words of ``config/numbers_to_words.json`` (NUM1).

They are used by ``number_words.py``. Every key is required: the code never
invents a value.

- ``languages``: the languages, as Whisper names them, whose transcription is
  converted (the English of the TRADUCTOR is not).
- ``cardinals``, ``signs``, ``ordinals``, ``time``, ``dates``, ``fractions``:
  the words of each kind of number.
- ``symbols``: the signs after (or before) an amount, with their word for one
  and for many, and the gender of that word («none»: it is not a noun).
- ``agreement``: how «uno» and the hundreds agree with what they count.
  ``label_words`` number what follows them («capítulo 1 habla» is «capítulo
  uno habla», not «un habla»); ``not_nouns`` are words a number does not count
  («el 1 de enero»); ``feminine_before`` are the words before a number that
  stands for something feminine («a la 1»); the gender of the noun comes from
  ``masculine_words``, ``feminine_words`` and ``feminine_endings``, in that
  order.
- ``subtitle_split_penalty``: how bad it is to cut a number in two lines, in
  the score of ``single_line`` without ``sentence_breaks``.
"""

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

from app.shared.operational_error import create_operational_error


NUMBER_WORDS_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "numbers_to_words.json"
)
_RESOURCE = "config/numbers_to_words.json"
_GENDERS = ("masculine", "feminine", "none")


@dataclass(frozen=True)
class SymbolWords:
    one: str
    many: str
    gender: str


@dataclass(frozen=True)
class NumberWordSettings:
    languages: frozenset[str]
    units: tuple[str, ...]
    tens: tuple[str, ...]
    tens_link: str
    one_masculine: str
    one_feminine: str
    twenty_one_masculine: str
    twenty_one_feminine: str
    hundred: str
    hundreds: tuple[str, ...]
    hundreds_feminine: tuple[str, ...]
    thousand: str
    million: str
    millions: str
    million_link: str
    decimal_word: str
    point_word: str
    range_word: str
    negative_word: str
    verse_sign: str
    ordinal_units: tuple[str, ...]
    ordinal_units_feminine: tuple[str, ...]
    ordinal_units_short: tuple[str, ...]
    ordinal_tens: tuple[str, ...]
    ordinal_tens_feminine: tuple[str, ...]
    ordinal_suffixes: tuple[str, ...]
    ordinal_suffixes_feminine: tuple[str, ...]
    ordinal_suffixes_short: tuple[str, ...]
    time_link: str
    quarter: str
    half: str
    on_the_hour: str
    time_unit_words: tuple[str, ...]
    date_link: str
    months: tuple[str, ...]
    fractions: dict[str, str]
    symbols: dict[str, SymbolWords]
    label_words: frozenset[str]
    not_nouns: frozenset[str]
    feminine_before: frozenset[str]
    feminine_endings: tuple[str, ...]
    feminine_words: frozenset[str]
    masculine_words: frozenset[str]
    subtitle_split_penalty: float

    def converts(self, language):
        """Whether what Whisper writes in ``language`` is converted."""
        return str(language or "").casefold() in self.languages


@lru_cache(maxsize=4)
def number_word_settings(path=NUMBER_WORDS_PATH) -> NumberWordSettings:
    document = _Document(_load(Path(path)))
    cardinals = document.section("cardinals")
    signs = document.section("signs")
    ordinals = document.section("ordinals")
    time = document.section("time")
    dates = document.section("dates")
    agreement = document.section("agreement")
    return NumberWordSettings(
        languages=document.word_set("languages"),
        units=cardinals.texts("units", 30),
        tens=cardinals.texts("tens", 7),
        tens_link=cardinals.text("tens_link"),
        one_masculine=cardinals.text("one_masculine"),
        one_feminine=cardinals.text("one_feminine"),
        twenty_one_masculine=cardinals.text("twenty_one_masculine"),
        twenty_one_feminine=cardinals.text("twenty_one_feminine"),
        hundred=cardinals.text("hundred"),
        hundreds=cardinals.texts("hundreds", 9),
        hundreds_feminine=cardinals.texts("hundreds_feminine", 9),
        thousand=cardinals.text("thousand"),
        million=cardinals.text("million"),
        millions=cardinals.text("millions"),
        million_link=cardinals.text("million_link"),
        decimal_word=signs.text("decimal"),
        point_word=signs.text("point"),
        range_word=signs.text("range"),
        negative_word=signs.text("negative"),
        verse_sign=signs.text("verse"),
        ordinal_units=ordinals.texts("units", 9),
        ordinal_units_feminine=ordinals.texts("units_feminine", 9),
        ordinal_units_short=ordinals.texts("units_short", 9),
        ordinal_tens=ordinals.texts("tens", 9),
        ordinal_tens_feminine=ordinals.texts("tens_feminine", 9),
        ordinal_suffixes=ordinals.texts("suffixes"),
        ordinal_suffixes_feminine=ordinals.texts("suffixes_feminine"),
        ordinal_suffixes_short=ordinals.texts("suffixes_short"),
        time_link=time.text("link"),
        quarter=time.text("quarter"),
        half=time.text("half"),
        on_the_hour=time.text("on_the_hour"),
        time_unit_words=time.texts("unit_words"),
        date_link=dates.text("link"),
        months=dates.texts("months", 12),
        fractions=document.mapping("fractions"),
        symbols=document.symbols("symbols"),
        label_words=agreement.word_set("label_words"),
        not_nouns=agreement.word_set("not_nouns"),
        feminine_before=agreement.word_set("feminine_before"),
        feminine_endings=agreement.texts("feminine_endings"),
        feminine_words=agreement.word_set("feminine_words"),
        masculine_words=agreement.word_set("masculine_words"),
        subtitle_split_penalty=document.penalty("subtitle_split_penalty"),
    )


class _Document:
    """One object of the file; ``prefix`` names it in the errors."""

    def __init__(self, values, prefix=""):
        self._values = values
        self._prefix = prefix

    def section(self, key):
        value = self._require(key)
        if not isinstance(value, dict):
            raise self._error(key, "debe ser un objeto, entre llaves { }")
        return _Document(value, f"{self._prefix}{key}.")

    def text(self, key):
        value = self._require(key)
        if not _is_text(value):
            raise self._error(key, "debe ser un texto no vacío")
        return value.strip()

    def texts(self, key, count=None):
        value = self._require(key)
        rule = (
            "una lista de textos no vacíos"
            if count is None
            else f"una lista de {count} textos no vacíos"
        )
        if (
            not isinstance(value, list)
            or not value
            or (count is not None and len(value) != count)
            or not all(map(_is_text, value))
        ):
            raise self._error(key, f"debe ser {rule}")
        return tuple(text.strip() for text in value)

    def word_set(self, key):
        return frozenset(text.casefold() for text in self.texts(key))

    def mapping(self, key):
        section = self.section(key)
        return {name: section.text(name) for name in section._values}

    def symbols(self, key):
        section = self.section(key)
        symbols = {}
        for sign in section._values:
            if not sign.strip():
                raise self._error(key, "no admite un signo vacío")
            words = section.section(sign)
            gender = words.text("gender")
            if gender not in _GENDERS:
                raise words._error(
                    "gender",
                    "debe ser "
                    + ", ".join(f"«{name}»" for name in _GENDERS[:-1])
                    + f" o «{_GENDERS[-1]}»",
                )
            symbols[sign] = SymbolWords(words.text("one"), words.text("many"), gender)
        if not symbols:
            raise self._error(key, "debe declarar al menos un signo")
        return symbols

    def penalty(self, key):
        value = self._require(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise self._error(key, "debe ser un número mayor o igual que 0")
        return float(value)

    def _require(self, key):
        if key not in self._values:
            raise _config_error(
                f"falta «{self._prefix}{key}».", key=f"{self._prefix}{key}"
            )
        return self._values[key]

    def _error(self, key, rule):
        name = f"{self._prefix}{key}"
        return _config_error(
            f"«{name}» {rule}; se recibió {self._values[key]!r}.", key=name
        )


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def _load(path):
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise _config_error(f"no se pudo leer el archivo ({error}).") from error
    except ValueError as error:
        raise _config_error(f"el archivo no es un JSON válido ({error}).") from error
    if not isinstance(document, dict):
        raise _config_error("el archivo debe ser un objeto JSON.")
    return document


def _config_error(message, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=f"Configuración de los números en palabras no válida: {message}",
        recommended_action=f"Corrige {_RESOURCE} y vuelve a intentarlo.",
        operation="Cargar las palabras de los números",
        resource=_RESOURCE,
        technical_metadata={"key": key} if key is not None else None,
    )
