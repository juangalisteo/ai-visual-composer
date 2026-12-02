"""The time of each word beside a Whisper SRT, used by SRT + VIDEO (J3b).

SOLO VIDEO and EXPORTAR SRT · TRANSCRIBIR save it; SRT + VIDEO lights up the
word that sounds with it. The SRT itself is painted as it is (AGENTS.md §8):
a line whose words changed keeps the split by letters, with a warning.
"""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.studio.execution_coordinator import StudioExecutionCoordinator
from app.modules.studio.input_preparation import StudioInputMode
from app.modules.studio.profile import StudioPreparation
from app.modules.studio.render_service import StudioRenderResult
from app.modules.studio.studio_settings import word_times_file_suffix
from app.modules.studio.word_times import StudioWordTimes
from app.modules.subtitles.policies.timing import (
    SpeechSegment,
    SubtitleTiming,
    WordTiming,
)
from app.modules.video.config.loaders.subtitle_loader import SubtitleConfigLoader
from app.modules.video.subtitles.ass_subtitle_builder import AssSubtitleBuilder
from app.shared.operational_error import OperationalError
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent

SUFFIX = "_test_words.json"
WORDS = (
    ("La", 0.0, 0.35),
    ("Biblia", 0.99, 1.4),
    ("es", 1.4, 1.52),
    ("un", 1.52, 1.62),
    ("manual", 1.62, 2.1),
)
SRT = (
    "1\n00:00:00,000 --> 00:00:01,400\nLA BIBLIA\n\n"
    "2\n00:00:01,400 --> 00:00:02,100\nES UN MANUAL\n"
)


def _timing(words=WORDS):
    timed = tuple(WordTiming(text, start, end) for text, start, end in words)
    return SubtitleTiming(
        source="whisper",
        segments=(SpeechSegment(timed[0].start, timed[-1].end, timed),),
    )


def _style(**overrides):
    style = {
        "font": "anton",
        "font_size": 20,
        "bold": False,
        "primary_colour": "&H004DE1FF",
        "secondary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "border_style": 1,
        "outline": 1,
        "shadow": 0,
        "alignment": 2,
        "margin_v": 50,
        "offset": 0.0,
        "dynamic": True,
        "word_effect": "highlight_in_sentence",
    }
    style.update(overrides)
    return {key: value for key, value in style.items() if value is not None}


def _profile(**overrides):
    return SimpleNamespace(render_style=_style(**overrides), cue_policy={})


class _Warnings(list):
    def __call__(self, message):
        self.append(message)


def _word_times(warnings=None):
    return StudioWordTimes(SUFFIX, writer=warnings if warnings is not None else _Warnings())


def _srt(tmp_path, content=SRT, name="test_project_three_two_words.srt"):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


# --- config ---------------------------------------------------------------

def test_the_project_config_declares_the_suffix():
    assert word_times_file_suffix() == "_palabras.json"


@pytest.mark.parametrize(
    "document",
    (
        pytest.param({}, id="sin_word_times"),
        pytest.param({"word_times": {}}, id="sin_file_suffix"),
        pytest.param({"word_times": {"file_suffix": 3}}, id="no_texto"),
        pytest.param({"word_times": {"file_suffix": ""}}, id="vacio"),
        pytest.param({"word_times": {"file_suffix": "_palabras.txt"}}, id="no_json"),
        pytest.param({"word_times": {"file_suffix": "dir/_palabras.json"}}, id="carpeta"),
        pytest.param({"word_times": {"file_suffix": "..\\_palabras.json"}}, id="carpeta_windows"),
        pytest.param({"word_times": {"file_suffix": "_mis palabras.json"}}, id="espacio"),
    ),
)
def test_a_bad_suffix_is_a_config_error(tmp_path, document):
    path = tmp_path / "studio.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(OperationalError) as captured:
        word_times_file_suffix(path)
    context = captured.value.context
    assert context.family == "CONFIG"
    assert "word_times.file_suffix" in context.user_message + context.recommended_action
    assert "«_palabras.json»" in context.recommended_action


# --- save and load --------------------------------------------------------

def test_the_file_goes_beside_the_srt_with_the_suffix(tmp_path):
    word_times = _word_times()
    assert word_times.path_for(tmp_path / "proyecto.srt") == tmp_path / f"proyecto{SUFFIX}"
    assert word_times.path_for(tmp_path / "proyecto_word_by_word.srt") == (
        tmp_path / f"proyecto_word_by_word{SUFFIX}"
    )


def test_save_writes_every_word_and_load_reads_them_back(tmp_path):
    srt = _srt(tmp_path)
    word_times = _word_times()
    timing = _timing(WORDS[:1] + (("Biblia", 0.990000001, 1.3996),) + WORDS[2:])
    path = word_times.save(timing, srt)
    assert path == tmp_path / f"test_project_three_two_words{SUFFIX}"
    assert sorted(item.name for item in tmp_path.iterdir()) == sorted([srt.name, path.name])
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["source"] == "whisper"
    assert document["words"][1] == {"text": "Biblia", "start": 0.99, "end": 1.4}
    loaded = word_times.load(srt)
    assert [(word.text, word.start, word.end) for word in loaded.words] == list(WORDS)
    assert loaded.is_usable()


def test_without_the_file_nothing_is_loaded_and_nothing_is_said(tmp_path):
    warnings = _Warnings()
    assert _word_times(warnings).load(_srt(tmp_path)) is None
    assert warnings == []


@pytest.mark.parametrize(
    "content",
    (
        pytest.param("{", id="json_roto"),
        pytest.param("[]", id="no_objeto"),
        pytest.param('{"words": {}}', id="words_no_lista"),
        pytest.param('{"words": []}', id="sin_palabras"),
        pytest.param('{"words": [{"text": "la", "start": 1.0}]}', id="sin_end"),
        pytest.param('{"words": [{"text": "la", "start": 1.0, "end": 0.5}]}', id="end_antes"),
        pytest.param(
            '{"words": [{"text": "la", "start": 1.0, "end": 2.0}, {"text": "b", "start": 0.0, "end": 0.5}]}',
            id="desordenadas",
        ),
        pytest.param('{"words": [{"text": "la", "start": "x", "end": 1}]}', id="no_numero"),
        pytest.param('{"words": [3]}', id="palabra_no_objeto"),
    ),
)
def test_a_file_that_cannot_be_read_warns_and_keeps_the_letters(tmp_path, content):
    srt = _srt(tmp_path)
    (tmp_path / f"test_project_three_two_words{SUFFIX}").write_text(content, encoding="utf-8")
    warnings = _Warnings()
    assert _word_times(warnings).load(srt) is None
    assert warnings == [
        f"No se pudo leer «test_project_three_two_words{SUFFIX}»: la palabra que "
        "suena se reparte por letras en todas las líneas."
    ]


# --- SRT + VIDEO ----------------------------------------------------------

def test_matching_lines_use_the_word_times_without_a_warning(tmp_path):
    srt = _srt(tmp_path)
    warnings = _Warnings()
    word_times = _word_times(warnings)
    word_times.save(_timing(), srt)
    timing = word_times.for_srt_video(srt, srt, _profile())
    assert [word.text for word in timing.words] == [word[0] for word in WORDS]
    assert warnings == []


@pytest.mark.parametrize(
    ("painted", "message"),
    (
        (
            SRT.replace("LA BIBLIA", "LA BIBLIOTECA"),
            "1 línea del SRT no coincide con «test_project_three_two_words"
            f"{SUFFIX}»: en ella la palabra que suena se reparte por letras.",
        ),
        (
            SRT.replace("LA BIBLIA", "BIBLIA").replace("ES UN MANUAL", "ES MANUAL"),
            "2 líneas del SRT no coinciden con «test_project_three_two_words"
            f"{SUFFIX}»: en ellas la palabra que suena se reparte por letras.",
        ),
    ),
)
def test_a_corrected_line_warns_how_many_keep_the_letters(tmp_path, painted, message):
    source = _srt(tmp_path)
    painted_path = _srt(tmp_path, painted, "test_project_pintado.srt")
    warnings = _Warnings()
    word_times = _word_times(warnings)
    word_times.save(_timing(), source)
    assert word_times.for_srt_video(source, painted_path, _profile()) is not None
    assert warnings == [message]


@pytest.mark.parametrize(
    "overrides",
    (
        pytest.param({"word_effect": None}, id="sin_efecto"),
        pytest.param({"word_effect": "none"}, id="efecto_none"),
        pytest.param({"word_effect": None, "cue_effect": "gravity_drop"}, id="efecto_de_linea"),
        pytest.param({"word_effect": None, "dynamic": False}, id="estatico"),
    ),
)
def test_profiles_that_do_not_light_up_a_word_get_no_times(tmp_path, overrides):
    srt = _srt(tmp_path)
    warnings = _Warnings()
    word_times = _word_times(warnings)
    word_times.save(_timing(), srt)
    assert word_times.for_srt_video(srt, _srt(tmp_path, "x", "otro.srt"), _profile(**overrides)) is None
    assert warnings == []


def test_without_the_file_the_profile_is_not_even_read(tmp_path):
    srt = _srt(tmp_path)
    assert _word_times().for_srt_video(srt, srt, object()) is None


def test_the_builder_counts_the_lines_the_times_do_not_fit(tmp_path):
    builder = AssSubtitleBuilder()
    timing = _timing()
    assert builder.cues_without_word_times(_srt(tmp_path), timing) == 0
    changed = SRT.replace("ES UN MANUAL", "ES UN LIBRO")
    assert builder.cues_without_word_times(_srt(tmp_path, changed), timing) == 1
    # Times moved out of the line's words: they no longer fit either.
    moved = SRT.replace("00:00:01,400 --> 00:00:02,100", "00:00:01,500 --> 00:00:02,100")
    assert builder.cues_without_word_times(_srt(tmp_path, moved), timing) == 1


def test_lit_word_follows_the_file_and_a_corrected_line_keeps_the_letters(tmp_path):
    corrected = SRT.replace("ES UN MANUAL", "ES UN LIBRO")
    builder = AssSubtitleBuilder()
    style = SubtitleConfigLoader().load_render_style(_style())
    document = builder._document(
        builder._read_srt(_srt(tmp_path, corrected)), style, 1080, 1920, timing=_timing()
    )
    intervals = [
        tuple(line.split(",")[1:3])
        for line in document.splitlines()
        if line.startswith("Dialogue:")
    ]
    assert intervals == [
        # Line 1, by the file: «LA» 0–0.35 s, nothing lit 0.35–0.99 s and
        # «BIBLIA» from 0.99 s (by letters it would light up at 0.35 s).
        ("0:00:00.00", "0:00:00.35"),
        ("0:00:00.35", "0:00:00.99"),
        ("0:00:00.99", "0:00:01.40"),
        # Line 2, corrected: 0.7 s split by its 9 letters (2, 2 and 5).
        ("0:00:01.40", "0:00:01.55"),
        ("0:00:01.55", "0:00:01.71"),
        ("0:00:01.71", "0:00:02.10"),
    ]


# --- coordinator ----------------------------------------------------------

class _Renderer:
    def __init__(self):
        self.options = None

    def render(self, **options):
        self.options = options
        return SimpleNamespace()


def _srt_video_preparation(subtitle_path, profile):
    return StudioPreparation(
        profile_key=OperationalProfileKey(ProfileComponent.STUDIO, "vertical", "studio_vertical"),
        profile=SimpleNamespace(fps=30),
        subtitle_profile=profile,
        video_path=Path("video.mp4"),
        subtitle_path=subtitle_path,
        input_mode=StudioInputMode.SRT_VIDEO.value,
        subtitle_original=True,
    )


@pytest.mark.parametrize("with_file", (True, False))
def test_srt_video_passes_the_times_only_when_the_file_is_beside_its_srt(tmp_path, with_file):
    (tmp_path / "input").mkdir()
    source = _srt(tmp_path / "input")
    word_times = _word_times()
    if with_file:
        word_times.save(_timing(), source)
    renderer = _Renderer()
    output = tmp_path / "output" / "video" / "test_project.mp4"
    StudioExecutionCoordinator().render_prepared(
        preparation=_srt_video_preparation(source, _profile()),
        project=object(),
        music_path=None,
        intro_outro_selection=None,
        output_path=output,
        render_service=renderer,
        word_times=word_times,
    )
    painted = tmp_path / "output" / "subtitles" / "test_project_pintado.srt"
    assert renderer.options["subtitle_path"] == painted
    assert painted.read_text(encoding="utf-8") == SRT
    if with_file:
        assert [word.text for word in renderer.options["subtitle_timing"].words] == [
            word[0] for word in WORDS
        ]
    else:
        assert "subtitle_timing" not in renderer.options


# --- summary --------------------------------------------------------------

def _details(summary):
    return [call.args for call in summary.add_detail.call_args_list]


def test_the_render_summary_names_each_words_file_after_the_srts():
    from unittest.mock import Mock

    from app.cli import studio_summary

    base = Path("output/demo/subtitles/demo.srt")
    generated = Path("output/demo/subtitles/demo_three_two_words.srt")
    words = (
        Path("output/demo/subtitles/demo_palabras.json"),
        Path("output/demo/subtitles/demo_three_two_words_palabras.json"),
    )
    result = SimpleNamespace(
        generated_subtitle_path=generated,
        output_path=Path("output/demo/video/demo.mp4"),
        word_times_paths=words,
    )
    summary = Mock()
    studio_summary._add_output_lines(summary, result, base_subtitle_path=base)
    assert _details(summary) == [
        ("SRT base", base),
        ("SRT generado", generated),
        ("Palabras base", words[0]),
        ("Palabras generado", words[1]),
        ("Video final", result.output_path),
    ]
    # The real summary keeps details by name: both lines are printed.
    from app.managers.pipeline_summary import PipelineSummary

    printed = PipelineSummary.__new__(PipelineSummary)
    printed.details = {}
    studio_summary._add_output_lines(printed, result, base_subtitle_path=base)
    assert printed.details["Palabras base"] == str(words[0])
    assert printed.details["Palabras generado"] == str(words[1])
    single = SimpleNamespace(output_path=result.output_path, word_times_paths=words[:1])
    summary = Mock()
    studio_summary._add_output_lines(summary, single)
    assert ("Palabras", words[0]) in _details(summary)
    for missing in (SimpleNamespace(), SimpleNamespace(word_times_paths=None)):
        summary = Mock()
        missing.output_path = result.output_path
        studio_summary._add_output_lines(summary, missing)
        assert all(name != "Palabras" for name, _ in _details(summary))


def test_the_transcribe_summary_names_the_words_file():
    from unittest.mock import Mock, patch

    from app.cli import studio_summary
    from app.core.execution_request import (
        ApplicationExecutionRequest,
        StudioExecutionRequest,
    )
    from app.modules.studio import (
        StudioSubtitleExportMode,
        StudioSubtitleExportPlan,
        StudioSubtitleExportResult,
    )

    plan = StudioSubtitleExportPlan(
        StudioSubtitleExportMode.TRANSCRIBIR,
        Path("input/studio/exportar_srt/transcribir/source.mp3"),
    )
    request = ApplicationExecutionRequest(
        project_name="demo",
        overwrite_project=False,
        operational_profile_key=None,
        subtitle_profile_key=None,
        route=StudioExecutionRequest(input_mode=StudioInputMode.EXPORTAR_SRT, plan=plan),
    )
    for words in (Path("output/demo/subtitles/demo_palabras.json"), None):
        result = StudioSubtitleExportResult(
            mode=plan.mode,
            source_path=plan.source_path,
            output_path=Path("output/demo/subtitles/demo.srt"),
            subtitle_style=None,
            operation_duration=1.5,
            word_times_path=words,
        )
        summary = Mock()
        with patch.object(studio_summary, "PipelineSummary", return_value=summary):
            studio_summary.print_studio_summary(request, result, 2.0)
        details = _details(summary)
        position = details.index(("SRT generado", result.output_path))
        if words is None:
            assert all(name != "Palabras" for name, _ in details)
        else:
            assert details[position + 1] == ("Palabras", words)


# --- words Whisper wrote without time -------------------------------------
# The time they get is common to every route (test_untimed_words.py, J3c):
# the file keeps Whisper's times as they are.

def test_the_file_keeps_the_words_without_time_as_whisper_wrote_them(tmp_path):
    srt = _srt(tmp_path)
    (tmp_path / f"test_project_three_two_words{SUFFIX}").write_text(
        json.dumps({"words": [
            {"text": "las", "start": 4.52, "end": 4.52},
            {"text": "metáforas,", "start": 4.52, "end": 5.24},
        ]}),
        encoding="utf-8",
    )
    words = _word_times().load(srt).words
    assert [(word.text, word.start, word.end) for word in words] == [
        ("las", 4.52, 4.52),
        ("metáforas,", 4.52, 5.24),
    ]


def test_a_line_with_an_untimed_word_uses_the_file(tmp_path):
    srt = _srt(tmp_path, "1\n00:00:04,520 --> 00:00:05,240\nLAS METÁFORAS\n")
    warnings = _Warnings()
    word_times = _word_times(warnings)
    word_times.path_for(srt).write_text(json.dumps({"words": [
        {"text": "las", "start": 4.52, "end": 4.52},
        {"text": "metáforas,", "start": 4.52, "end": 5.24},
    ]}), encoding="utf-8")
    assert word_times.for_srt_video(srt, srt, _profile()) is not None
    assert warnings == []


def test_without_usable_word_times_nothing_is_saved(tmp_path):
    srt = _srt(tmp_path)
    word_times = _word_times()
    assert word_times.save(None, srt) is None
    assert word_times.save(SubtitleTiming(source="whisper", segments=()), srt) is None
    assert [path.name for path in tmp_path.iterdir()] == [srt.name]


def test_solo_video_without_word_times_lists_no_words_file(tmp_path):
    # V4 found it: a Whisper preparation without times (a stand-in) made
    # SOLO VIDEO fail while saving the words file.
    class _Prepared:
        def prepare(self, video_path, working_directory):
            path = Path(working_directory) / "whisper.srt"
            path.write_text(SRT, encoding="utf-8")
            return SimpleNamespace(subtitle_path=path, timing=None)

    renderer = _Renderer()
    renderer.render = lambda **options: StudioRenderResult(
        source_video_path=Path("video.mp4"), source_subtitle_path=None,
        output_path=Path(options["output_path"]), command=(), expected_duration=1.0,
        generated_duration=1.0, source_had_audio=True, silence_added=False, music_path=None,
    )
    from app.shared.subtitle_profile_identity import SubtitleProfileKey
    from app.shared.subtitle_profile_resolver import SubtitleProfileResolver

    profile = SubtitleProfileResolver().load(
        SubtitleProfileKey("studio", "vertical", "premium_negrita_contorno", "premium")
    )
    preparation = replace(
        _srt_video_preparation(None, profile),
        input_mode=StudioInputMode.VIDEO.value,
        subtitle_original=False,
    )
    coordinator = StudioExecutionCoordinator()
    output = tmp_path / "output" / "video" / "test_project.mp4"
    result = coordinator.render_prepared(
        preparation=preparation,
        project=object(),
        music_path=None,
        intro_outro_selection=None,
        output_path=output,
        render_service=renderer,
        external_subtitle_preparation_service=_Prepared(),
        word_times=_word_times(),
    )
    assert result.word_times_paths == ()
    assert not list((tmp_path / "output" / "subtitles").glob(f"*{SUFFIX}"))


# --- VIDEO + AUDIO | SRT (J3c) --------------------------------------------

@pytest.mark.parametrize(
    ("with_file", "painted", "warnings_expected"),
    (
        (True, SRT, []),
        (
            True,
            SRT.replace("LA BIBLIA", "LA BIBLIOTECA"),
            [
                "1 línea del SRT no coincide con «test_project_three_two_words"
                f"{SUFFIX}»: en ella la palabra que suena se reparte por letras."
            ],
        ),
        (False, SRT, []),
    ),
)
def test_video_audio_srt_uses_the_words_file_beside_its_srt(
    tmp_path, with_file, painted, warnings_expected
):
    from unittest.mock import Mock

    from app.modules.studio import StudioVideoAudioSrtPlan
    from app.shared.subtitle_profile_identity import SubtitleProfileKey

    (tmp_path / "input").mkdir()
    source = _srt(tmp_path / "input", painted)
    video = tmp_path / "input" / "video.mp4"
    audio = tmp_path / "input" / "audio.mp3"
    for path in (video, audio):
        path.write_bytes(b"x")
    warnings = _Warnings()
    word_times = _word_times(warnings)
    if with_file:
        word_times.save(_timing(), source)
    output = tmp_path / "output" / "video" / "test_project.mp4"
    config = Mock()
    config.get_operational_profile_key.return_value = OperationalProfileKey(
        ProfileComponent.STUDIO, "vertical", "studio_vertical"
    )
    config.get_profile_config.return_value = {}
    config.get_subtitle_profile_by_key.return_value = _profile()
    service = Mock()
    service.render.return_value = (output, 2.0, ("ffmpeg",))
    StudioExecutionCoordinator().run_video_audio_srt(
        StudioVideoAudioSrtPlan(video, audio, source),
        subtitle_profile_key=SubtitleProfileKey(
            "studio", "vertical", "dummy_profile", "test_family"
        ),
        project=Mock(),
        config_manager=config,
        profile_loader=Mock(load=Mock(return_value=SimpleNamespace(fps=30))),
        output_path_resolver=Mock(resolve=Mock(return_value=output)),
        service=service,
        word_times=word_times,
    )
    kwargs = service.render.call_args.kwargs
    if with_file:
        assert [word.text for word in kwargs["subtitle_timing"].words] == [
            word[0] for word in WORDS
        ]
    else:
        assert "subtitle_timing" not in kwargs
    assert warnings == warnings_expected
    painted_path = tmp_path / "output" / "subtitles" / "test_project_pintado.srt"
    assert service.render.call_args.args[0].subtitle_path == painted_path
    assert painted_path.read_text(encoding="utf-8") == painted


def test_video_audio_srt_service_hands_the_times_to_the_subtitle_preparation(tmp_path, monkeypatch):
    from app.modules.studio import video_audio_srt
    from app.modules.studio.video_audio_srt import StudioVideoAudioSrtService

    received = {}

    class _Preparation:
        def __init__(self, **_options):
            pass

        def prepare(self, **options):
            received.update(options)
            return "preparado"

    monkeypatch.setattr(video_audio_srt, "SubtitleRenderPreparation", _Preparation)
    srt = _srt(tmp_path)
    profile = SimpleNamespace(width=1080, height=1920)
    service = StudioVideoAudioSrtService()
    timing = _timing()
    assert service._prepare_subtitles(srt, _profile(), profile, timing) == "preparado"
    assert received["timing"] is timing
    service._prepare_subtitles(srt, _profile(), profile)
    assert received["timing"] is None
