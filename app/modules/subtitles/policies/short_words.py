"""Settings of the ``three_two_words`` groups (SUB-T).

``config/three_two_words.json`` declares the short words that never go alone
nor close a group (``short_words``, such as «y», «de», «la»);
``can_close_group``, the ones among them that may close a piece when a long
group is cut («ya que / el conocimiento», SUB-T2b); ``extra_chars``,
how many characters over the style's ``max_chars_per_line`` a group may grow
to keep a short word with the word after it (or a last word with the group
before it); ``max_group_words``, how many words a group may hold (SUB-T2: a
longer one is cut, see ``ThreeTwoWordsModel``); and ``min_group_seconds``: a
timed group shorter than this cannot be read, so it joins the next group (or
the one before, when it closes a sentence) if both fit in that limit. Every
key is required.
"""

from dataclasses import dataclass
from pathlib import Path

from app.modules.subtitles.io.voice_settings import (
    load_settings_document,
    positive_int,
    require_key,
    seconds,
    settings_error,
)


SHORT_WORDS_SETTINGS_PATH = Path("config/three_two_words.json")
_SUBJECT = "los grupos de three_two_words"


@dataclass(frozen=True)
class ShortWordSettings:
    words: frozenset[str]
    can_close_group: frozenset[str]
    extra_chars: int
    max_group_words: int
    min_group_seconds: float

    def is_short(self, text):
        return normalized_word(text) in self.words

    def can_close(self, text):
        return not self.is_short(text) or normalized_word(text) in self.can_close_group


def short_word_settings(path=SHORT_WORDS_SETTINGS_PATH) -> ShortWordSettings:
    path = Path(path)
    document = load_settings_document(path, _SUBJECT)
    return ShortWordSettings(
        words=word_set(document, "short_words", path, _SUBJECT),
        can_close_group=word_set(document, "can_close_group", path, _SUBJECT),
        extra_chars=positive_int(document, "extra_chars", path, _SUBJECT),
        max_group_words=positive_int(document, "max_group_words", path, _SUBJECT),
        min_group_seconds=seconds(document, "min_group_seconds", path, _SUBJECT),
    )


def word_set(document, key, path, subject):
    """The words of the list ``key``, or a CONFIG error naming ``subject``."""
    words = require_key(document, key, path, subject)
    if not isinstance(words, list) or not all(
        isinstance(word, str) and normalized_word(word) for word in words
    ):
        raise settings_error(
            f"En «{path.as_posix()}», «{key}» debe ser una lista de palabras.",
            f"Escriba en «{key}» las palabras entre comillas, separadas "
            "por comas, dentro de [ ].",
            path,
            subject,
            key=key,
        )
    return frozenset(normalized_word(word) for word in words)


def normalized_word(text):
    """Lower case, without signs: «Y,» and «y» are the same word."""
    return "".join(
        character for character in str(text).casefold() if character.isalnum()
    )
