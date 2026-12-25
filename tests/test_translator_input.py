"""TRADUCTOR, part A: menu, settings, input folder and the format check."""

from dataclasses import replace
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.managers.output_deletion import load_existing_project_settings
from app.modules.audio.cloned_voices import load_cloned_voice_settings
from app.controllers.interaction.back_navigation import load_menu_navigation
from app.controllers.interaction.terminal import Terminal
from app.controllers.interaction.translator_selection import TranslatorSelection
from app.controllers.run_controller import RunController
from app.core.execution_request import (
    ApplicationExecutionRequest,
    TranslatorExecutionRequest,
)
from app.modules.translator.settings import TranslatorFormat, TranslatorSettings
from app.modules.translator.video_input import TranslatorVideo, TranslatorVideoInput
from app.shared.format_catalog import FormatCatalog
from app.shared.media_probe import MediaProbe
from app.shared.operational_error import OperationalError
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from tests.test_menu_helpers import MenuAnswers, Typed


PORTRAIT_FORMAT = TranslatorFormat("test_tall", "Alto", "portrait")
LANDSCAPE_FORMAT = TranslatorFormat("test_wide", "Ancho", "landscape")
REAL_VOICE_CONFIGS = Path(__file__).resolve().parents[1] / "config" / "voice_configs"
REAL_EXISTING_PROJECT = (
    Path(__file__).resolve().parents[1] / "config" / "existing_project.json"
)
REAL_MENU_NAVIGATION = (
    Path(__file__).resolve().parents[1] / "config" / "menu_navigation.json"
)
REAL_CLONED_VOICES = (
    Path(__file__).resolve().parents[1] / "config" / "cloned_voices.json"
)
REAL_SUBTITLE_PROFILE = (
    Path(__file__).resolve().parents[1]
    / "config"
    / "profiles"
    / "studio"
    / "vertical"
    / "estandar"
    / "subtitulos"
    / "subtitulo_studio_vertical_palabra_por_palabra.json"
)
# TRS: the STUDIO subtitle styles of the test format. The default
# (translator.json) is the second family and the second profile by name.
DEFAULT_SUBTITLE_KEY = SubtitleProfileKey(
    ProfileComponent.STUDIO, "test_tall", "dummy_profile", "test_second"
)
TRANSLATOR_SUBTITLE_MENU = (
    "\nFAMILIA\n",
    "1. TEST SECOND",
    "2. TEST FIRST",
    "3. Volver",
    "\nPERFIL\n",
    "1. Zeta",
    "2. Alfa",
    "3. Volver",
)
# The VOZ menu of GUION, as it is today (menu_order of each voice document),
# with «Volver» last as in every menu but the main one (VOLVER).
GUION_VOICE_MENU = (
    "\nVOZ\n",
    "1. Chatterbox (natural, GPU)",
    "2. Piper Carlfm (rápida, CPU)",
    "3. Piper Davefx (rápida, CPU)",
    "4. Volver",
)


def _write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _catalog(tmp_path):
    return FormatCatalog(
        _write_json(
            tmp_path / "formats.json",
            {
                "formats": {
                    "test_wide": {
                        "display_name": "W",
                        "order": 2,
                        "orientation": "landscape",
                    },
                    "test_tall": {
                        "display_name": "T",
                        "order": 1,
                        "orientation": "portrait",
                    },
                    "test_plain": {"display_name": "P", "order": 3},
                }
            },
        )
    )


def _settings(tmp_path, document):
    return TranslatorSettings(
        _write_json(tmp_path / "config" / "translator.json", document),
        project_root=tmp_path,
    )


def _config_error(call):
    with pytest.raises(OperationalError) as caught:
        call()
    assert caught.value.context.family == "CONFIG"
    return caught.value.context


# --- settings -------------------------------------------------------------


def test_settings_give_the_input_folder_inside_the_project(tmp_path):
    settings = _settings(tmp_path, {"input_dir": "input/test_folder"})
    assert settings.input_dir() == tmp_path / "input" / "test_folder"


@pytest.mark.parametrize(
    "value", [None, "", "  ", 3, "/abs", "C:/abs", "..", "../out", "."]
)
def test_an_input_folder_outside_the_project_is_a_config_error(tmp_path, value):
    document = {} if value is None else {"input_dir": value}
    context = _config_error(_settings(tmp_path, document).input_dir)
    assert "input_dir" in context.user_message
    assert context.resource.endswith("config/translator.json")
    assert context.technical_metadata == {"key": "input_dir"}


def test_a_missing_settings_file_is_a_config_error(tmp_path):
    context = _config_error(TranslatorSettings(tmp_path / "nope.json").input_dir)
    assert "Falta el archivo de configuración" in context.user_message


def test_formats_follow_the_catalog_order_with_their_own_labels(tmp_path):
    settings = _settings(
        tmp_path,
        {
            "formats": {
                "test_wide": {"display_name": " Ancho "},
                "test_tall": {"display_name": "Alto"},
            }
        },
    )
    assert settings.formats(_catalog(tmp_path)) == (PORTRAIT_FORMAT, LANDSCAPE_FORMAT)


@pytest.mark.parametrize(
    "formats, key",
    [
        (None, "formats"),
        ({}, "formats"),
        ([], "formats"),
        ({"test_tall": {}}, "formats.test_tall.display_name"),
        ({"test_tall": {"display_name": " "}}, "formats.test_tall.display_name"),
        ({"test_tall": "Alto"}, "formats.test_tall.display_name"),
        ({"test_plain": {"display_name": "P"}}, "formats.test_plain"),
        ({"test_unknown": {"display_name": "U"}}, "formats.test_unknown"),
    ],
)
def test_each_wrong_format_declaration_is_a_config_error(tmp_path, formats, key):
    document = {} if formats is None else {"formats": formats}
    context = _config_error(
        lambda: _settings(tmp_path, document).formats(_catalog(tmp_path))
    )
    assert f"«{key}»" in context.user_message
    assert context.technical_metadata == {"key": key}


def test_the_real_settings_offer_vertical_then_horizontal():
    formats = TranslatorSettings().formats()
    assert [
        (item.format_id, item.display_name, item.orientation) for item in formats
    ] == [
        ("vertical", "Vertical", "portrait"),
        ("horizontal", "Horizontal", "landscape"),
    ]
    assert TranslatorSettings().input_dir() == Path.cwd() / "input" / "traductor"


# --- input folder -----------------------------------------------------------


class FakeProbe:
    def __init__(self, width=720, height=1280, rotation=0, audio="aac", duration=12.5):
        self.info = SimpleNamespace(
            width=width, height=height, duration=duration, has_audio=audio is not None
        )
        self.rotation = rotation
        self.calls = []

    def inspect(self, path):
        self.calls.append(("inspect", Path(path)))
        return self.info

    def get_video_rotation(self, path):
        self.calls.append(("rotation", Path(path)))
        return self.rotation


def test_only_the_mp4_files_of_the_folder_itself_count_by_name(tmp_path):
    folder = tmp_path / "in"
    (folder / "sub").mkdir(parents=True)
    for name in ("b.mp4", "A.MP4", "c.mov", "d.mp3", "sub/e.mp4"):
        (folder / name).write_bytes(b"x")
    (folder / "dir.mp4").mkdir()
    assert [path.name for path in TranslatorVideoInput(folder).discover()] == [
        "A.MP4",
        "b.mp4",
    ]


def test_a_missing_input_folder_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(OperationalError) as caught:
        TranslatorVideoInput(tmp_path / "input" / "test_folder").discover()
    context = caught.value.context
    assert context.family == "FILESYSTEM"
    assert context.user_message == (
        "No existe la carpeta de entrada del TRADUCTOR: input/test_folder"
    )
    assert "README" in context.recommended_action


def test_a_folder_without_mp4_is_a_clear_error(tmp_path):
    (tmp_path / "x.mov").write_bytes(b"x")
    with pytest.raises(OperationalError) as caught:
        TranslatorVideoInput(tmp_path).discover()
    assert caught.value.context.family == "FILESYSTEM"
    assert caught.value.context.user_message.startswith("No hay ningún vídeo MP4 en ")


def test_a_video_of_the_chosen_orientation_passes_with_its_shown_size(tmp_path):
    probe = FakeProbe(width=720, height=1280)
    video = TranslatorVideoInput(tmp_path, probe).check(
        tmp_path / "v.mp4", PORTRAIT_FORMAT
    )
    assert video == TranslatorVideo(tmp_path / "v.mp4", 12.5, 720, 1280, 0)
    assert probe.calls == [
        ("inspect", tmp_path / "v.mp4"),
        ("rotation", tmp_path / "v.mp4"),
    ]
    landscape = TranslatorVideoInput(tmp_path, FakeProbe(888, 506)).check(
        "w.mp4", LANDSCAPE_FORMAT
    )
    assert (landscape.width, landscape.height) == (888, 506)


@pytest.mark.parametrize("rotation", [90, 270])
def test_the_rotation_a_player_applies_turns_the_size(tmp_path, rotation):
    probe = FakeProbe(width=1280, height=720, rotation=rotation)
    video = TranslatorVideoInput(tmp_path, probe).check("v.mp4", PORTRAIT_FORMAT)
    assert (video.width, video.height, video.rotation) == (720, 1280, rotation)
    with pytest.raises(OperationalError) as caught:
        TranslatorVideoInput(tmp_path, probe).check("v.mp4", LANDSCAPE_FORMAT)
    assert caught.value.context.user_message == (
        f"El vídeo «v.mp4» es vertical (720 × 1280, girado {rotation}°) "
        "y elegiste el formato Ancho."
    )


def test_a_rotation_of_180_keeps_the_size(tmp_path):
    video = TranslatorVideoInput(tmp_path, FakeProbe(1280, 720, 180)).check(
        "v.mp4", LANDSCAPE_FORMAT
    )
    assert (video.width, video.height) == (1280, 720)


def test_a_video_of_the_other_orientation_stops_with_a_clear_error(tmp_path):
    with pytest.raises(OperationalError) as caught:
        TranslatorVideoInput(tmp_path, FakeProbe(888, 506)).check(
            tmp_path / "TEST.mp4", PORTRAIT_FORMAT
        )
    context = caught.value.context
    assert context.family == "VALIDATION"
    assert context.user_message == (
        "El vídeo «TEST.mp4» es horizontal (888 × 506) y elegiste el formato Alto."
    )
    assert context.recommended_action == (
        "Elige el formato del vídeo o usa un vídeo vertical: el TRADUCTOR no "
        "deforma el vídeo."
    )
    assert context.resource == str(tmp_path / "TEST.mp4")


def test_a_square_video_has_no_orientation(tmp_path):
    with pytest.raises(OperationalError) as caught:
        TranslatorVideoInput(tmp_path, FakeProbe(600, 600)).check(
            "q.mp4", LANDSCAPE_FORMAT
        )
    assert caught.value.context.user_message == (
        "El vídeo «q.mp4» es cuadrado (600 × 600) y elegiste el formato Ancho."
    )
    assert "usa un vídeo horizontal" in caught.value.context.recommended_action


def test_a_video_without_sound_stops_with_a_clear_error(tmp_path):
    with pytest.raises(OperationalError) as caught:
        TranslatorVideoInput(tmp_path, FakeProbe(audio=None)).check(
            "m.mp4", PORTRAIT_FORMAT
        )
    context = caught.value.context
    assert context.family == "AUDIO"
    assert context.user_message == (
        "El vídeo «m.mp4» no tiene audio: el TRADUCTOR necesita la voz en inglés."
    )
    assert (
        context.recommended_action == "Usa un vídeo con sonido y vuelve a intentarlo."
    )


# --- rotation from FFprobe ---------------------------------------------------


@pytest.mark.parametrize(
    "stream, expected",
    [
        ({}, 0),
        ({"side_data_list": [{"rotation": -90}]}, 270),
        ({"side_data_list": [{"other": 1}, {"rotation": 90.0}]}, 90),
        ({"tags": {"rotate": "180"}}, 180),
        ({"side_data_list": [{"rotation": 270}], "tags": {"rotate": "90"}}, 270),
    ],
)
def test_the_rotation_comes_from_the_display_matrix_or_the_tag(
    tmp_path, monkeypatch, stream, expected
):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(stdout=json.dumps({"streams": [stream]}))

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert MediaProbe.get_video_rotation(video) == expected
    assert commands[0][:6] == [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
    ]
    assert commands[0][6] == "stream_side_data=rotation:stream_tags=rotate"


def test_an_unreadable_rotation_is_an_ffprobe_error(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="not json")
    )
    with pytest.raises(OperationalError) as caught:
        MediaProbe.get_video_rotation(video)
    assert caught.value.context.family == "FFMPEG"
    with pytest.raises(OperationalError) as caught:
        MediaProbe.get_video_rotation(tmp_path / "missing.mp4")
    assert caught.value.context.family == "FILESYSTEM"


# --- real FFmpeg ----------------------------------------------------------------

needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="FFmpeg y FFprobe son obligatorios para la comprobación real.",
)


def _make_video(path, size, *, audio=True, rotation=None):
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=blue:s={size}:d=0.5:r=10",
    ]
    if audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440:duration=0.5"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        command += ["-c:a", "aac", "-shortest"]
    command.append(str(path))
    subprocess.run(command, check=True)
    if rotation is not None:
        rotated = path.with_name(f"rot_{path.name}")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-display_rotation",
                str(rotation),
                "-i",
                str(path),
                "-c",
                "copy",
                str(rotated),
            ],
            check=True,
        )
        return rotated
    return path


@needs_ffmpeg
def test_real_videos_are_checked_by_orientation_rotation_and_sound(tmp_path):
    checker = TranslatorVideoInput(tmp_path)
    tall = _make_video(tmp_path / "tall.mp4", "64x128")
    assert checker.check(tall, PORTRAIT_FORMAT).duration == pytest.approx(0.5, abs=0.1)
    with pytest.raises(OperationalError) as caught:
        checker.check(tall, LANDSCAPE_FORMAT)
    assert caught.value.context.user_message == (
        "El vídeo «tall.mp4» es vertical (64 × 128) y elegiste el formato Ancho."
    )
    turned = _make_video(tmp_path / "wide.mp4", "128x64", rotation=90)
    video = checker.check(turned, PORTRAIT_FORMAT)
    # FFprobe writes the turn as 90 or -90 (270) depending on its version.
    assert (video.width, video.height) == (64, 128)
    assert video.rotation in (90, 270)
    silent = _make_video(tmp_path / "silent.mp4", "64x128", audio=False)
    with pytest.raises(OperationalError) as caught:
        checker.check(silent, PORTRAIT_FORMAT)
    assert caught.value.context.family == "AUDIO"


# --- menu ---------------------------------------------------------------------------


def _subtitle_profile(tmp_path, family, profile_id, display_name):
    document = json.loads(REAL_SUBTITLE_PROFILE.read_text(encoding="utf-8"))
    document.update(
        format="test_tall",
        family=family,
        profile_id=profile_id,
        display_name=display_name,
    )
    _write_json(
        tmp_path
        / "config"
        / "profiles"
        / "studio"
        / "test_tall"
        / family
        / "subtitulos"
        / f"{profile_id}.json",
        document,
    )


def _subtitle_profiles(tmp_path):
    _subtitle_profile(tmp_path, "test_first", "test_profile", "Beta")
    _subtitle_profile(tmp_path, "test_second", "test_other", "Alfa")
    _subtitle_profile(tmp_path, "test_second", "dummy_profile", "Zeta")


def _controller(
    tmp_path, answers, probe=None, videos=("A.mp4",), cloned_voice_loader=None
):
    folder = tmp_path / "input" / "test_folder"
    folder.mkdir(parents=True)
    for name in videos:
        (folder / name).write_bytes(b"x")
    _subtitle_profiles(tmp_path)
    default_subtitles = {"family": "test_second", "profile_id": "dummy_profile"}
    settings = _settings(
        tmp_path,
        {
            "input_dir": "input/test_folder",
            "formats": {
                "test_tall": {
                    "display_name": "Alto",
                    "studio_profile": "test_studio",
                    "subtitle_profile": default_subtitles,
                },
                "test_wide": {
                    "display_name": "Ancho",
                    "studio_profile": "test_studio",
                    "subtitle_profile": default_subtitles,
                },
            },
        },
    )
    settings.formats = lambda format_catalog=None, _f=settings.formats: _f(
        _catalog(tmp_path)
    )
    terminal = Terminal(reader=answers.read, writer=answers.write)
    controller = RunController(
        terminal=terminal,
        menu_navigation_loader=lambda: load_menu_navigation(REAL_MENU_NAVIGATION),
    )
    # The real VOZ menu (the tests run from tmp_path); the owner's recordings
    # are not seen (conftest), so there are no cloned voices unless a test
    # gives its own folder.
    controller.common_options._voice_configs_path = REAL_VOICE_CONFIGS
    controller.common_options._cloned_voice_loader = cloned_voice_loader or (
        lambda: load_cloned_voice_settings(REAL_CLONED_VOICES)
    )
    # The real menu of an existing project in PROYECTO.
    controller.existing_project_selection._settings_loader = lambda: (
        load_existing_project_settings(REAL_EXISTING_PROJECT)
    )
    controller.translator_selection = TranslatorSelection(
        terminal,
        controller._exit_application,
        controller.resource_selection,
        settings=settings,
        video_input=TranslatorVideoInput(folder, probe or FakeProbe()),
    )
    return controller, folder


def test_translator_asks_project_format_video_subtitles_and_voice(
    tmp_path, monkeypatch
):
    # TRS: «Sí» opens FAMILIA and PERFIL with the default first; «1», «1»
    # is the default style, as before TRS.
    monkeypatch.chdir(tmp_path)
    answers = MenuAnswers(
        "Traductor",
        Typed("test_project"),
        "Alto",
        "Sí",
        "TEST SECOND",
        "Zeta",
        "Piper Davefx (rápida, CPU)",
    )
    controller, folder = _controller(tmp_path, answers)
    request = controller.run()
    assert request == ApplicationExecutionRequest(
        project_name="test_project",
        overwrite_project=False,
        operational_profile_key=None,
        subtitle_profile_key=DEFAULT_SUBTITLE_KEY,
        route=TranslatorExecutionRequest(
            profile_format="test_tall",
            video=TranslatorVideo(Path("input/test_folder/A.mp4"), 12.5, 720, 1280, 0),
            subtitles=True,
            voice_config_id="piper_davefx",
        ),
    )
    assert answers.messages[answers.messages.index("\nAI VISUAL COMPOSER\n") :] == [
        "\nAI VISUAL COMPOSER\n",
        "1. Guion",
        "2. Studio",
        "3. Traductor",
        "\nPROYECTO\n",
        "\nFORMATO\n",
        "1. Alto",
        "2. Ancho",
        "3. Volver",
        "\n¿Quieres subtítulos?\n",
        "1. Sí",
        "2. No",
        "3. Volver",
        *TRANSLATOR_SUBTITLE_MENU,
        *GUION_VOICE_MENU,
    ]


def test_every_studio_style_of_the_format_can_be_chosen_and_volver_goes_back(
    tmp_path, monkeypatch
):
    # TRS: the other family and profile; «Volver» in PERFIL shows FAMILIA again.
    monkeypatch.chdir(tmp_path)
    answers = MenuAnswers(
        "Traductor",
        Typed("test_project"),
        "Alto",
        "Sí",
        "TEST SECOND",
        "Volver",
        "TEST FIRST",
        "Beta",
        "Piper Davefx (rápida, CPU)",
    )
    controller, _ = _controller(tmp_path, answers)
    request = controller.run()
    assert request.subtitle_profile_key == SubtitleProfileKey(
        ProfileComponent.STUDIO, "test_tall", "test_profile", "test_first"
    )
    assert request.route.subtitles is True
    shown = answers.messages[answers.messages.index("\nFAMILIA\n") :]
    assert shown == [
        *TRANSLATOR_SUBTITLE_MENU,
        "\nFAMILIA\n",
        "1. TEST SECOND",
        "2. TEST FIRST",
        "3. Volver",
        "\nPERFIL\n",
        "1. Beta",
        "2. Volver",
        *GUION_VOICE_MENU,
    ]


def test_a_default_subtitle_profile_that_does_not_exist_is_a_config_error(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    answers = MenuAnswers("Traductor", Typed("test_project"), "Alto", "Sí")
    controller, _ = _controller(tmp_path, answers)
    shutil.rmtree(
        tmp_path / "config" / "profiles" / "studio" / "test_tall" / "test_second"
    )
    with pytest.raises(OperationalError) as caught:
        controller.run()
    assert caught.value.context.family == "CONFIG"
    assert "«formats.test_tall.subtitle_profile»" in caught.value.context.user_message
    assert "test_second/dummy_profile" in caught.value.context.user_message


def test_volver_goes_back_one_step_and_back_to_the_project_name(tmp_path, monkeypatch):
    # VOLVER: «Volver» in FORMATO asks the name again; in VOZ, the subtitles.
    monkeypatch.chdir(tmp_path)
    answers = MenuAnswers(
        "Traductor",
        Typed("test_project"),
        "Volver",
        Typed("other_project"),
        "Alto",
        "No",
        "Volver",
        "Sí",
        "TEST SECOND",
        "Zeta",
        "Piper Davefx (rápida, CPU)",
    )
    controller, _ = _controller(tmp_path, answers)
    request = controller.run()
    assert request.project_name == "other_project"
    assert (request.route.subtitles, request.route.voice_config_id) == (
        True,
        "piper_davefx",
    )
    shown = answers.messages[answers.messages.index("3. Traductor") + 1 :]
    assert shown == [
        "\nPROYECTO\n",
        "\nFORMATO\n",
        "1. Alto",
        "2. Ancho",
        "3. Volver",
        "\nPROYECTO\n",
        "\nFORMATO\n",
        "1. Alto",
        "2. Ancho",
        "3. Volver",
        "\n¿Quieres subtítulos?\n",
        "1. Sí",
        "2. No",
        "3. Volver",
        *GUION_VOICE_MENU,
        "\n¿Quieres subtítulos?\n",
        "1. Sí",
        "2. No",
        "3. Volver",
        *TRANSLATOR_SUBTITLE_MENU,
        *GUION_VOICE_MENU,
    ]


def test_the_translator_voice_menu_is_the_one_of_guion(tmp_path):
    guion = MenuAnswers("Piper Davefx (rápida, CPU)")
    terminal = Terminal(reader=guion.read, writer=guion.write)
    controller = RunController(terminal=terminal)
    controller.common_options._voice_configs_path = REAL_VOICE_CONFIGS
    assert controller.select_voice_config() == "piper_davefx"
    assert guion.messages == list(GUION_VOICE_MENU)


def test_the_cloned_voices_go_first_in_the_translator_voice_menu(tmp_path, monkeypatch):
    # CV1d: the same rule as GUION; the first one is option 1.
    monkeypatch.chdir(tmp_path)
    voices = tmp_path / "test_voices"
    voices.mkdir()
    (voices / "Juan.wav").write_bytes(b"x")
    settings = replace(
        load_cloned_voice_settings(REAL_CLONED_VOICES),
        folder=voices,
        folder_text="test_voices",
    )
    answers = MenuAnswers(
        "Traductor",
        Typed("test_project"),
        "Alto",
        "Sí",
        "TEST SECOND",
        "Zeta",
        "Juan (voz clonada)",
    )
    controller, _ = _controller(tmp_path, answers, cloned_voice_loader=lambda: settings)
    route = controller.run().route
    assert (route.cloned_voice, route.voice_config_id) == ("Juan", None)
    assert answers.messages[answers.messages.index("\nVOZ\n") :] == [
        "\nVOZ\n",
        "1. Juan (voz clonada)",
        *(f"{int(line[0]) + 1}{line[1:]}" for line in GUION_VOICE_MENU[1:]),
    ]


def test_no_subtitles_and_another_voice_travel_in_the_request(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    answers = MenuAnswers(
        "Traductor", Typed("test_project"), "Alto", "No", "Piper Davefx (rápida, CPU)"
    )
    controller, _ = _controller(tmp_path, answers)
    route = controller.run().route
    assert (route.subtitles, route.voice_config_id) == (False, "piper_davefx")


def test_several_videos_are_chosen_by_name_and_an_existing_project_is_asked(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output" / "test_project").mkdir(parents=True)
    answers = MenuAnswers(
        "Traductor",
        Typed("test_project"),
        "Sobrescribir",
        "Ancho",
        "b.mp4",
        "No",
        "Chatterbox (natural, GPU)",
    )
    controller, folder = _controller(
        tmp_path, answers, probe=FakeProbe(888, 506), videos=("b.mp4", "a.mp4")
    )
    request = controller.run()
    assert request.overwrite_project is True
    assert request.route.profile_format == "test_wide"
    assert request.route.video.path == Path("input/test_folder/b.mp4")
    menu = answers.messages[answers.messages.index("\nVIDEO\n") :]
    assert menu[:4] == ["\nVIDEO\n", "1. a.mp4", "2. b.mp4", "3. Volver"]
    assert menu[4] == "\n¿Quieres subtítulos?\n"


def test_the_wrong_format_stops_before_the_request(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    answers = MenuAnswers("Traductor", Typed("test_project"), "Alto")
    controller, _ = _controller(tmp_path, answers, probe=FakeProbe(888, 506))
    with pytest.raises(OperationalError) as caught:
        controller.run()
    assert caught.value.context.family == "VALIDATION"


# --- request and dispatch -------------------------------------------------------------


def test_the_translator_request_validates_its_fields(tmp_path):
    video = TranslatorVideo(tmp_path / "v.mp4", 1.0, 2, 4, 0)
    request = TranslatorExecutionRequest(" test_tall ", video, True, " test_voice ")
    assert (request.profile_format, request.voice_config_id) == (
        "test_tall",
        "test_voice",
    )
    with pytest.raises(ValueError):
        TranslatorExecutionRequest(" ", video, True, "test_voice")
    with pytest.raises(TypeError):
        TranslatorExecutionRequest("test_tall", tmp_path / "v.mp4", True, "test_voice")
    with pytest.raises(TypeError):
        TranslatorExecutionRequest(
            "test_tall", TranslatorVideo("v.mp4", 1.0, 2, 4, 0), True, "test_voice"
        )
    with pytest.raises(TypeError, match="subtitles"):
        TranslatorExecutionRequest("test_tall", video, 1, "test_voice")
    with pytest.raises(ValueError):
        TranslatorExecutionRequest("test_tall", video, False, " ")
    with pytest.raises(ValueError, match="TRADUCTOR no lleva identidad"):
        ApplicationExecutionRequest(
            project_name="p",
            overwrite_project=False,
            operational_profile_key=OperationalProfileKey(
                ProfileComponent.STUDIO, "vertical", "dummy_profile"
            ),
            subtitle_profile_key=None,
            route=TranslatorExecutionRequest("test_tall", video, True, "test_voice"),
        )


def test_run_application_sends_the_translator_route_to_its_coordinator(
    tmp_path, monkeypatch
):
    from app.core import start

    calls = []
    monkeypatch.setattr(
        start,
        "_TRANSLATOR_EXECUTION_COORDINATOR",
        SimpleNamespace(run=lambda **kwargs: calls.append(kwargs) or "result"),
    )
    route = TranslatorExecutionRequest(
        "test_tall",
        TranslatorVideo(tmp_path / "v.mp4", 1.0, 2, 4, 0),
        False,
        "test_voice",
    )
    request = ApplicationExecutionRequest(
        project_name="test_project",
        overwrite_project=False,
        operational_profile_key=None,
        subtitle_profile_key=None,
        route=route,
    )
    assert start.run_application(request) == "result"
    assert calls[0]["route"] is route
    assert calls[0]["project"].project_name == "test_project"


def test_videos_inside_the_program_folder_are_given_from_it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "input" / "test_folder"
    folder.mkdir(parents=True)
    (folder / "v.mp4").write_bytes(b"x")
    assert TranslatorVideoInput(folder).discover() == (Path("input/test_folder/v.mp4"),)
