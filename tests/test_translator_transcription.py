"""TRADUCTOR, part B: Whisper in English and the words joined into phrases."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.subtitles.io.subtitle_builder import SubtitleBuilder
from app.modules.subtitles.io.whisper_settings import whisper_transcription_config
from app.modules.subtitles.policies.timing import WordTiming
from app.modules.translator.execution_coordinator import TranslatorExecutionCoordinator
from app.modules.translator.phrases import Phrase, PhraseRules, build_phrases
from app.modules.translator.settings import TranslatorSettings
from app.modules.translator.transcription import TranslatorTranscriber
from app.modules.translator.video_input import TranslatorVideo
from app.shared.operational_error import OperationalError, create_operational_error
from tests.translator_fakes import PROFILES, VOICE_CONFIG, FakeDubber, FakeProbe, FakeVideoMaker


RULES = PhraseRules(
    end_marks=(".", "?", "!"),
    closing_marks=('"', "»"),
    no_cut_words=frozenset({"mr.", "dr."}),
    pause_seconds=0.8,
)


def _words(*items):
    return tuple(WordTiming(text, start, end) for text, start, end in items)


def _settings(tmp_path, document):
    path = tmp_path / "config" / "translator.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return TranslatorSettings(path, project_root=tmp_path)


def _phrases_document(**changes):
    phrases = {
        "end_marks": [".", "?", "!"],
        "closing_marks": ['"'],
        "no_cut_words": ["Mr."],
        "pause_seconds": 0.8,
    }
    phrases.update(changes)
    return {"phrases": phrases}


def _config_error(call):
    with pytest.raises(OperationalError) as caught:
        call()
    assert caught.value.context.family == "CONFIG"
    return caught.value.context


# --- phrases ------------------------------------------------------------------


def test_words_are_cut_into_phrases_at_the_end_marks():
    words = _words(
        ("Hello", 0.0, 0.4), ("there.", 0.5, 0.9),
        ("How", 1.0, 1.2), ("are", 1.2, 1.3), ("you?", 1.3, 1.6),
        ("Great!", 1.7, 2.0), ("Bye", 2.1, 2.5),
    )
    assert build_phrases(words, RULES) == (
        Phrase(1, 0.0, 0.9, "Hello there."),
        Phrase(2, 1.0, 1.6, "How are you?"),
        Phrase(3, 1.7, 2.0, "Great!"),
        Phrase(4, 2.1, 2.5, "Bye"),
    )


def test_a_closing_mark_after_the_end_mark_still_ends_the_phrase():
    words = _words(('"Yes."', 0.0, 0.3), ("Then", 0.4, 0.6), ('«no!»"', 0.6, 0.9), ("ok", 1.0, 1.1))
    assert [phrase.text for phrase in build_phrases(words, RULES)] == ['"Yes."', 'Then «no!»"', "ok"]


def test_a_closing_mark_without_an_end_mark_does_not_cut():
    words = _words(('"Yes"', 0.0, 0.3), ("then.", 0.4, 0.6))
    assert [phrase.text for phrase in build_phrases(words, RULES)] == ['"Yes" then.']


def test_the_no_cut_words_do_not_end_a_phrase_whatever_their_case():
    words = _words(("Mr.", 0.0, 0.2), ("Smith", 0.2, 0.5), ("and", 0.5, 0.6), ("DR.", 0.6, 0.8), ("Who.", 0.8, 1.0))
    assert build_phrases(words, RULES) == (Phrase(1, 0.0, 1.0, "Mr. Smith and DR. Who."),)


def test_a_long_pause_ends_the_phrase_and_a_shorter_one_does_not():
    words = _words(("one", 0.0, 0.5), ("two", 1.3, 1.6), ("three", 2.39, 2.6))
    assert build_phrases(words, RULES) == (
        Phrase(1, 0.0, 0.5, "one"),
        Phrase(2, 1.3, 2.6, "two three"),
    )


def test_no_words_give_no_phrases():
    assert build_phrases((), RULES) == ()


# --- settings -------------------------------------------------------------------


def test_the_phrase_rules_come_from_the_settings(tmp_path):
    rules = _settings(tmp_path, _phrases_document(no_cut_words=[" Mr. ", "DR."])).phrase_rules()
    assert rules == PhraseRules((".", "?", "!"), ('"',), frozenset({"mr.", "dr."}), 0.8)
    empty = _settings(tmp_path, _phrases_document(closing_marks=[], no_cut_words=[])).phrase_rules()
    assert empty.closing_marks == () and empty.no_cut_words == frozenset()


@pytest.mark.parametrize(
    "changes, key",
    [
        ({"pause_seconds": 0}, "phrases.pause_seconds"),
        ({"pause_seconds": -1}, "phrases.pause_seconds"),
        ({"pause_seconds": True}, "phrases.pause_seconds"),
        ({"pause_seconds": "0.8"}, "phrases.pause_seconds"),
        ({"pause_seconds": float("inf")}, "phrases.pause_seconds"),
        ({"end_marks": []}, "phrases.end_marks"),
        ({"end_marks": "."}, "phrases.end_marks"),
        ({"end_marks": [".", " "]}, "phrases.end_marks"),
        ({"closing_marks": [3]}, "phrases.closing_marks"),
        ({"no_cut_words": None}, "phrases.no_cut_words"),
    ],
)
def test_each_wrong_phrase_rule_is_a_config_error(tmp_path, changes, key):
    context = _config_error(_settings(tmp_path, _phrases_document(**changes)).phrase_rules)
    assert f"«{key}»" in context.user_message
    assert context.technical_metadata == {"key": key}


@pytest.mark.parametrize("missing", ["end_marks", "closing_marks", "no_cut_words", "pause_seconds"])
def test_each_missing_phrase_rule_is_a_config_error(tmp_path, missing):
    document = _phrases_document()
    del document["phrases"][missing]
    context = _config_error(_settings(tmp_path, document).phrase_rules)
    assert f"«phrases.{missing}»" in context.user_message


@pytest.mark.parametrize("value", [None, "", 7, ["English"]])
def test_a_wrong_source_language_is_a_config_error(tmp_path, value):
    document = {} if value is None else {"source_language": value}
    context = _config_error(_settings(tmp_path, document).source_language)
    assert "«source_language»" in context.user_message


@pytest.mark.parametrize("value", [None, "", "/tmp/x", "..", "."])
def test_a_work_folder_outside_the_project_is_a_config_error(tmp_path, value):
    document = {} if value is None else {"work_dir": value}
    context = _config_error(_settings(tmp_path, document).work_dir)
    assert "«work_dir»" in context.user_message


def test_the_real_settings_transcribe_english_in_tmp():
    settings = TranslatorSettings()
    assert settings.source_language() == "English"
    assert settings.work_dir() == Path.cwd() / "tmp" / "translator"
    rules = settings.phrase_rules()
    assert rules.end_marks == (".", "?", "!")
    assert "mr." in rules.no_cut_words
    assert rules.pause_seconds == 0.8


# --- transcription ----------------------------------------------------------------


class FakePreparation:
    def __init__(self, words=None, error=None):
        self.words = words or _words(("Hi.", 0.0, 0.5))
        self.error = error
        self.calls = []

    def prepare(self, *, media_path, working_directory):
        self.calls.append((media_path, Path(working_directory)))
        assert Path(working_directory).is_dir()
        (Path(working_directory) / "source_audio.wav").write_bytes(b"x")
        if self.error is not None:
            raise self.error
        return SimpleNamespace(timing=SimpleNamespace(words=self.words))


def test_the_transcription_works_in_its_own_folder_and_removes_it(tmp_path, capsys):
    settings = _settings(tmp_path, {"work_dir": "tmp/test_work", "source_language": "English"})
    preparation = FakePreparation()
    words, seconds = TranslatorTranscriber(settings, preparation).transcribe(tmp_path / "v.mp4")
    assert words == preparation.words
    assert seconds >= 0
    media, folder = preparation.calls[0]
    assert media == tmp_path / "v.mp4"
    assert folder.parent == tmp_path / "tmp" / "test_work"
    assert folder.name.startswith("run_")
    assert not folder.exists()
    assert list((tmp_path / "tmp" / "test_work").iterdir()) == []
    screen = capsys.readouterr().out
    assert "TRANSCRIBIENDO EL INGLÉS..." in screen
    assert "INGLÉS TRANSCRITO: 1 palabras (" in screen


def test_whisper_without_usable_words_is_a_clear_error(tmp_path):
    settings = _settings(tmp_path, {"work_dir": "tmp/test_work", "source_language": "English"})
    preparation = FakePreparation(error=RuntimeError("Whisper no produjo word timestamps utilizables."))
    with pytest.raises(OperationalError) as caught:
        TranslatorTranscriber(settings, preparation).transcribe(tmp_path / "TEST.mp4")
    context = caught.value.context
    assert context.family == "SUBTITLES"
    assert context.user_message == "Whisper no sacó ninguna palabra del audio de «TEST.mp4»."
    assert isinstance(caught.value.__cause__, RuntimeError)
    assert list((tmp_path / "tmp" / "test_work").iterdir()) == []


def test_an_operational_error_of_whisper_goes_up_unchanged(tmp_path):
    settings = _settings(tmp_path, {"work_dir": "tmp/test_work", "source_language": "English"})
    error = create_operational_error(
        family="FFMPEG", user_message="x", recommended_action="y", operation="z"
    )
    with pytest.raises(OperationalError) as caught:
        TranslatorTranscriber(settings, FakePreparation(error=error)).transcribe(tmp_path / "v.mp4")
    assert caught.value is error


def test_the_translator_whisper_speaks_the_source_language_with_the_whisper_model(tmp_path):
    settings = _settings(tmp_path, {"source_language": "test_language"})
    service = TranslatorTranscriber(settings).preparation_service()
    config = service.subtitle_builder.transcription_config
    base = whisper_transcription_config()
    assert config.language == "test_language"
    assert (config.model, config.device) == (base.model, base.device)
    assert config == type(base)(**{**base.__dict__, "language": "test_language"})
    # GUION and STUDIO keep the language of config/whisper.json.
    assert SubtitleBuilder().transcription_config.language == base.language == "Spanish"


# --- coordinator --------------------------------------------------------------------


def test_the_coordinator_turns_the_transcription_into_phrases(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    document = _phrases_document()
    document["long_phrases"] = {
        "max_seconds": 8, "min_part_seconds": 2, "split_marks": [","], "pause_seconds": 0.3
    }
    document["dubbing"] = {"max_speed": 1.25, "background_volume": 0.08, "sample_rate_hz": 16000}
    document["work_dir"] = "tmp/work"
    document["output"] = {
        "source_subtitles_suffix": "_en.srt",
        "translated_subtitles_suffix": "_es.srt",
        "bilingual_text_suffix": "_b.txt",
        "voice_suffix": "_v.mp3",
        "source_label": "EN",
        "translated_label": "ES",
    }
    settings = _settings(tmp_path, document)
    words = _words(("Hello.", 0.0, 0.5), ("Bye", 0.6, 0.9))
    transcriber = SimpleNamespace(transcribe=lambda path: (words, 3.25))
    translator = SimpleNamespace(prepare=lambda: None, translate=lambda phrases: ((), 0.0))
    video = TranslatorVideo(tmp_path / "v.mp4", 1.0, 2, 4, 0)
    project = SimpleNamespace(
        base_path=tmp_path / "output" / "test_project",
        project_name="test_project",
        video_path=lambda: tmp_path / "output" / "test_project" / "video" / "test_project.mp4",
    )
    result = TranslatorExecutionCoordinator(
        settings,
        transcriber,
        translator,
        dubber=FakeDubber(),
        voice_config=VOICE_CONFIG,
        video_maker=FakeVideoMaker(),
        profiles=PROFILES,
        media_probe=FakeProbe(video.duration),
    ).run(route=SimpleNamespace(video=video, voice_config_id="test_voice"), project=project)
    assert result.video == video
    assert result.word_count == 2
    assert result.phrases == (Phrase(1, 0.0, 0.5, "Hello."), Phrase(2, 0.6, 0.9, "Bye"))
    assert result.split_count == 0
    assert result.transcription_seconds == 3.25
    assert project.base_path.is_dir()
