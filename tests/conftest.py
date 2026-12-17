from pathlib import Path
import tempfile

import pytest

from app.managers.font_manager import RUN_FALLBACK_NOTICES
from app.shared.run_log import RUN_LOG


@pytest.fixture(scope="session", autouse=True)
def _temporary_files_inside_the_project(request, tmp_path_factory):
    """``--basetemp`` (pyproject.toml) keeps ``tmp_path`` inside the project,
    but not ``tempfile``, which would use the user's TEMP, nor does pytest make
    its parent folder (tmp/ is not in Git, so a new clone does not have it)."""
    base = request.config.getoption("basetemp")
    if base:
        Path(base).parent.mkdir(parents=True, exist_ok=True)
    folder = str(tmp_path_factory.mktemp("tempfile"))
    with pytest.MonkeyPatch.context() as patch:
        for name in ("TEMP", "TMP", "TMPDIR"):
            patch.setenv(name, folder)
        patch.setattr(tempfile, "tempdir", folder)
        yield


@pytest.fixture(autouse=True)
def _fresh_font_fallback_notices():
    """Every test starts with an empty run registry of fallback warnings."""
    RUN_FALLBACK_NOTICES.reset()
    yield
    RUN_FALLBACK_NOTICES.reset()


@pytest.fixture(autouse=True)
def _no_run_log_in_output(request, monkeypatch):
    """``main.main()`` would start output/<proyecto>/registro.txt in the
    working directory; tests that need the real record ask for it with
    ``@pytest.mark.real_run_log`` (and work in their own folder)."""
    RUN_LOG.stop()
    if "real_run_log" not in request.keywords:
        monkeypatch.setattr(RUN_LOG, "start", lambda path: True)
    yield
    RUN_LOG.stop()


@pytest.fixture(autouse=True)
def _whisper_cuda_cache_outside_the_project(request, monkeypatch, tmp_path_factory):
    """``SubtitleBuilder`` creates the CUDA cache folder of config/whisper.json
    (models/whisper/_cache/cuda) before running Whisper; in a test run from the
    project folder that would be the project's. Tests get a pytest folder,
    made only if asked for; tests that need the declared folder ask for it with
    ``@pytest.mark.real_whisper_cuda_cache`` (and work in their own folder)."""
    if "real_whisper_cuda_cache" not in request.keywords:
        monkeypatch.setattr(
            "app.modules.subtitles.io.subtitle_builder.whisper_cuda_cache_dir",
            lambda: tmp_path_factory.mktemp("test_cuda_cache"),
        )


class _NoVoiceCorrection:
    """Leaves Whisper's files as they are (see ``_no_voice_detector_model``)."""

    def ensure_available(self, language):
        return None

    def apply(self, subtitle_path, timing_path, audio_path, language):
        return []


@pytest.fixture(autouse=True)
def _no_voice_detector_model(request, monkeypatch):
    """``SubtitleBuilder`` fits Whisper's times to the voice with Silero VAD,
    whose model (models/vad/silero_vad.onnx) is not in Git, nor is the one that
    places each word (models/alignment/): GitHub's tests do not have them.
    Tests get a correction that changes nothing; the correction itself is
    tested with a fake detector. Tests that need the real one ask for it with
    ``@pytest.mark.real_voice_detection``."""
    if "real_voice_detection" not in request.keywords:
        monkeypatch.setattr(
            "app.modules.subtitles.io.subtitle_builder.WhisperVoiceCorrection",
            _NoVoiceCorrection,
        )


@pytest.fixture(autouse=True)
def _no_owner_cloned_voices(request, monkeypatch):
    """The recordings of the folder declared in config/cloned_voices.json
    (assets/voces_clonadas, out of Git) are each user's own: with them the VOZ
    menu of the tests would change from one computer to another. Tests see
    that folder empty; other folders (a test's own) are read as they are.
    Tests that need the declared folder ask for it with
    ``@pytest.mark.real_cloned_voices``."""
    if "real_cloned_voices" in request.keywords:
        return
    from app.modules.audio.cloned_voices import (
        DEFAULT_TTS_PROJECT_ROOT,
        ClonedVoiceSettings,
    )

    declared = DEFAULT_TTS_PROJECT_ROOT / _declared_cloned_voices_folder()
    discover = ClonedVoiceSettings.discover

    def without_owner_recordings(settings):
        if settings.folder == declared:
            return ()
        return discover(settings)

    monkeypatch.setattr(ClonedVoiceSettings, "discover", without_owner_recordings)


def _declared_cloned_voices_folder():
    import json
    from pathlib import Path

    from app.modules.audio.cloned_voices import CLONED_VOICES_SETTINGS_PATH
    from app.modules.audio.tts_backend_runtime import DEFAULT_TTS_PROJECT_ROOT

    path = DEFAULT_TTS_PROJECT_ROOT / CLONED_VOICES_SETTINGS_PATH
    folder = json.loads(path.read_text(encoding="utf-8"))["folder"]
    return Path(folder)


@pytest.fixture
def run_log_text(tmp_path):
    """Start the real record of the run in ``tmp_path``; call it to read it."""
    from app.shared.run_log import RunLog

    path = tmp_path / "registro.txt"
    RunLog.start(RUN_LOG, path)
    return lambda: path.read_text(encoding="utf-8")
