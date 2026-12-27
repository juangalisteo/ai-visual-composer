"""TRADUCTOR, part C: each phrase translated with Ollama (simulated here)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from app.modules.translator.execution_coordinator import TranslatorExecutionCoordinator
from app.modules.translator.output import TranslatorOutputNames
from app.modules.translator.phrases import LongPhraseRules, Phrase, PhraseRules
from app.modules.translator.settings import TranslationRules, TranslatorSettings
from app.modules.translator.translation import (
    ANSWER_FORMAT,
    PhraseTranslator,
    TranslatedPhrase,
)
from app.modules.translator.video_input import TranslatorVideo
from app.providers.ollama_provider import OllamaProvider
from app.providers.ollama_settings import ollama_call_settings
from app.shared.operational_error import OperationalError, create_operational_error
from app.shared.prompt_library import PromptLibrary
from tests.translator_fakes import (
    DUBBING_RULES,
    PROFILES,
    VOICE_CONFIG,
    FakeDubber,
    FakeProbe,
    FakeVideoMaker,
)


PHRASE_RULES = PhraseRules((".", "?", "!"), ('"',), frozenset({"mr.", "sr."}), 0.8)
LONG_RULES = LongPhraseRules(8.0, 2.0, (",",), 0.3)
RULES = TranslationRules(
    context_phrases=1, max_attempts=3, min_ratio=0.6, max_ratio=2.5, slack_characters=20
)
AI_CONFIG = {
    "model": "test_model_base",
    "keep_alive": 0,
    "translator": {"model": "test_model", "think": False, "keep_alive": "5m"},
}
PHRASES = (
    Phrase(1, 0.0, 1.0, "Hello there."),
    Phrase(2, 1.2, 2.0, "How are you?"),
    Phrase(3, 2.5, 3.0, "Fine."),
)


def _answer(text):
    return json.dumps({"translation": text})


class FakeProvider:
    def __init__(self, *contents, unload_error=None):
        self.contents = list(contents)
        self.prompts = []
        self.policies = []
        self.unloads = 0
        self.unload_error = unload_error

    def generate_result(self, prompt, *, policy=None):
        self.prompts.append(prompt)
        self.policies.append(policy)
        return SimpleNamespace(content=self.contents.pop(0))

    def unload(self):
        self.unloads += 1
        if self.unload_error is not None:
            raise self.unload_error


def _translator(provider, rules=RULES, prompts=None):
    return PhraseTranslator(AI_CONFIG, rules, PHRASE_RULES, provider=provider, prompts=prompts)


def test_each_phrase_is_translated_with_its_context_and_its_times(capsys):
    provider = FakeProvider(_answer("Hola."), _answer("¿Qué tal?"), _answer("  Bien. "))
    translated, seconds = _translator(provider).translate(PHRASES)
    assert translated == (
        TranslatedPhrase(1, 0.0, 1.0, "Hello there.", "Hola.", 1),
        TranslatedPhrase(2, 1.2, 2.0, "How are you?", "¿Qué tal?", 1),
        TranslatedPhrase(3, 2.5, 3.0, "Fine.", "Bien.", 1),
    )
    assert seconds >= 0
    first, second, third = provider.prompts
    assert "FRASE A TRADUCIR:\nHello there." in first
    assert "CONTEXTO ANTERIOR (ya traducido):\n(ninguna)" in first
    assert "CONTEXTO POSTERIOR (sin traducir):\n- How are you?" in first
    assert "- Inglés: Hello there.\n  Español: Hola." in second
    assert "- Fine." in second
    assert "Fine." not in first  # context_phrases is 1
    assert "CONTEXTO POSTERIOR (sin traducir):\n(ninguna)" in third
    assert "- Inglés: How are you?\n  Español: ¿Qué tal?" in third
    assert "Hello there." not in third
    policy = provider.policies[0]
    assert policy.format == ANSWER_FORMAT
    assert policy.think is False
    assert policy.options is None
    assert provider.unloads == 1
    screen = capsys.readouterr().out
    assert "TRADUCIENDO AL ESPAÑOL (3 frases)..." in screen
    assert "Frase 2 de 3 traducida (" in screen
    assert "TRADUCCIÓN TERMINADA (" in screen


def test_the_translator_uses_the_model_and_keep_alive_of_its_section():
    translator = PhraseTranslator(AI_CONFIG, RULES, PHRASE_RULES)
    assert translator.model == "test_model"
    assert isinstance(translator.provider, OllamaProvider)
    assert translator.provider.model == "test_model"
    assert translator.provider.keep_alive == "5m"


@pytest.mark.parametrize(
    "bad, reason_text",
    [
        ("Hola amigo", "no es el JSON pedido."),
        (json.dumps({"translation": "Hola.", "extra": 1}), "no es el JSON pedido."),
        (json.dumps(["Hola."]), "no es el JSON pedido."),
        (json.dumps({"translation": 3}), "no es el JSON pedido."),
        (_answer("   "), "la traducción está vacía."),
        (_answer("Hola. ¿Qué tal?"), "tiene más frases que el original"),
        (_answer("Hola " * 20), "es mucho más larga que el original"),
    ],
)
def test_an_answer_that_is_not_that_one_phrase_is_asked_again(capsys, bad, reason_text):
    provider = FakeProvider(bad, _answer("Hola."))
    translated, _ = _translator(provider).translate(PHRASES[:1])
    assert translated[0].spanish == "Hola."
    assert translated[0].attempts == 2
    retry = provider.prompts[1]
    assert retry.startswith(provider.prompts[0])
    assert "CORRECCIÓN:\n- Tu respuesta anterior no vale: " + reason_text in retry
    assert "(intento 2 de 3)" in capsys.readouterr().out


def test_a_much_shorter_answer_is_asked_again():
    long_phrase = Phrase(1, 0.0, 9.0, "This is a rather long English phrase with many words in it.")
    provider = FakeProvider(_answer("Sí."), _answer("Esta es una frase inglesa bastante larga con muchas palabras."))
    translated, _ = _translator(provider).translate((long_phrase,))
    assert translated[0].attempts == 2
    assert "le falta una parte" in provider.prompts[1]


# T2 (case J6 of T1): Ollama translated the next phrase instead of this one.
J6_ENGLISH = (
    "Why he comes down the chimney is because this juice or this substance actually passes "
    "what's called the claustrum, which is where they got Santa Claus."
)
J6_WRONG = "Por eso baja por la chimenea y vuelve por la chimenea."
J6_GOOD = (
    "Si baja por la chimenea es porque este jugo o esta sustancia pasa por lo que se llama "
    "el claustro, que es de donde sacaron a Santa Claus."
)


def test_the_real_length_check_asks_again_for_the_j6_case():
    assert round(len(J6_WRONG) / len(J6_ENGLISH), 2) == 0.36
    provider = FakeProvider(_answer(J6_WRONG), _answer(J6_GOOD))
    rules = TranslatorSettings().translation_rules()
    translated, _ = _translator(provider, rules=rules).translate((Phrase(1, 0.0, 8.0, J6_ENGLISH),))
    assert translated[0].spanish == J6_GOOD
    assert translated[0].attempts == 2
    assert "le falta una parte" in provider.prompts[1]


@pytest.mark.parametrize(
    "english, spanish",
    [
        ("I haven't heard that,", "No he oído eso,"),
        ("but is that supposed to be a bad thing or a good thing?", "¿pero es algo malo o algo bueno?"),
        ("Absolutely, without any doubt.", "Sí."),
        ("OK.", "Vale."),
    ],
)
def test_the_real_length_check_lets_short_answers_through(english, spanish):
    provider = FakeProvider(_answer(spanish))
    rules = TranslatorSettings().translation_rules()
    translated, _ = _translator(provider, rules=rules).translate((Phrase(1, 0.0, 2.0, english),))
    assert (translated[0].spanish, translated[0].attempts) == (spanish, 1)


def test_the_margin_also_works_downwards():
    rules = TranslationRules(0, 3, 0.6, 2.5, 10)
    english = "x" * 100
    provider = FakeProvider(_answer("y" * 49), _answer("y" * 50))
    translated, _ = _translator(provider, rules=rules).translate((Phrase(1, 0.0, 2.0, english),))
    assert translated[0].attempts == 2


def test_a_phrase_without_a_valid_answer_stops_with_a_clear_error_and_frees_the_model():
    provider = FakeProvider(_answer("Hola. Adiós."), "x", _answer(""))
    with pytest.raises(OperationalError) as caught:
        _translator(provider).translate(PHRASES[:1])
    context = caught.value.context
    assert context.family == "VALIDATION"
    assert context.user_message == (
        "Ollama no dio una traducción válida de la frase 1 tras 3 intentos "
        "(la última respuesta, vacía): «Hello there.»."
    )
    assert "translation.max_attempts" in context.recommended_action
    assert len(provider.prompts) == 3
    assert provider.unloads == 1


def test_a_model_that_cannot_be_freed_is_only_a_warning(capsys):
    error = create_operational_error(
        family="EXTERNAL_SERVICE",
        user_message="No se pudo pedir a Ollama que libere el modelo.",
        recommended_action="Comprueba que Ollama esté en ejecución.",
        operation="x",
    )
    provider = FakeProvider(_answer("Hola."), unload_error=error)
    translated, _ = _translator(provider).translate(PHRASES[:1])
    assert translated[0].spanish == "Hola."
    assert (
        "ADVERTENCIA: No se pudo pedir a Ollama que libere el modelo. "
        "Comprueba que Ollama esté en ejecución." in capsys.readouterr().out
    )


@pytest.mark.parametrize(
    "english, spanish, accepted",
    [
        ("Mr. Smith left.", "El Sr. Smith se fue.", True),
        ("Hello.", "Hola, Sr. Pérez.", True),
        ("I... I don't know.", "Yo... no lo sé.", True),
        ("Well", "Bueno.", True),
        ('He said "no." Then left', 'Dijo "no." Luego se fue', True),
        ("He said no then left", 'Dijo "no." Luego se fue', False),
        ("Wait", "Espera... Ya.", False),
    ],
)
def test_sentence_breaks_count_only_marks_followed_by_more_text(english, spanish, accepted):
    provider = FakeProvider(_answer(spanish), _answer("Dijo que no y se fue"))
    translated, _ = _translator(provider).translate((Phrase(1, 0.0, 1.0, english),))
    assert (translated[0].attempts == 1) is accepted


def test_without_context_phrases_only_the_phrase_travels():
    rules = TranslationRules(0, 1, 0.3, 2.5, 20)
    provider = FakeProvider(_answer("Hola."), _answer("¿Qué tal?"))
    _translator(provider, rules).translate(PHRASES[:2])
    assert "(ninguna)" in provider.prompts[1]
    assert "Hola." not in provider.prompts[1]


# --- prompts -----------------------------------------------------------------------


def _copy_prompts(tmp_path, **changes):
    source = Path("prompts/translator")
    target = tmp_path / "prompts" / "translator"
    target.mkdir(parents=True)
    for path in source.iterdir():
        (target / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    for name, text in changes.items():
        if text is None:
            (target / name).unlink()
        else:
            (target / name).write_text(text, encoding="utf-8")
    return PromptLibrary(tmp_path / "prompts")


@pytest.mark.parametrize(
    "name, text",
    [
        ("phrase.txt", "Traduce {phrase}"),
        ("phrase.txt", "{context_before} {phrase} {context_after} {other}"),
        ("phrase_retry.txt", "Sin motivo"),
        ("context_before_line.txt", "{english}"),
        ("context_after_line.txt", "{english} {spanish}"),
        ("no_context.txt", ""),
        ("no_context.txt", None),
        ("retry_reasons.json", "[]"),
        ("retry_reasons.json", json.dumps({"not_json": "x"})),
    ],
)
def test_a_broken_prompt_is_a_config_error_before_ollama(tmp_path, name, text):
    provider = FakeProvider()
    translator = _translator(provider, prompts=_copy_prompts(tmp_path, **{name: text}))
    with pytest.raises(OperationalError) as caught:
        translator.prepare()
    assert caught.value.context.family == "CONFIG"
    assert provider.prompts == []


def test_the_real_prompts_are_complete():
    templates = _translator(FakeProvider()).prepare()
    assert templates["no_context"] == "(ninguna)"
    assert set(templates["reasons"]) == {"not_json", "empty", "more_sentences", "too_long", "too_short"}


# --- settings -------------------------------------------------------------------------


def _settings(tmp_path, translation):
    path = tmp_path / "translator.json"
    path.write_text(json.dumps({"translation": translation}), encoding="utf-8")
    return TranslatorSettings(path, project_root=tmp_path)


def _translation(**changes):
    document = {
        "context_phrases": 2,
        "max_attempts": 3,
        "length_check": {"min_ratio": 0.3, "max_ratio": 2.5, "slack_characters": 20},
    }
    for key, value in changes.items():
        if key in document["length_check"]:
            document["length_check"][key] = value
        else:
            document[key] = value
    return document


def test_the_translation_rules_come_from_the_settings(tmp_path):
    assert _settings(tmp_path, _translation()).translation_rules() == TranslationRules(2, 3, 0.3, 2.5, 20)
    assert TranslatorSettings().translation_rules() == TranslationRules(2, 3, 0.6, 2.5, 20)


@pytest.mark.parametrize(
    "changes, key",
    [
        ({"context_phrases": -1}, "translation.context_phrases"),
        ({"context_phrases": 1.5}, "translation.context_phrases"),
        ({"max_attempts": 0}, "translation.max_attempts"),
        ({"max_attempts": True}, "translation.max_attempts"),
        ({"min_ratio": -0.1}, "translation.length_check.min_ratio"),
        ({"min_ratio": "0.3"}, "translation.length_check.min_ratio"),
        ({"max_ratio": 0.3}, "translation.length_check.max_ratio"),
        ({"max_ratio": None}, "translation.length_check.max_ratio"),
        ({"slack_characters": -1}, "translation.length_check.slack_characters"),
        ({"slack_characters": 2.5}, "translation.length_check.slack_characters"),
    ],
)
def test_each_wrong_translation_rule_is_a_config_error(tmp_path, changes, key):
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, _translation(**changes)).translation_rules()
    context = caught.value.context
    assert context.family == "CONFIG"
    assert f"«{key}»" in context.user_message
    assert context.technical_metadata == {"key": key}


def test_a_missing_translation_rule_is_a_config_error(tmp_path):
    document = _translation()
    del document["length_check"]["slack_characters"]
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, document).translation_rules()
    assert "«translation.length_check.slack_characters»" in caught.value.context.user_message


# --- Ollama settings and unload ---------------------------------------------------------


def test_a_section_keep_alive_overrides_the_top_level_one():
    assert ollama_call_settings(AI_CONFIG, "translator").keep_alive == "5m"
    assert ollama_call_settings(AI_CONFIG, "script").keep_alive == 0
    assert ollama_call_settings(AI_CONFIG).keep_alive == 0
    assert ollama_call_settings({**AI_CONFIG, "translator": {"keep_alive": 0}}, "translator").keep_alive == 0


@pytest.mark.parametrize("value", [True, "", float("nan")])
def test_a_wrong_section_keep_alive_names_its_key(value):
    with pytest.raises(OperationalError) as caught:
        ollama_call_settings({"model": "m", "translator": {"keep_alive": value}}, "translator")
    assert caught.value.context.technical_metadata == {"key": "translator.keep_alive"}
    assert "«translator.keep_alive»" in caught.value.context.user_message


def test_the_real_ai_config_translates_with_qwen3_without_thinking():
    from app.shared.config_manager import ConfigManager

    settings = ollama_call_settings(ConfigManager().get_ai_config(), "translator")
    assert (settings.model, settings.think, settings.keep_alive) == ("qwen3:14b", False, "5m")
    # T2, part A (owner's choice): a low temperature, the steadiest of the four ways.
    assert dict(settings.options) == {"temperature": 0.2}


def test_the_translator_sends_the_options_of_its_section():
    provider = FakeProvider(_answer("Hola."))
    config = {**AI_CONFIG, "translator": {**AI_CONFIG["translator"], "options": {"temperature": 0.2}}}
    PhraseTranslator(config, RULES, PHRASE_RULES, provider=provider).translate(PHRASES[:1])
    assert dict(provider.policies[0].options) == {"temperature": 0.2}


def test_unload_asks_ollama_with_keep_alive_zero_and_no_time_limit(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr(requests, "post", fake_post)
    OllamaProvider("test_model", keep_alive="5m").unload()
    assert calls == [
        ("http://localhost:11434/api/generate", {"json": {"model": "test_model", "keep_alive": 0}})
    ]


def test_an_unload_that_fails_is_an_external_service_error(monkeypatch):
    def fake_post(url, **kwargs):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(OperationalError) as caught:
        OllamaProvider("test_model").unload()
    assert caught.value.context.family == "EXTERNAL_SERVICE"
    assert caught.value.context.user_message == "Ollama no está en ejecución."
    assert caught.value.context.recommended_action.endswith("\nDetalle de Ollama: down")


# --- coordinator --------------------------------------------------------------------------


def test_the_coordinator_reads_the_prompts_before_whisper_and_translates_every_phrase(tmp_path):
    order = []
    settings = SimpleNamespace(
        phrase_rules=lambda: PHRASE_RULES,
        long_phrase_rules=lambda: LONG_RULES,
        dubbing_rules=lambda: DUBBING_RULES,
        work_dir=lambda: tmp_path / "work",
        translation_rules=lambda: RULES,
        output_names=lambda: TranslatorOutputNames("_en.srt", "_es.srt", "_b.txt", "_v.mp3", "EN", "ES"),
    )

    class Translator:
        def prepare(self):
            order.append("prepare")

        def translate(self, phrases):
            order.append(("translate", phrases))
            return (TranslatedPhrase(1, 0.0, 0.4, "Hi.", "Hola.", 1),), 4.5

    def transcribe(path):
        order.append("whisper")
        from app.modules.subtitles.policies.timing import WordTiming

        return (WordTiming("Hi.", 0.0, 0.4),), 2.0

    result = TranslatorExecutionCoordinator(
        settings,
        SimpleNamespace(transcribe=transcribe),
        Translator(),
        dubber=FakeDubber(),
        voice_config=VOICE_CONFIG,
        video_maker=FakeVideoMaker(),
        profiles=PROFILES,
        media_probe=FakeProbe(1.0),
    ).run(
        route=SimpleNamespace(
            video=TranslatorVideo(tmp_path / "v.mp4", 1.0, 2, 4, 0), voice_config_id="test_voice"
        ),
        project=SimpleNamespace(base_path=tmp_path / "out", project_name="p", video_path=lambda: tmp_path / "out" / "video" / "p.mp4"),
    )
    assert order == ["prepare", "whisper", ("translate", (Phrase(1, 0.0, 0.4, "Hi."),))]
    assert result.translated == (TranslatedPhrase(1, 0.0, 0.4, "Hi.", "Hola.", 1),)
    assert (result.transcription_seconds, result.translation_seconds) == (2.0, 4.5)
