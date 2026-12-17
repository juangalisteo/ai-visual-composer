"""TRADUCTOR, part D: the files in output/<proyecto>/ and the summary."""

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import main
from app.cli.translator_summary import print_translator_summary
from app.core.execution_request import (
    ApplicationExecutionRequest,
    TranslatorExecutionRequest,
)
from app.managers.project_manager import ProjectManager
from app.modules.subtitles.policies.timing import WordTiming
from app.modules.translator.execution_coordinator import (
    TranslatorExecutionCoordinator,
    TranslatorResult,
)
from app.modules.translator.output import (
    TranslatorOutputNames,
    TranslatorOutputPaths,
    bilingual_text,
    output_paths,
    srt_text,
    srt_time,
    write_translation,
)
from app.modules.translator.dubbing import DubbedPhrase, DubbingResult, DubTimeline
from app.modules.translator.final_video import FinalVideoResult
from app.modules.translator.phrases import LongPhraseRules, Phrase, PhraseRules
from app.modules.translator.settings import TranslatorFormat, TranslatorSettings
from app.modules.translator.translation import TranslatedPhrase
from app.modules.translator.video_input import TranslatorVideo
from app.shared.operational_error import OperationalError, create_operational_error
from tests.translator_fakes import (
    DUBBING_RULES,
    PROFILES,
    VOICE_CONFIG,
    FakeDubber,
    FakeProbe,
    FakeVideoMaker,
)


NAMES = TranslatorOutputNames(
    "_test_en.srt",
    "_test_es.srt",
    "_test_both.txt",
    "_test_voice.mp3",
    "Inglés",
    "Español",
)
TRANSLATED = (
    TranslatedPhrase(1, 0.0, 1.5, "Hello there.", "Hola.", 1),
    TranslatedPhrase(2, 61.25, 63.0004, "How are you?", "¿Qué tal?", 2),
)


# --- formats ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "seconds, text",
    [
        (0, "00:00:00,000"),
        (1.5, "00:00:01,500"),
        (62.3456, "00:01:02,346"),
        (3725.0004, "01:02:05,000"),
        (59.9996, "00:01:00,000"),
        (-1, "00:00:00,000"),
    ],
)
def test_srt_times(seconds, text):
    assert srt_time(seconds) == text


def test_the_srt_has_one_numbered_cue_per_phrase():
    assert srt_text([(0.0, 1.5, "Hola."), (61.25, 63.0, "¿Qué tal?")]) == (
        "1\n00:00:00,000 --> 00:00:01,500\nHola.\n"
        "\n"
        "2\n00:01:01,250 --> 00:01:03,000\n¿Qué tal?\n"
    )
    assert srt_text([]) == ""


def test_the_bilingual_text_puts_each_phrase_in_both_languages():
    assert bilingual_text(TRANSLATED, NAMES) == (
        "1 · 00:00:00,000 → 00:00:01,500\n"
        "Inglés:  Hello there.\n"
        "Español: Hola.\n"
        "\n"
        "2 · 00:01:01,250 → 00:01:03,000\n"
        "Inglés:  How are you?\n"
        "Español: ¿Qué tal?\n"
    )


def test_the_files_take_the_project_name_and_their_suffix(tmp_path):
    project = SimpleNamespace(base_path=tmp_path / "out" / "p", project_name="p")
    assert output_paths(project, NAMES) == TranslatorOutputPaths(
        tmp_path / "out" / "p" / "p_test_en.srt",
        tmp_path / "out" / "p" / "p_test_es.srt",
        tmp_path / "out" / "p" / "p_test_both.txt",
        tmp_path / "out" / "p" / "p_test_voice.mp3",
    )


def test_the_files_are_utf8_with_lf_and_leave_no_temporary(tmp_path):
    paths = TranslatorOutputPaths(
        tmp_path / "a" / "en.srt",
        tmp_path / "a" / "es.srt",
        tmp_path / "a" / "b.txt",
        tmp_path / "a" / "v.mp3",
    )
    write_translation(paths, TRANSLATED, NAMES)
    data = paths.translated_subtitles.read_bytes()
    assert b"\r" not in data
    assert data.decode("utf-8").startswith("1\n00:00:00,000 --> 00:00:01,500\nHola.\n")
    assert sorted(path.name for path in (tmp_path / "a").iterdir()) == [
        "b.txt",
        "es.srt",
    ]


# --- settings --------------------------------------------------------------------------


def _settings(tmp_path, output):
    path = tmp_path / "translator.json"
    path.write_text(json.dumps({"output": output}), encoding="utf-8")
    return TranslatorSettings(path, project_root=tmp_path)


def _output(**changes):
    document = {
        "source_subtitles_suffix": "_en.srt",
        "translated_subtitles_suffix": "_es.srt",
        "bilingual_text_suffix": "_bilingue.txt",
        "voice_suffix": "_voz_es.mp3",
        "source_label": "Inglés",
        "translated_label": "Español",
    }
    document.update(changes)
    return {key: value for key, value in document.items() if value is not ...}


def test_the_real_output_names():
    assert TranslatorSettings().output_names() == TranslatorOutputNames(
        "_en.srt", "_es.srt", "_bilingue.txt", "_voz_es.mp3", "Inglés", "Español"
    )


@pytest.mark.parametrize(
    "changes, key",
    [
        ({"source_subtitles_suffix": ...}, "output.source_subtitles_suffix"),
        ({"source_subtitles_suffix": " "}, "output.source_subtitles_suffix"),
        (
            {"translated_subtitles_suffix": "sub/_es.srt"},
            "output.translated_subtitles_suffix",
        ),
        ({"bilingual_text_suffix": "a\\b.txt"}, "output.bilingual_text_suffix"),
        ({"bilingual_text_suffix": "_en.srt"}, "output.bilingual_text_suffix"),
        (
            {"translated_subtitles_suffix": "_en.srt"},
            "output.translated_subtitles_suffix",
        ),
        ({"source_label": ""}, "output.source_label"),
        ({"translated_label": ...}, "output.translated_label"),
        ({"translated_label": 3}, "output.translated_label"),
    ],
)
def test_each_wrong_output_setting_is_a_config_error(tmp_path, changes, key):
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, _output(**changes)).output_names()
    context = caught.value.context
    assert context.family == "CONFIG"
    assert f"«{key}»" in context.user_message
    assert context.technical_metadata == {"key": key}


# --- coordinator --------------------------------------------------------------------------


class Settings:
    def phrase_rules(self):
        return PhraseRules((".", "?", "!"), (), frozenset(), 0.8)

    def long_phrase_rules(self):
        return LongPhraseRules(8.0, 2.0, (",",), 0.3)

    def output_names(self):
        return NAMES

    def dubbing_rules(self):
        return DUBBING_RULES

    def work_dir(self):
        return self.root / "tmp" / "work"


def _run(tmp_path, translate, probe=None):
    words = (
        WordTiming("Hello", 0.0, 0.5),
        WordTiming("there.", 0.6, 1.5),
        WordTiming("Bye.", 2.0, 2.4),
    )
    translator = SimpleNamespace(prepare=lambda: None, translate=translate)
    project = SimpleNamespace(
        base_path=tmp_path / "output" / "p",
        project_name="p",
        video_path=lambda: tmp_path / "output" / "p" / "video" / "p.mp4",
    )
    video = TranslatorVideo(tmp_path / "v.mp4", 3.0, 720, 1280, 0)
    settings = Settings()
    settings.root = tmp_path
    return TranslatorExecutionCoordinator(
        settings,
        SimpleNamespace(transcribe=lambda path: (words, 1.0)),
        translator,
        dubber=FakeDubber(),
        voice_config=VOICE_CONFIG,
        video_maker=FakeVideoMaker(),
        profiles=PROFILES,
        media_probe=probe or FakeProbe(video.duration),
    ).run(
        route=SimpleNamespace(video=video, voice_config_id="test_voice"),
        project=project,
    ), project


def test_the_coordinator_writes_the_two_srt_and_the_bilingual_text(tmp_path):
    def translate(phrases):
        return tuple(
            TranslatedPhrase(
                item.index, item.start, item.end, item.text, f"ES {item.index}", 1
            )
            for item in phrases
        ), 2.0

    result, project = _run(tmp_path, translate)
    folder = project.base_path
    assert result.paths.source_subtitles == folder / "p_test_en.srt"
    assert (folder / "p_test_en.srt").read_text(encoding="utf-8") == (
        "1\n00:00:00,000 --> 00:00:01,500\nHello there.\n\n2\n00:00:02,000 --> 00:00:02,400\nBye.\n"
    )
    assert (folder / "p_test_es.srt").read_text(encoding="utf-8") == (
        "1\n00:00:00,000 --> 00:00:01,500\nES uno\n\n2\n00:00:02,000 --> 00:00:02,400\nES dos\n"
    )
    assert "Español: ES dos" in (folder / "p_test_both.txt").read_text(encoding="utf-8")
    assert result.phrases == (
        Phrase(1, 0.0, 1.5, "Hello there."),
        Phrase(2, 2.0, 2.4, "Bye."),
    )
    assert result.voice_name == "Test voice"
    assert result.dubbing.voice_path == folder / "p_test_voice.mp3"
    assert result.final_video.video_path == folder / "video" / "p.mp4"
    # The dubbing works in its own folder of work_dir, removed at the end.
    assert list((tmp_path / "tmp" / "work").iterdir()) == []


def test_the_english_srt_stays_when_the_translation_stops(tmp_path):
    error = create_operational_error(
        family="VALIDATION", user_message="x", recommended_action="y", operation="z"
    )

    def translate(phrases):
        raise error

    with pytest.raises(OperationalError):
        _run(tmp_path, translate)
    folder = tmp_path / "output" / "p"
    assert sorted(path.name for path in folder.iterdir()) == ["p_test_en.srt"]


# --- summary --------------------------------------------------------------------------------


def _request(tmp_path):
    video = TranslatorVideo(Path("input/traductor/TEST.mp4"), 50.525, 720, 1280, 0)
    return ApplicationExecutionRequest(
        project_name="test_project",
        overwrite_project=False,
        operational_profile_key=None,
        subtitle_profile_key=None,
        route=TranslatorExecutionRequest("test_tall", video, True, "test_voice"),
    ), video


def _result(video):
    return TranslatorResult(
        video=video,
        word_count=120,
        phrases=(Phrase(1, 0, 1, "a"), Phrase(2, 1, 2, "b")),
        split_count=1,
        translated=TRANSLATED,
        transcription_seconds=12.5,
        translation_seconds=65.25,
        paths=TranslatorOutputPaths(
            Path("o/p_en.srt"), Path("o/p_es.srt"), Path("o/p_b.txt"), Path("o/p_v.mp3")
        ),
        voice_name="Test voice",
        dubbing=DubbingResult(
            timeline=DubTimeline(
                (
                    DubbedPhrase(1, 0.0, 0.0, 1.9, 1.18, "Hola."),
                    DubbedPhrase(2, 1.5, 1.9, 51.75, 1.0, "¿Qué tal?"),
                ),
                50.525,
            ),
            voice_path=Path("o/p_v.mp3"),
            mix_path=Path("tmp/mix.wav"),
            voice_seconds=40.5,
            audio_seconds=2.25,
        ),
        final_video=FinalVideoResult(
            video_path=Path("o/video/p.mp4"),
            duration=51.75,
            render_seconds=30.5,
            subtitle_path=Path("o/subtitles/p.srt"),
            painted_subtitle_path=Path("o/subtitles/p_word_by_word.srt"),
            subtitle_profile_name="Palabra única",
        ),
    )


def test_the_summary_has_the_common_block_with_the_translator_lines(tmp_path, capsys):
    request, video = _request(tmp_path)
    settings = SimpleNamespace(
        formats=lambda: (TranslatorFormat("test_tall", "Alto", "portrait"),)
    )
    print_translator_summary(request, _result(video), 80.0, settings=settings)
    screen = capsys.readouterr().out
    lines = [line for line in screen.splitlines() if re.match(r"^\S.*?\.{2,} \S", line)]
    assert lines == [
        "Proyecto................... test_project",
        "Formato.................... Alto",
        f"Video fuente............... {Path('input/traductor/TEST.mp4')}",
        "Tamaño..................... 720 × 1280",
        "Duración vídeo............. 50,52 s",
        "Frases..................... 2",
        "Frases partidas............ 1",
        "Palabras (inglés).......... 120",
        "Frases repetidas a Ollama.. 1",
        "Voz........................ Test voice",
        "Subtítulos................. Palabra única",
        "Frases aceleradas.......... 1",
        "Frases desplazadas......... 1",
        "Segundos añadidos.......... 1,23 s",
        f"SRT inglés................. {Path('o/p_en.srt')}",
        f"SRT español................ {Path('o/p_es.srt')}",
        f"Texto bilingüe............. {Path('o/p_b.txt')}",
        f"Voz en español............. {Path('o/p_v.mp3')}",
        f"SRT pintado................ {Path('o/subtitles/p_word_by_word.srt')}",
        f"Video final................ {Path('o/video/p.mp4')}",
        "Duración final............. 51,75 s",
        "Estado final............... TRADUCTOR COMPLETADO",
        "Transcripción (Whisper).... 12,50 s",
        "Traducción (Ollama)........ 1 min 5,25 s",
        "Voz en español............. 40,50 s",
        "Audio doblado.............. 2,25 s",
        "Render STUDIO.............. 30,50 s",
        "Tiempo total............... 1 min 20,00 s",
    ]
    assert "RESUMEN DEL PIPELINE" in screen


def test_the_summary_names_the_real_format_by_its_menu_name(tmp_path, capsys):
    request, video = _request(tmp_path)
    request = ApplicationExecutionRequest(
        project_name="test_project",
        overwrite_project=False,
        operational_profile_key=None,
        subtitle_profile_key=None,
        route=TranslatorExecutionRequest("horizontal", video, True, "test_voice"),
    )
    print_translator_summary(request, _result(video), 1.0)
    assert "Formato.................... Horizontal" in capsys.readouterr().out


def test_main_prints_the_translator_summary_after_the_run(tmp_path, capsys):
    request, video = _request(tmp_path)
    with (
        patch("main.RunController") as controller_class,
        patch("main.run_application", return_value=_result(video)),
        patch("main.OutputManager"),
        patch("main.ProjectManager", return_value=ProjectManager("test_project")),
    ):
        controller_class.return_value.run.return_value = request
        assert main.main() == 0
    screen = capsys.readouterr().out
    assert "Estado final............... TRADUCTOR COMPLETADO" in screen
    assert "Frases..................... 2" in screen
