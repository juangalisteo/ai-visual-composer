"""Each English phrase translated into Spanish with local Ollama, one by one.

Every call carries one phrase and, as context, the ``context_phrases`` before
it (with the Spanish already accepted) and after it (in English); the texts
are those of ``prompts/translator/``. Ollama answers a JSON object with one
key, ``translation``, the Spanish of that phrase only.

The phrase-to-phrase correspondence is always checked: an answer that is not
that JSON, is empty, has more sentences than the English phrase, or is much
longer or shorter than it (``length_check``) is not the translation of that
one phrase. Then that phrase is asked again, saying why, up to
``max_attempts`` answers; after that the run stops with a clear error. A
phrase is never left out, merged or shifted in silence.

The model, ``think``, ``options`` and ``keep_alive`` are those of the
``translator`` section of ``config/ai.json``; the model is freed at the end.
Ollama has no time limit (AGENTS.md §8).
"""

from dataclasses import dataclass
import json
import re
import time

from app.providers.ollama_provider import OllamaProvider, OllamaRequestPolicy
from app.providers.ollama_settings import ollama_call_settings
from app.shared.operational_error import OperationalError, create_operational_error
from app.shared.progress_logger import ProgressLogger
from app.shared.prompt_library import PromptLibrary, require_prompt_text
from app.shared.time_formatter import TimeFormatter


# Section of config/ai.json with the translator's model and call settings.
TRANSLATOR_AI_TASK = "translator"

PHRASE_TEMPLATE = "translator/phrase.txt"
RETRY_TEMPLATE = "translator/phrase_retry.txt"
CONTEXT_BEFORE_TEMPLATE = "translator/context_before_line.txt"
CONTEXT_AFTER_TEMPLATE = "translator/context_after_line.txt"
NO_CONTEXT_TEXT = "translator/no_context.txt"
RETRY_REASONS = "translator/retry_reasons.json"

# The JSON Ollama must answer: the code reads this key, so it lives here.
ANSWER_KEY = "translation"
ANSWER_FORMAT = {
    "type": "object",
    "properties": {ANSWER_KEY: {"type": "string"}},
    "required": [ANSWER_KEY],
}

# Why an answer is refused: its key in retry_reasons.json and how it reads on
# screen.
REASONS = {
    "not_json": "no es el JSON pedido",
    "empty": "vacía",
    "more_sentences": "con más frases que el original",
    "too_long": "demasiado larga",
    "too_short": "demasiado corta",
}


@dataclass(frozen=True)
class TranslatedPhrase:
    """One English phrase and its Spanish, with the times of the English."""

    index: int
    start: float
    end: float
    english: str
    spanish: str
    attempts: int


class PhraseTranslator:

    def __init__(
        self,
        ai_config,
        translation_rules,
        phrase_rules,
        provider=None,
        prompts=None,
    ):
        self.rules = translation_rules
        self.prompts = prompts or PromptLibrary()
        settings = ollama_call_settings(ai_config, TRANSLATOR_AI_TASK)
        self.model = settings.model
        self.provider = provider or OllamaProvider(
            settings.model,
            keep_alive=settings.keep_alive,
        )
        self.policy = OllamaRequestPolicy(
            format=ANSWER_FORMAT,
            think=settings.think,
            options=settings.options,
        )
        self._sentence_break = _sentence_break_pattern(phrase_rules)
        self._no_cut_words = phrase_rules.no_cut_words
        self._loaded_templates = None

    def prepare(self):
        """Read every text of prompts/translator/ (a CONFIG error if one is wrong)."""
        if self._loaded_templates is None:
            self._loaded_templates = self._templates()
        return self._loaded_templates

    def translate(self, phrases):
        """``(translated phrases, seconds)``, one for each English phrase, in order."""
        phrases = tuple(phrases)
        templates = self.prepare()
        ProgressLogger.start(f"TRADUCIENDO AL ESPAÑOL ({len(phrases)} frases)")
        start = time.perf_counter()
        translated = []
        try:
            for position, phrase in enumerate(phrases):
                translated.append(
                    self._translate_one(phrases, position, translated, templates)
                )
        finally:
            self._free_model()
        elapsed = time.perf_counter() - start
        ProgressLogger.finish("TRADUCCIÓN TERMINADA", elapsed)
        return tuple(translated), elapsed

    def _templates(self):
        """Every text of prompts/translator/, read before the first call."""
        reasons = self.prompts.mapping(RETRY_REASONS)
        return {
            "no_context": self.prompts.text(NO_CONTEXT_TEXT),
            "reasons": {
                reason: require_prompt_text(reasons, reason, self.prompts, RETRY_REASONS)
                for reason in REASONS
            },
            # Rendered once here so a broken marker is a CONFIG error before Ollama.
            "check": (
                self.prompts.render(
                    PHRASE_TEMPLATE, context_before="", phrase="", context_after=""
                ),
                self.prompts.render(RETRY_TEMPLATE, reason=""),
                self.prompts.render(CONTEXT_BEFORE_TEMPLATE, english="", spanish=""),
                self.prompts.render(CONTEXT_AFTER_TEMPLATE, english=""),
            ),
        }

    def _translate_one(self, phrases, position, translated, templates):
        phrase = phrases[position]
        prompt = self._prompt(phrases, position, translated, templates)
        reason = None
        for attempt in range(1, self.rules.max_attempts + 1):
            call_prompt = prompt
            if reason is not None:
                call_prompt += "\n\n" + self.prompts.render(
                    RETRY_TEMPLATE, reason=templates["reasons"][reason]
                )
            call_start = time.perf_counter()
            result = self.provider.generate_result(call_prompt, policy=self.policy)
            seconds = time.perf_counter() - call_start
            spanish, reason = self._accepted(phrase.text, result.content)
            ProgressLogger.detail(
                f"Ollama, frase {phrase.index}, intento {attempt}: "
                f"{seconds:.2f} s, {'aceptada' if reason is None else reason}; "
                f"respuesta {result.content!r}"
            )
            if reason is None:
                ProgressLogger.info(
                    f"Frase {phrase.index} de {len(phrases)} traducida "
                    f"({TimeFormatter.format(seconds)})"
                )
                return TranslatedPhrase(
                    index=phrase.index,
                    start=phrase.start,
                    end=phrase.end,
                    english=phrase.text,
                    spanish=spanish,
                    attempts=attempt,
                )
            if attempt < self.rules.max_attempts:
                ProgressLogger.info(
                    f"Frase {phrase.index}: la respuesta de Ollama no vale "
                    f"({REASONS[reason]}); se pide otra vez "
                    f"(intento {attempt + 1} de {self.rules.max_attempts})."
                )
        raise create_operational_error(
            family="VALIDATION",
            user_message=(
                f"Ollama no dio una traducción válida de la frase {phrase.index} "
                f"tras {self.rules.max_attempts} intentos (la última respuesta, "
                f"{REASONS[reason]}): «{phrase.text}»."
            ),
            recommended_action=(
                "Vuelve a intentarlo. Si se repite, sube «translation.max_attempts» "
                "o revisa «translation.length_check» en config/translator.json."
            ),
            operation="Traducir con Ollama",
            technical_metadata={"phrase": phrase.index, "reason": reason},
        )

    def _prompt(self, phrases, position, translated, templates):
        size = self.rules.context_phrases
        before = [
            self.prompts.render(
                CONTEXT_BEFORE_TEMPLATE, english=item.english, spanish=item.spanish
            )
            for item in translated[max(0, position - size):position]
        ]
        after = [
            self.prompts.render(CONTEXT_AFTER_TEMPLATE, english=item.text)
            for item in phrases[position + 1:position + 1 + size]
        ]
        return self.prompts.render(
            PHRASE_TEMPLATE,
            context_before="\n".join(before) or templates["no_context"],
            phrase=phrases[position].text,
            context_after="\n".join(after) or templates["no_context"],
        )

    def _accepted(self, english, content):
        """``(spanish, None)`` for a valid answer, else ``(None, reason)``."""
        try:
            answer = json.loads(content)
        except (TypeError, ValueError):
            return None, "not_json"
        if (
            not isinstance(answer, dict)
            or set(answer) != {ANSWER_KEY}
            or not isinstance(answer[ANSWER_KEY], str)
        ):
            return None, "not_json"
        spanish = " ".join(answer[ANSWER_KEY].split())
        if not spanish:
            return None, "empty"
        if self._sentence_breaks(spanish) > self._sentence_breaks(english):
            return None, "more_sentences"
        rules = self.rules
        if len(spanish) > rules.max_ratio * len(english) + rules.slack_characters:
            return None, "too_long"
        # The margin also works downwards: a short phrase may shrink (T2).
        if len(spanish) + rules.slack_characters < rules.min_ratio * len(english):
            return None, "too_short"
        return spanish, None

    def _sentence_breaks(self, text):
        breaks = 0
        for match in self._sentence_break.finditer(text):
            token_start = match.start()
            while token_start > 0 and not text[token_start - 1].isspace():
                token_start -= 1
            token = text[token_start : match.end()].casefold()
            if token not in self._no_cut_words:
                breaks += 1
        return breaks

    def _free_model(self):
        unload = getattr(self.provider, "unload", None)
        if unload is None:
            return
        try:
            unload()
        except OperationalError as error:
            ProgressLogger.warning(
                f"{error.context.user_message} {error.context.recommended_action}"
            )


def _sentence_break_pattern(phrase_rules):
    """An end mark (maybe with closing marks) followed by more text."""
    marks = "|".join(re.escape(mark) for mark in phrase_rules.end_marks)
    closing = "|".join(re.escape(mark) for mark in phrase_rules.closing_marks)
    closing_part = f"(?:{closing})*" if closing else ""
    return re.compile(f"(?:{marks})+{closing_part}(?=\\s+\\S)")
