"""Where a line of ``single_line`` may end with ``sentence_breaks`` (MC-L2).

``config/single_line.json`` declares ``opening_words``, the words that open an
idea and go with what follows them («porque», «pero»);
``sentence_end_signs``, the signs that close a sentence; and ``pause_signs``,
the ones inside it where a cut sounds natural. The short words («y», «de»,
«la») are the ``short_words`` of ``config/three_two_words.json``. Every key is
required.
"""

from dataclasses import dataclass
from pathlib import Path

from app.modules.subtitles.io.voice_settings import (
    load_settings_document,
    require_key,
    settings_error,
)
from app.modules.subtitles.policies.short_words import (
    normalized_word,
    short_word_settings,
    word_set,
)


SINGLE_LINE_SETTINGS_PATH = Path("config/single_line.json")
_SUBJECT = "los cortes de single_line"


@dataclass(frozen=True)
class SentenceBreakSettings:
    short_words: frozenset[str]
    opening_words: frozenset[str]
    sentence_end_signs: frozenset[str]
    pause_signs: frozenset[str]

    def closes_sentence(self, text):
        """Whether the last sign of ``text``, quotes and brackets aside,
        closes a sentence: «hablar.», «qué?»», but not «3.5» nor «vale,»."""
        return self._last_sign(text) in self.sentence_end_signs

    def marks_pause(self, text):
        return self._last_sign(text) in self.pause_signs

    def _last_sign(self, text):
        for character in reversed(str(text)):
            if character.isalnum():
                break
            if character in self.sentence_end_signs | self.pause_signs:
                return character
        return None

    def is_left_hanging(self, text):
        """Whether a line cannot end in ``text``: a short word or one that
        opens an idea, unless it closes its sentence."""
        word = normalized_word(text)
        return (
            word in self.short_words or word in self.opening_words
        ) and not self.closes_sentence(text)


def sentence_break_settings(path=SINGLE_LINE_SETTINGS_PATH) -> SentenceBreakSettings:
    path = Path(path)
    document = load_settings_document(path, _SUBJECT)
    return SentenceBreakSettings(
        short_words=short_word_settings().words,
        opening_words=word_set(document, "opening_words", path, _SUBJECT),
        sentence_end_signs=_signs(document, "sentence_end_signs", path),
        pause_signs=_signs(document, "pause_signs", path),
    )


def _signs(document, key, path):
    signs = require_key(document, key, path, _SUBJECT)
    if (
        not isinstance(signs, list)
        or not signs
        or not all(
            isinstance(sign, str)
            and len(sign) == 1
            and not sign.isalnum()
            and not sign.isspace()
            for sign in signs
        )
    ):
        raise settings_error(
            f"En «{path.as_posix()}», «{key}» debe ser una lista de signos.",
            f"Escriba en «{key}» los signos entre comillas, de uno en uno y "
            "separados por comas, dentro de [ ].",
            path,
            _SUBJECT,
            key=key,
        )
    return frozenset(signs)
