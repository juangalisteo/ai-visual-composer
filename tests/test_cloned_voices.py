"""Cloned voices (CV1a): each WAV of the declared folder is one voice of VOZ.

The folder, the menu position and label, the shortest recording accepted, the
voice document (pace and level included) come from config/cloned_voices.json;
the file name is the voice's name. A cloned voice that cannot be used stops
the run with a Spanish error; the program never changes the voice by itself.
"""

import copy
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import types
from unittest.mock import Mock
import wave

import pytest

from app.controllers.interaction.common_options import CommonOptions
from app.controllers.run_controller import RunController
from app.core.execution_request import StandardExecutionRequest
from app.core.start import _config_manager_for_operational_key
from app.modules.audio.chatterbox_backend import ChatterboxBackend
from app.modules.audio.cloned_voices import (
    CLONED_VOICES_SETTINGS_PATH,
    ClonedVoiceChoice,
    load_cloned_voice_settings,
    probe_audio_duration,
)
from app.modules.audio.external_tts_process import ExternalTtsProcess
from app.modules.audio.loudness import (
    LoudnessError,
    LoudnessTarget,
    normalize_loudness,
    parse_loudness,
)
from app.modules.audio.tts_contracts import (
    ResolvedTtsVoice,
    TtsAudioArtifact,
    TtsProsody,
    TtsSynthesisRequest,
    TtsSynthesisResult,
    TtsSynthesisWorkspace,
    TtsVoiceConfigurationError,
)
from app.modules.audio.tts_backend_registry import TtsBackendRegistry
from app.modules.audio.voice_builder import VoiceBuilder
from app.modules.audio.voice_configuration import load_tts_voice_configuration
from app.modules.audio.workers import chatterbox_worker
from app.shared.config_manager import ConfigManager
from app.shared.operational_error import OperationalError, create_operational_error
from tests.test_execution_request import _operational_key
from tests.test_menu_helpers import MenuAnswers
from app.modules.images.protagonist import ProtagonistMenuOption


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PROJECT_SETTINGS = REPOSITORY_ROOT / CLONED_VOICES_SETTINGS_PATH
NO_PROTAGONIST = ProtagonistMenuOption(kind="none", label="No")
SERIES_MENU = [
    "1. Chatterbox (natural, GPU)",
    "2. Piper Carlfm (rápida, CPU)",
    "3. Piper Davefx (rápida, CPU)",
    "4. Kokoro Alex (rápida, GPU)",
    "5. Kokoro Dora (rápida, GPU)",
]
RATE = 24_000


def _project_document():
    return json.loads(PROJECT_SETTINGS.read_text(encoding="utf-8"))


def _settings_file(tmp_path, **changes):
    document = _project_document()
    document["folder"] = "test_voices"
    for key, value in changes.items():
        if value is _REMOVE:
            del document[key]
        else:
            document[key] = value
    path = tmp_path / "cloned_voices.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


_REMOVE = object()


def _settings(tmp_path, **changes):
    return load_cloned_voice_settings(_settings_file(tmp_path, **changes), tmp_path)


def _write_wav(path, seconds, rate=RATE, tone=True):
    """A 16-bit mono WAV: a soft tone (or silence) of ``seconds``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        if tone:
            samples = (
                int(3000 * math.sin(2 * math.pi * 220 * index / rate))
                for index in range(frames)
            )
            output.writeframes(b"".join(struct.pack("<h", value) for value in samples))
        else:
            output.writeframes(b"\x00\x00" * frames)
    return path


def _config_error(tmp_path, **changes):
    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path, **changes)
    assert caught.value.context.family == "CONFIG"
    return caught.value.context


# --- config/cloned_voices.json -----------------------------------------------


def test_project_declares_the_folder_first_position_label_and_measured_voice():
    document = _project_document()
    settings = load_cloned_voice_settings(PROJECT_SETTINGS, REPOSITORY_ROOT)

    assert settings.folder == REPOSITORY_ROOT / "assets" / "voces_clonadas"
    assert settings.folder_text == "assets/voces_clonadas"
    assert settings.audio_extension == ".wav"
    assert settings.menu_position == "first"
    assert settings.label("Juan") == "Juan (voz clonada)"
    assert settings.min_reference_seconds == document["min_reference_seconds"]
    voice = document["voice"]
    assert voice["backend_key"] == "chatterbox_multilingual"
    assert set(voice["pacing"]) == {"letters_per_second", "words_per_second"}
    assert set(voice["loudness"]) == {
        "integrated_lufs",
        "true_peak_dbtp",
        "loudness_range_lu",
    }
    # Nothing is clipped: the true peak stays below 0 dBTP.
    assert voice["loudness"]["true_peak_dbtp"] < 0


def test_cloned_voice_keeps_the_synthesis_of_the_built_in_chatterbox():
    built_in = json.loads(
        (REPOSITORY_ROOT / "config/voice_configs/chatterbox_multilingual.json").read_text(
            encoding="utf-8"
        )
    )
    voice = _project_document()["voice"]
    options = dict(voice["backend_options"])
    built_in_options = dict(built_in["backend_options"])
    trim = options.pop("segment_trim")
    built_in_trim = built_in_options.pop("segment_trim")

    assert options == built_in_options
    # Its own edge trim (CV1b): same level and window, but a wider margin and
    # shorter bursts kept as speech, so the soft edges of words are not cut.
    assert trim["threshold_db"] == built_in_trim["threshold_db"]
    assert trim["window_seconds"] == built_in_trim["window_seconds"]
    assert trim["keep_seconds"] > built_in_trim["keep_seconds"]
    assert trim["min_sound_seconds"] < built_in_trim["min_sound_seconds"]
    assert voice["prosody"] == built_in["prosody"]
    assert voice["language"] == built_in["language"]
    # Its own pace (CV0: the cloned voice reads slower).
    assert voice["pacing"] != built_in["pacing"]
    assert "loudness" not in built_in


@pytest.mark.parametrize("key", (
    "folder",
    "audio_extension",
    "menu_position",
    "menu_label",
    "min_reference_seconds",
    "voice",
))
def test_every_key_is_required(tmp_path, key):
    context = _config_error(tmp_path, **{key: _REMOVE})

    assert f"no declara «{key}»" in context.user_message


def test_missing_settings_file_is_a_config_error(tmp_path):
    with pytest.raises(OperationalError) as caught:
        load_cloned_voice_settings(tmp_path / "nada.json", tmp_path)

    assert caught.value.context.family == "CONFIG"
    assert "Falta el archivo de configuración" in caught.value.context.user_message


def test_invalid_json_is_a_config_error(tmp_path):
    path = tmp_path / "cloned_voices.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(OperationalError) as caught:
        load_cloned_voice_settings(path, tmp_path)

    assert "no es un JSON válido" in caught.value.context.user_message


@pytest.mark.parametrize("folder", ("", "   ", 3, None, "../fuera", "/absoluta", "."))
def test_folder_must_be_a_folder_inside_the_project(tmp_path, folder):
    context = _config_error(tmp_path, folder=folder)

    assert "«folder»" in context.user_message


@pytest.mark.parametrize("extension", ("wav", "", ".", ".w/a", ".w a", 3, None))
def test_audio_extension_must_be_an_extension(tmp_path, extension):
    context = _config_error(tmp_path, audio_extension=extension)

    assert "«audio_extension»" in context.user_message


@pytest.mark.parametrize("position", ("primero", "", None, 1, "FIRST"))
def test_menu_position_is_first_or_last(tmp_path, position):
    context = _config_error(tmp_path, menu_position=position)

    assert "«menu_position»" in context.user_message


@pytest.mark.parametrize(
    "label",
    ("", "Voz clonada", "{nombre}", "{name} {other}", "{name", "{0}", "{}", 7, None),
)
def test_menu_label_must_hold_only_the_name_field(tmp_path, label):
    context = _config_error(tmp_path, menu_label=label)

    assert "«menu_label»" in context.user_message


@pytest.mark.parametrize("seconds", (0, -1, True, "6", None, float("nan"), float("inf")))
def test_min_reference_seconds_must_be_a_positive_number(tmp_path, seconds):
    context = _config_error(tmp_path, min_reference_seconds=seconds)

    assert "«min_reference_seconds»" in context.user_message


@pytest.mark.parametrize("field", ("voice_id", "display_name", "menu_order"))
def test_voice_template_cannot_declare_what_each_recording_gives(tmp_path, field):
    voice = _project_document()["voice"]
    voice[field] = "x" if field != "menu_order" else 1

    context = _config_error(tmp_path, voice=voice)

    assert f"«{field}»" in context.user_message


@pytest.mark.parametrize("field", ("pacing", "loudness"))
def test_voice_template_must_declare_its_pace_and_level(tmp_path, field):
    voice = _project_document()["voice"]
    del voice[field]

    context = _config_error(tmp_path, voice=voice)

    assert f"«{field}»" in context.user_message


def test_voice_template_cannot_declare_the_reference(tmp_path):
    voice = _project_document()["voice"]
    voice["backend_options"]["reference"] = {"audio_path": "x.wav"}

    context = _config_error(tmp_path, voice=voice)

    assert "«reference»" in context.user_message


@pytest.mark.parametrize(
    ("change", "expected"),
    (
        ({"prosody": {"speaking_rate": 1.0, "volume_gain_db": 0.0, "tono": 1}}, "tono"),
        ({"pacing": {"letters_per_second": 0, "words_per_second": 3}}, "letters_per_second"),
        ({"loudness": {"integrated_lufs": -16, "true_peak_dbtp": 1, "loudness_range_lu": 11}}, "true_peak_dbtp"),
        ({"kind": "otro"}, "kind"),
    ),
)
def test_invalid_voice_template_names_the_file(tmp_path, change, expected):
    voice = _project_document()["voice"]
    voice.update(change)

    context = _config_error(tmp_path, voice=voice)

    assert "«voice» no es válido" in context.user_message
    assert expected in context.user_message
    assert "cloned_voices.json" in context.user_message


def test_voice_template_must_be_an_object(tmp_path):
    context = _config_error(tmp_path, voice=[1])

    assert "«voice» debe ser un documento de voz" in context.user_message


# --- the folder -------------------------------------------------------------


def test_missing_or_empty_folder_has_no_cloned_voices(tmp_path):
    settings = _settings(tmp_path)
    assert settings.discover() == ()

    (tmp_path / "test_voices").mkdir()
    assert settings.discover() == ()


def test_each_recording_is_one_voice_named_by_its_file_in_alphabetical_order(tmp_path):
    folder = tmp_path / "test_voices"
    for name in ("zeta.wav", "Beta.WAV", "alfa.wav", "README.md", "notas.txt", "otra.mp3"):
        _write_wav(folder / name, 0.1) if name.lower().endswith(".wav") else (
            folder.mkdir(exist_ok=True) or (folder / name).write_text("x")
        )
    (folder / "carpeta.wav").mkdir()

    voices = _settings(tmp_path).discover()

    assert [voice.name for voice in voices] == ["alfa", "Beta", "zeta"]
    assert [voice.relative_path for voice in voices] == [
        "test_voices/alfa.wav",
        "test_voices/Beta.WAV",
        "test_voices/zeta.wav",
    ]
    assert voices[0].path == folder / "alfa.wav"


def test_the_name_keeps_spaces_accents_and_capitals(tmp_path):
    _write_wav(tmp_path / "test_voices" / "María José.wav", 0.1)

    voice = _settings(tmp_path).discover()[0]

    assert voice.name == "María José"


# --- the recording is checked before it is used -----------------------------


def test_configuration_of_a_cloned_voice_uses_its_recording(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Prueba.wav", 7)
    settings = _settings(tmp_path)

    configuration = settings.configuration("Prueba")

    assert configuration.display_name == "Prueba (voz clonada)"
    assert configuration.voice.voice_id == "Prueba"
    assert configuration.voice.backend_key == "chatterbox_multilingual"
    assert dict(configuration.voice.backend_options)["reference"] == {
        "audio_path": "test_voices/Prueba.wav"
    }
    voice = _project_document()["voice"]
    assert configuration.pacing.letters_per_second == voice["pacing"]["letters_per_second"]
    assert configuration.loudness == parse_loudness(voice["loudness"])


def test_missing_recording_is_a_spanish_error_that_never_changes_the_voice(tmp_path):
    settings = _settings(tmp_path)

    with pytest.raises(OperationalError) as caught:
        settings.configuration("Nadie")

    context = caught.value.context
    assert context.family == "AUDIO"
    assert context.user_message == (
        "No se encuentra la voz clonada «Nadie»: falta «test_voices/Nadie.wav»."
    )
    assert "elige otra voz en el menú VOZ" in context.recommended_action
    assert "no cambia de voz por su cuenta" in context.recommended_action


def test_broken_recording_is_a_spanish_error(tmp_path):
    folder = tmp_path / "test_voices"
    folder.mkdir()
    (folder / "Rota.wav").write_bytes(b"esto no es un wav" * 50)

    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path).configuration("Rota")

    context = caught.value.context
    assert context.family == "AUDIO"
    assert context.user_message.startswith(
        "No se puede leer la grabación de la voz clonada «Rota» "
        "(«test_voices/Rota.wav»): no es un audio válido ("
    )
    # FFprobe's own path is not repeated: the message names the file once.
    assert str(folder) not in context.user_message
    assert "al menos 6 s" in context.recommended_action


def test_too_short_recording_says_how_long_it_is_and_what_it_needs(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Corta.wav", 3.2)

    with pytest.raises(OperationalError) as caught:
        _settings(tmp_path).configuration("Corta")

    context = caught.value.context
    assert context.family == "AUDIO"
    assert context.user_message == (
        "La grabación de la voz clonada «Corta» («test_voices/Corta.wav») dura "
        "3,2 s y hace falta al menos 6 s de voz."
    )


def test_minimum_length_comes_from_the_settings(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Corta.wav", 3.2)

    configuration = _settings(tmp_path, min_reference_seconds=3).configuration("Corta")

    assert configuration.display_name == "Corta (voz clonada)"


def test_recording_exactly_as_long_as_the_minimum_is_accepted(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Justa.wav", 1)
    settings = _settings(tmp_path, min_reference_seconds=6)

    configuration = settings.configuration("Justa", probe=lambda path: (6.0, None))

    assert configuration.voice.voice_id == "Justa"


def test_probe_reads_the_duration_of_the_audio(tmp_path):
    seconds, problem = probe_audio_duration(_write_wav(tmp_path / "a.wav", 2.5))

    assert problem is None
    assert seconds == pytest.approx(2.5, abs=0.01)


def test_probe_reports_a_file_without_sound(tmp_path):
    path = tmp_path / "texto.wav"
    path.write_text("hola", encoding="utf-8")

    seconds, problem = probe_audio_duration(path)

    assert seconds is None
    assert problem


# --- the VOZ menu -----------------------------------------------------------


def _options(terminal, settings):
    return CommonOptions(
        terminal,
        lambda: pytest.fail("No debe cancelar"),
        REPOSITORY_ROOT / "config" / "voice_configs",
        cloned_voice_loader=lambda: settings,
    )


def test_cloned_voices_go_first_in_alphabetical_order(tmp_path):
    for name in ("Juan", "Ana"):
        _write_wav(tmp_path / "test_voices" / f"{name}.wav", 0.1)
    terminal = MenuAnswers("Ana (voz clonada)")

    selected = _options(terminal, _settings(tmp_path)).select_voice_config()

    assert selected == ClonedVoiceChoice("Ana")
    assert terminal.messages == [
        "\nVOZ\n",
        "1. Ana (voz clonada)",
        "2. Juan (voz clonada)",
        *[line.replace(line[0], str(int(line[0]) + 2), 1) for line in SERIES_MENU],
    ]


def test_cloned_voices_can_go_last(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Juan.wav", 0.1)
    terminal = MenuAnswers("Juan (voz clonada)")

    selected = _options(
        terminal, _settings(tmp_path, menu_position="last")
    ).select_voice_config()

    assert selected == ClonedVoiceChoice("Juan")
    assert terminal.messages == ["\nVOZ\n", *SERIES_MENU, "6. Juan (voz clonada)"]


def test_without_recordings_the_menu_is_the_one_of_always(tmp_path):
    terminal = MenuAnswers("Piper Davefx (rápida, CPU)")

    selected = _options(terminal, _settings(tmp_path)).select_voice_config()

    assert selected == "piper_davefx"
    assert terminal.messages == ["\nVOZ\n", *SERIES_MENU]


def test_a_built_in_voice_is_still_chosen_by_its_technical_id(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Juan.wav", 0.1)
    terminal = MenuAnswers("Kokoro Dora (rápida, GPU)")

    selected = _options(terminal, _settings(tmp_path)).select_voice_config()

    assert selected == "kokoro_dora"


def test_menu_can_leave_the_cloned_voices_out(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Juan.wav", 0.1)
    terminal = MenuAnswers("Chatterbox (natural, GPU)")
    loader = Mock(side_effect=AssertionError("No debe leer las voces clonadas"))

    selected = CommonOptions(
        terminal,
        lambda: pytest.fail("No debe cancelar"),
        REPOSITORY_ROOT / "config" / "voice_configs",
        cloned_voice_loader=loader,
    ).select_voice_config(include_cloned=False)

    assert selected == "chatterbox_multilingual"
    assert terminal.messages == ["\nVOZ\n", *SERIES_MENU]


def test_menu_reports_an_invalid_settings_file_as_config_error(tmp_path):
    path = _settings_file(tmp_path, menu_position="medio")
    terminal = MenuAnswers()

    with pytest.raises(OperationalError) as caught:
        CommonOptions(
            terminal,
            lambda: pytest.fail("No debe cancelar"),
            REPOSITORY_ROOT / "config" / "voice_configs",
            cloned_voice_loader=lambda: load_cloned_voice_settings(path, tmp_path),
        ).select_voice_config()

    assert caught.value.context.family == "CONFIG"


@pytest.mark.real_cloned_voices
def test_the_project_folder_is_read_when_the_test_asks_for_it():
    settings = load_cloned_voice_settings(PROJECT_SETTINGS, REPOSITORY_ROOT)

    names = [voice.name for voice in settings.discover()]

    assert names == sorted(names, key=lambda name: (name.casefold(), name))
    assert all(not name.endswith(".md") for name in names)


def test_tests_never_see_the_recordings_of_the_project_folder():
    settings = load_cloned_voice_settings(PROJECT_SETTINGS, REPOSITORY_ROOT)

    assert settings.discover() == ()


def _controller(terminal, settings, visual_pipeline="script", pipeline_mode="full"):
    controller = RunController(terminal=terminal)
    controller.common_options = _options(terminal, settings)
    controller.select_visual_pipeline = Mock(return_value=visual_pipeline)
    controller.select_pipeline_mode = Mock(return_value=pipeline_mode)
    controller.select_script_destination = Mock(return_value="video")
    controller.select_profile = Mock(
        return_value={"profile_key": _operational_key(), "subtitle_profile_key": None}
    )
    controller.select_music_category = Mock(return_value=None)
    controller.select_overlays_mode = Mock(return_value="off")
    controller.select_image_quality = Mock(return_value="normal")
    controller.select_protagonist = Mock(return_value=NO_PROTAGONIST)
    controller.select_intro_outro = Mock(return_value=None)
    controller.ask_project = Mock(return_value=("Proyecto", False))
    return controller


@pytest.mark.parametrize(
    ("visual_pipeline", "pipeline_mode"),
    (("script", "full"), ("script", "audio"), ("image", "full"), ("video", "full")),
)
def test_a_chosen_cloned_voice_reaches_the_request_by_its_name(
    tmp_path, visual_pipeline, pipeline_mode
):
    _write_wav(tmp_path / "test_voices" / "María José.wav", 0.1)
    terminal = MenuAnswers("María José (voz clonada)")

    request = _controller(
        terminal, _settings(tmp_path), visual_pipeline, pipeline_mode
    ).run()

    assert request.route.cloned_voice == "María José"
    assert request.route.voice_config_id is None


def test_a_chosen_built_in_voice_leaves_cloned_voice_empty(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Juan.wav", 0.1)
    terminal = MenuAnswers("Piper Carlfm (rápida, CPU)")

    request = _controller(terminal, _settings(tmp_path)).run()

    assert request.route.voice_config_id == "piper_carlfm"
    assert request.route.cloned_voice is None


def test_translator_asks_the_voice_without_the_cloned_ones():
    controller = RunController(terminal=MenuAnswers())
    controller.common_options = Mock()
    controller.common_options.select_voice_config.return_value = "piper_davefx"
    controller.select_project_name = Mock()

    controller.select_voice_config(include_cloned=False)

    assert controller.common_options.select_voice_config.call_args.kwargs[
        "include_cloned"
    ] is False


def test_translator_route_leaves_the_cloned_voices_out():
    source = (REPOSITORY_ROOT / "app/controllers/run_controller.py").read_text(
        encoding="utf-8"
    )
    translator = source[source.index("translator_selection.select_subtitles") :]
    translator = translator[: translator.index("return ApplicationExecutionRequest")]

    assert "self.select_voice_config(include_cloned=False)" in translator


# --- the request and the configuration of the run ---------------------------


def _route(**changes):
    values = {"pipeline_mode": "full", "visual_pipeline": "script", "script_source": "manual"}
    values.update(changes)
    return StandardExecutionRequest(**values)


def test_request_keeps_the_name_exactly_as_the_file_is_called():
    assert _route(cloned_voice="María José").cloned_voice == "María José"
    assert _route().cloned_voice is None


@pytest.mark.parametrize("name", ("", "   ", 3))
def test_request_rejects_an_empty_cloned_voice(name):
    with pytest.raises((TypeError, ValueError)):
        _route(cloned_voice=name)


def test_request_admits_only_one_voice():
    with pytest.raises(ValueError, match="una sola voz"):
        _route(voice_config_id="piper_davefx", cloned_voice="Juan")


def test_run_configuration_carries_the_cloned_voice():
    manager = _config_manager_for_operational_key(None, cloned_voice="Juan")

    assert manager._cloned_voice == "Juan"
    assert manager._voice_config_id is None


def test_config_manager_builds_the_cloned_voice_from_its_settings(tmp_path):
    _write_wav(tmp_path / "test_voices" / "Juan.wav", 7)
    settings = _settings(tmp_path)

    configuration = ConfigManager(
        cloned_voice="Juan",
        cloned_voice_loader=lambda: settings,
    ).get_tts_voice_configuration()

    assert configuration.display_name == "Juan (voz clonada)"


def test_config_manager_admits_only_one_voice():
    with pytest.raises(ValueError):
        ConfigManager(voice_config_id="piper_davefx", cloned_voice="Juan")
    with pytest.raises(ValueError):
        ConfigManager(cloned_voice="  ")


# --- Chatterbox reads with the recording ------------------------------------


def _chatterbox_project(tmp_path):
    python = tmp_path / "rt/python.exe"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"python")
    weights = tmp_path / "rt/weights"
    weights.mkdir()
    for name in (
        "ve.pt",
        "t3_mtl23ls_v2.safetensors",
        "s3gen.pt",
        "grapheme_mtl_merged_expanded_v1.json",
        "conds.pt",
    ):
        (weights / name).write_bytes(b"w")
    _write_wav(tmp_path / "voces" / "Juan.wav", 0.5)
    return tmp_path


def _chatterbox_request(tmp_path, reference):
    options = {
        "runtime": {
            "python_path": "rt/python.exe",
            "cache_dir": "rt/cache",
            "cuda_cache_dir": "rt/cache/cuda",
            "temp_dir": "rt/tmp",
            "device": "cuda",
        },
        "model": {"checkpoint_dir": "rt/weights"},
        "segmentation": {"max_characters": 300},
        "segment_trim": {
            "threshold_db": -40.0,
            "window_seconds": 0.02,
            "keep_seconds": 0.1,
            "min_sound_seconds": 0.15,
        },
        "synthesis": {"exaggeration": 0.7},
    }
    if reference is not None:
        options["reference"] = reference
    workspace = tmp_path / "workspace"
    workspace.mkdir(exist_ok=True)
    return TtsSynthesisRequest(
        text="Una frase. Otra frase.",
        voice=ResolvedTtsVoice(
            voice_id="Juan",
            backend_key="chatterbox_multilingual",
            backend_voice_id=None,
            language="es-ES",
            prosody=TtsProsody(),
            backend_options=options,
        ),
        workspace=TtsSynthesisWorkspace(workspace_id="w", path=workspace),
    )


class _Worker:
    def __init__(self):
        self.requests = []

    def __call__(self, command, *, env, cwd, log_path, on_line):
        request = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        self.requests.append(request)
        log_path.write_text("", encoding="utf-8")
        for segment in request["segments"]:
            _write_wav(Path(segment["output"]), 0.3)
        Path(request["result"]).write_text(
            json.dumps({"status": "ok", "sample_rate": RATE}), encoding="utf-8"
        )
        return 0


def _chatterbox(root, worker):
    return ChatterboxBackend(
        root,
        process=ExternalTtsProcess(
            launcher=worker, progress=lambda done, total: None, base_environment={}
        ),
    )


def test_reference_reaches_the_worker_as_an_absolute_path(tmp_path):
    root = _chatterbox_project(tmp_path)
    worker = _Worker()

    _chatterbox(root, worker).synthesize(
        _chatterbox_request(root, {"audio_path": "voces/Juan.wav"})
    )

    assert worker.requests[0]["reference_audio"] == str(root / "voces" / "Juan.wav")


def test_built_in_voice_sends_no_reference(tmp_path):
    root = _chatterbox_project(tmp_path)
    worker = _Worker()

    _chatterbox(root, worker).synthesize(_chatterbox_request(root, None))

    assert "reference_audio" not in worker.requests[0]


@pytest.mark.parametrize(
    ("reference", "expected"),
    (
        ({"audio_path": "voces/Nadie.wav"}, "no existe «voces/Nadie.wav»"),
        ({"audio_path": "../fuera.wav"}, "dentro de la carpeta del proyecto"),
        ({"audio_path": ""}, "ruta relativa"),
        ({"audio_path": "voces/Juan.wav", "otra": 1}, "otra"),
        ("voces/Juan.wav", "reference"),
    ),
)
def test_invalid_reference_is_a_config_error(tmp_path, reference, expected):
    root = _chatterbox_project(tmp_path)
    worker = _Worker()

    with pytest.raises(TtsVoiceConfigurationError) as caught:
        _chatterbox(root, worker).synthesize(_chatterbox_request(root, reference))

    assert expected in str(caught.value)
    assert worker.requests == []


class _FakeTensor:
    def squeeze(self, axis):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return [0.0, 0.1, -0.1]


class _FakeModel:
    sr = RATE
    events = []

    @classmethod
    def from_local(cls, checkpoint_dir, device):
        cls.events.append(("load", checkpoint_dir, device))
        return cls()

    def prepare_conditionals(self, wav_fpath, exaggeration=0.5):
        self.events.append(("prepare", wav_fpath, exaggeration))

    def generate(self, text, language_id, **options):
        self.events.append(("generate", text, tuple(sorted(options))))
        return _FakeTensor()


def _fake_worker_modules(monkeypatch, written):
    torch = types.ModuleType("torch")
    torch.cuda = types.SimpleNamespace(is_available=lambda: True)
    soundfile = types.ModuleType("soundfile")
    soundfile.write = lambda path, audio, rate, subtype: written.append(path)
    chatterbox = types.ModuleType("chatterbox")
    mtl_tts = types.ModuleType("chatterbox.mtl_tts")
    mtl_tts.ChatterboxMultilingualTTS = _FakeModel
    for name, module in (
        ("torch", torch),
        ("soundfile", soundfile),
        ("chatterbox", chatterbox),
        ("chatterbox.mtl_tts", mtl_tts),
    ):
        monkeypatch.setitem(sys.modules, name, module)


def _worker_request(**changes):
    request = {
        "device": "cuda",
        "checkpoint_dir": "pesos",
        "language_id": "es",
        "synthesis": {"exaggeration": 0.7, "cfg_weight": 0.5},
        "segments": [
            {"text": "Uno.", "output": "s1.wav"},
            {"text": "Dos.", "output": "s2.wav"},
            {"text": "Tres.", "output": "s3.wav"},
        ],
    }
    request.update(changes)
    return request


def test_worker_prepares_the_recording_once_before_every_segment(monkeypatch):
    written = []
    _fake_worker_modules(monkeypatch, written)
    _FakeModel.events = []

    chatterbox_worker.synthesize(_worker_request(reference_audio="C:/voz/Juan.wav"))

    assert [event[0] for event in _FakeModel.events] == [
        "load",
        "prepare",
        "generate",
        "generate",
        "generate",
    ]
    assert _FakeModel.events[1] == ("prepare", "C:/voz/Juan.wav", 0.7)
    # Each segment reads with the prepared voice: no audio_prompt_path.
    assert all(
        "audio_prompt_path" not in event[2]
        for event in _FakeModel.events
        if event[0] == "generate"
    )
    assert written == ["s1.wav", "s2.wav", "s3.wav"]


def test_worker_without_reference_reads_with_the_built_in_voice(monkeypatch):
    _fake_worker_modules(monkeypatch, [])
    _FakeModel.events = []

    chatterbox_worker.synthesize(_worker_request())

    assert "prepare" not in [event[0] for event in _FakeModel.events]


def test_worker_prepares_with_the_default_exaggeration_when_none_is_declared():
    model = Mock()

    chatterbox_worker.prepare_reference(model, "voz.wav", {"cfg_weight": 0.5})

    model.prepare_conditionals.assert_called_once_with("voz.wav")


def test_worker_reports_a_recording_it_cannot_prepare_in_spanish():
    model = Mock()
    model.prepare_conditionals.side_effect = RuntimeError("formato raro")

    with pytest.raises(chatterbox_worker.WorkerError) as caught:
        chatterbox_worker.prepare_reference(model, "voz.wav", {})

    assert caught.value.kind == "configuration"
    assert caught.value.message == (
        "no se pudo preparar la voz clonada con «voz.wav» "
        "(RuntimeError: formato raro)."
    )


# --- the level of the voice -------------------------------------------------


TARGET = LoudnessTarget(
    integrated_lufs=-16.8, true_peak_dbtp=-1.5, loudness_range_lu=11.0
)


def _loud(path, seconds=6.0, amplitude=0.05, peaks=False):
    """A quiet voice-like signal (tones that change), with clipping peaks."""
    rate = RATE
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        frames = []
        for index in range(int(seconds * rate)):
            frequency = 180 + 120 * ((index // (rate // 4)) % 3)
            value = amplitude * math.sin(2 * math.pi * frequency * index / rate)
            if peaks and index % rate == 0:
                value = 0.999
            frames.append(struct.pack("<h", int(max(-1, min(1, value)) * 32767)))
        output.writeframes(b"".join(frames))
    return path


def _ebur128(path):
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-af",
         "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    summary = result.stderr[result.stderr.rfind("Summary:"):]
    integrated = float(summary.split("I:")[1].split("LUFS")[0])
    peak = float(summary.split("Peak:")[1].split("dBFS")[0])
    return integrated, peak


def test_quiet_voice_with_peaks_ends_at_the_level_without_clipping(tmp_path):
    source = _loud(tmp_path / "in.wav", peaks=True)

    result = normalize_loudness(source, tmp_path / "out.wav", TARGET, RATE)

    integrated, peak = _ebur128(tmp_path / "out.wav")
    assert integrated == pytest.approx(-16.8, abs=1.0)
    assert peak <= -1.0
    assert result.input_lufs < -25
    assert result.output_true_peak_dbtp <= -1.0
    with wave.open(str(tmp_path / "out.wav")) as output:
        assert output.getframerate() == RATE
        assert output.getnchannels() == 1
        assert output.getsampwidth() == 2
        assert output.getnframes() / RATE == pytest.approx(6.0, abs=0.05)


def test_silence_cannot_be_leveled(tmp_path):
    source = _write_wav(tmp_path / "silencio.wav", 4, tone=False)

    with pytest.raises(LoudnessError, match="silencio"):
        normalize_loudness(source, tmp_path / "out.wav", TARGET, RATE)


def test_ffmpeg_failure_is_a_spanish_loudness_error(tmp_path):
    with pytest.raises(LoudnessError, match="FFmpeg no pudo igualar el volumen"):
        normalize_loudness(tmp_path / "no_existe.wav", tmp_path / "out.wav", TARGET, RATE)


def test_missing_measure_is_a_spanish_loudness_error(tmp_path):
    with pytest.raises(LoudnessError, match="input_tp"):
        normalize_loudness(
            tmp_path / "a.wav",
            tmp_path / "b.wav",
            TARGET,
            RATE,
            run=lambda command: '{"input_i": "-20"}',
        )


def test_output_without_json_is_a_spanish_loudness_error(tmp_path):
    with pytest.raises(LoudnessError, match="no devolvió la medida"):
        normalize_loudness(
            tmp_path / "a.wav", tmp_path / "b.wav", TARGET, RATE, run=lambda c: "nada"
        )


def test_second_pass_uses_the_first_measures_and_the_declared_target(tmp_path):
    commands = []
    measures = (
        '{"input_i": "-23.6", "input_tp": "0.3", "input_lra": "3.1",'
        ' "input_thresh": "-34.0", "target_offset": "0.2"}'
    )

    def run(command):
        commands.append(command)
        if len(commands) == 2:
            Path(command[-1]).write_bytes(b"RIFF")
            return (
                '{"output_i": "-16.9", "output_tp": "-1.6",'
                ' "normalization_type": "dynamic"}'
            )
        return measures

    result = normalize_loudness(
        tmp_path / "a.wav", tmp_path / "b.wav", TARGET, 24000, run=run
    )

    assert commands[0][commands[0].index("-af") + 1] == (
        "loudnorm=I=-16.8:TP=-1.5:LRA=11:print_format=json"
    )
    assert commands[1][commands[1].index("-af") + 1] == (
        "loudnorm=I=-16.8:TP=-1.5:LRA=11:measured_I=-23.6:measured_TP=0.3:"
        "measured_LRA=3.1:measured_thresh=-34:offset=0.2:linear=true:"
        "print_format=json"
    )
    assert commands[1][commands[1].index("-ar") + 1] == "24000"
    assert result.output_lufs == -16.9
    assert result.normalization_type == "dynamic"


@pytest.mark.parametrize(
    ("document", "expected"),
    (
        ({"integrated_lufs": -16, "true_peak_dbtp": 0.5, "loudness_range_lu": 11}, "true_peak_dbtp"),
        ({"integrated_lufs": -80, "true_peak_dbtp": -1, "loudness_range_lu": 11}, "integrated_lufs"),
        ({"integrated_lufs": -16, "true_peak_dbtp": -1, "loudness_range_lu": 0}, "loudness_range_lu"),
        ({"integrated_lufs": True, "true_peak_dbtp": -1, "loudness_range_lu": 11}, "integrated_lufs"),
        ({"integrated_lufs": -16, "true_peak_dbtp": -1}, "loudness_range_lu"),
        ({"integrated_lufs": -16, "true_peak_dbtp": -1, "loudness_range_lu": 11, "x": 1}, "x"),
        ([], "objeto"),
    ),
)
def test_invalid_loudness_is_a_spanish_configuration_error(document, expected):
    voice = copy.deepcopy(_project_document()["voice"])
    voice.update(voice_id="v", display_name="V", loudness=document)

    with pytest.raises(TtsVoiceConfigurationError) as caught:
        load_tts_voice_configuration(voice)

    assert expected in str(caught.value)


def test_built_in_voices_declare_no_loudness():
    for path in (REPOSITORY_ROOT / "config/voice_configs").glob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        assert load_tts_voice_configuration(document).loudness is None, path.name


class _StagingBackend:
    backend_key = "test_backend"

    def __init__(self, source):
        self.source = source

    def synthesize(self, request):
        staged = request.workspace.path / "voz.wav"
        staged.write_bytes(self.source.read_bytes())
        return TtsSynthesisResult(
            staged_audio=TtsAudioArtifact(
                path=staged, container="wav", codec="pcm_s16le",
                sample_rate_hz=RATE, channels=1,
            ),
            word_timings=None,
        )


class _Manager:
    def __init__(self, configuration):
        self.configuration = configuration

    def get_tts_voice_configuration(self):
        return self.configuration


def _voice(loudness=None):
    document = {
        "kind": "tts_voice",
        "voice_id": "test_voice",
        "display_name": "Voz de prueba",
        "backend_key": "test_backend",
        "language": "es-ES",
        "prosody": {"speaking_rate": 1.0, "volume_gain_db": 0.0},
        "backend_options": {},
    }
    if loudness is not None:
        document["loudness"] = loudness
    return load_tts_voice_configuration(document)


def _published(tmp_path, configuration):
    source = _loud(tmp_path / "fuente.wav", peaks=True)
    builder = VoiceBuilder(
        config_manager=_Manager(configuration),
        backend_registry=TtsBackendRegistry((_StagingBackend(source),)),
        workspace_parent=tmp_path / "ws",
    )
    output = builder.build("Hola.", output_path=tmp_path / "voz.mp3")
    return builder, output


def test_voice_with_loudness_is_published_at_its_level(tmp_path, run_log_text):
    builder, output = _published(
        tmp_path,
        _voice({"integrated_lufs": -16.8, "true_peak_dbtp": -1.5, "loudness_range_lu": 11}),
    )

    integrated, peak = _ebur128(output)
    assert integrated == pytest.approx(-16.8, abs=1.0)
    assert peak < 0
    assert builder.last_voice_name == "Voz de prueba"
    record = run_log_text()
    assert "Voz: Voz de prueba" in record
    assert "Volumen de la voz igualado: " in record
    assert "objetivo -16,8 LUFS, pico máximo -1,5 dBTP" in record
    assert list((tmp_path / "ws").iterdir()) == []


def test_voice_without_loudness_is_published_as_the_backend_wrote_it(tmp_path, run_log_text):
    builder, output = _published(tmp_path, _voice())

    integrated, _ = _ebur128(output)
    assert integrated < -25
    assert "Volumen de la voz igualado" not in run_log_text()


def test_loudness_failure_names_the_voice_and_never_changes_it(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise LoudnessError("FFmpeg no pudo igualar el volumen (roto).")

    monkeypatch.setattr("app.modules.audio.voice_builder.normalize_loudness", fail)

    with pytest.raises(OperationalError) as caught:
        _published(
            tmp_path,
            _voice({"integrated_lufs": -16.8, "true_peak_dbtp": -1.5, "loudness_range_lu": 11}),
        )

    context = caught.value.context
    assert context.family == "AUDIO"
    assert context.user_message == (
        "No se pudo igualar el volumen de la voz «Voz de prueba»: FFmpeg no pudo "
        "igualar el volumen (roto)."
    )
    assert "no cambia de voz por su cuenta" in context.recommended_action
    assert not (tmp_path / "voz.mp3").exists()


# --- the coordinator checks the cloned voice before anything else -----------


def test_cloned_voice_is_checked_before_the_project_is_prepared(monkeypatch):
    from app.modules.standard.execution_coordinator import (
        StandardExecutionCoordinator,
    )

    events = []

    class _Config:
        def get_tts_voice_configuration(self):
            events.append("voice")
            raise create_operational_error(
                family="AUDIO",
                user_message="La grabación no vale.",
                recommended_action="Otra.",
                operation="Preparar la voz clonada",
            )

    class _Project:
        def setup(self):
            events.append("setup")

    with pytest.raises(OperationalError, match="La grabación no vale."):
        StandardExecutionCoordinator().run(
            route=_route(cloned_voice="Juan"),
            subtitle_profile_key=None,
            operational_profile_key=None,
            config_manager=_Config(),
            project=_Project(),
            pipeline_start=0.0,
        )

    assert events == ["voice"]


def test_a_built_in_voice_is_not_loaded_before_the_project():
    from app.modules.standard.execution_coordinator import (
        StandardExecutionCoordinator,
    )

    events = []

    class _Config:
        def get_tts_voice_configuration(self):
            events.append("voice")

        def get_ai_config(self):
            raise RuntimeError("parar aquí")

    class _Project:
        def setup(self):
            events.append("setup")

    with pytest.raises(RuntimeError, match="parar aquí"):
        StandardExecutionCoordinator().run(
            route=_route(voice_config_id="piper_davefx"),
            subtitle_profile_key=None,
            operational_profile_key=None,
            config_manager=_Config(),
            project=_Project(),
            pipeline_start=0.0,
        )

    assert events == ["setup"]
