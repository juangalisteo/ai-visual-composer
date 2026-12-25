"""Chatterbox reads several texts with one load of its model (CHR).

The TRADUCTOR used to load Chatterbox once per phrase (30-40 s each). Now
``VoiceBuilder.build_many`` hands every phrase to ``synthesize_many`` and the
worker reads them all in one process. The worker process is simulated: these
tests never load torch or the model. They check that each text comes out as
``synthesize`` would make it alone, the progress per text, the error that
names the phrase where the process stopped, the random state restored per
text with a seed, and that voices without the capability read text by text.
"""

from dataclasses import replace as dataclasses_replace
import json
from pathlib import Path
import random
import sys
import types
import wave

import pytest

from app.modules.audio.external_tts_process import (
    ExternalTtsProcess,
    SpeechSegment,
)
from app.modules.audio.tts_backend_registry import TtsBackendRegistry
from app.modules.audio.tts_contracts import (
    ResolvedTtsVoice,
    TtsAudioArtifact,
    TtsBackendError,
    TtsBackendErrorKind,
    TtsBatchSynthesisRequest,
    TtsProsody,
    TtsSynthesisResult,
    TtsSynthesisWorkspace,
    TtsVoiceConfigurationError,
)
from app.modules.audio.voice_builder import VoiceBuilder
from app.modules.audio.workers import chatterbox_worker
from app.shared.operational_error import OperationalError
from tests.test_chatterbox_backend import (
    RATE,
    FakeWorker,
    _backend,
    _options,
    _project,
    _request,
)


# Text 1 is two segments with max_characters 20; text 2 is one.
TEXTS = ("Primera frase. Segunda frase.", "Tercera frase.")
FRAMES = (1200, 2400, 3600)
SENTENCE_PAUSE_FRAMES = round(0.5 * RATE)


def _voice(*, seed=None, options=None, backend_key="chatterbox_multilingual"):
    return ResolvedTtsVoice(
        voice_id="test_voice",
        backend_key=backend_key,
        backend_voice_id=None,
        language="es-ES",
        prosody=TtsProsody(sentence_pause_seconds=0.5, paragraph_pause_seconds=0.25),
        backend_options=_options() if options is None else options,
        seed=seed,
    )


def _batch(tmp_path, texts=TEXTS, **voice):
    workspace = tmp_path / "batch_workspace"
    workspace.mkdir(exist_ok=True)
    return TtsBatchSynthesisRequest(
        texts=texts,
        voice=_voice(**voice),
        workspace=TtsSynthesisWorkspace(workspace_id="batch", path=workspace),
    )


def _frames(path):
    with wave.open(str(path), "rb") as audio:
        assert (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) == (
            1,
            2,
            RATE,
        )
        return audio.readframes(audio.getnframes())


class StoppingWorker(FakeWorker):
    """Writes ``written`` segments and then ends with ``result``."""

    def __init__(self, written, result, exit_code=1):
        super().__init__(result=result, exit_code=exit_code)
        self.written = written

    def __call__(self, command, *, env, cwd, log_path, on_line):
        request = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        self.calls.append({"request": request})
        log_path.write_text(
            "Traceback\nRuntimeError: CUDA out of memory\n", encoding="utf-8"
        )
        segments = request["segments"]
        for index, segment in enumerate(segments[: self.written]):
            from tests.test_chatterbox_backend import _write_wav

            _write_wav(Path(segment["output"]), self.frames[index])
            on_line(f"AIVC_PROGRESS {index + 1} {len(segments)}")
        if self.result != {}:
            Path(request["result"]).write_text(
                json.dumps(self.result), encoding="utf-8"
            )
        return self.exit_code


# --- one process for every text ----------------------------------------------


def test_every_text_is_read_in_one_process_and_joined_as_if_read_alone(tmp_path):
    root = _project(tmp_path)
    worker = FakeWorker(frames=FRAMES)

    results = _backend(root, worker).synthesize_many(_batch(root))

    assert len(worker.calls) == 1
    request = worker.calls[0]["request"]
    assert [segment["text"] for segment in request["segments"]] == [
        "Primera frase.",
        "Segunda frase.",
        "Tercera frase.",
    ]
    assert [result.staged_audio.path.name for result in results] == [
        "chatterbox_audio_001.wav",
        "chatterbox_audio_002.wav",
    ]
    first, second = results
    assert first.pauses[0].start_seconds == pytest.approx(1200 / RATE)
    assert first.pauses[0].end_seconds == pytest.approx(
        (1200 + SENTENCE_PAUSE_FRAMES) / RATE
    )
    assert second.pauses == ()
    assert (
        len(_frames(first.staged_audio.path)) // 2
        == 1200 + SENTENCE_PAUSE_FRAMES + 2400
    )
    assert len(_frames(second.staged_audio.path)) // 2 == 3600

    # The same bytes as each text read alone with ``synthesize``.
    alone = []
    for text, frames in ((TEXTS[0], FRAMES[:2]), (TEXTS[1], FRAMES[2:])):
        single_root = tmp_path / f"alone_{len(alone)}"
        single_root.mkdir()
        _project(single_root)
        result = _backend(single_root, FakeWorker(frames=frames)).synthesize(
            _request(single_root, text=text)
        )
        alone.append((_frames(result.staged_audio.path), result.pauses))
    assert [(_frames(r.staged_audio.path), r.pauses) for r in results] == alone
    for result in results:
        assert result.staged_audio == TtsAudioArtifact(
            path=result.staged_audio.path,
            container="wav",
            codec="pcm_s16le",
            sample_rate_hz=RATE,
            channels=1,
        )
        assert result.word_timings is None


def test_each_text_is_announced_when_its_last_segment_is_written(tmp_path):
    root = _project(tmp_path)
    read = []

    _backend(root, FakeWorker(frames=FRAMES)).synthesize_many(
        _batch(root), on_text_read=read.append
    )

    assert read == [1, 2]


def test_without_a_listener_the_texts_are_read_all_the_same(tmp_path):
    root = _project(tmp_path)

    results = _backend(root, FakeWorker(frames=FRAMES)).synthesize_many(_batch(root))

    assert len(results) == 2


@pytest.mark.parametrize("seed", (None, 1234))
def test_only_the_first_segment_of_each_later_text_restores_the_random_state(
    tmp_path, seed
):
    root = _project(tmp_path)
    worker = FakeWorker(frames=FRAMES + (4800,))

    _backend(root, worker).synthesize_many(
        _batch(root, texts=TEXTS + ("Cuarta frase.",), seed=seed)
    )

    request = worker.calls[0]["request"]
    assert request["seed"] == seed
    assert [
        segment.get("restore_random", False) for segment in request["segments"]
    ] == [
        False,
        False,
        True,
        True,
    ]
    assert all(
        segment.get("restore_random") in (None, True) for segment in request["segments"]
    )


def test_the_second_segment_of_a_later_text_keeps_the_random_state_running(tmp_path):
    root = _project(tmp_path)
    worker = FakeWorker(frames=FRAMES)

    # The second text is two segments: only its first restores the state.
    _backend(root, worker).synthesize_many(
        _batch(root, texts=(TEXTS[1], TEXTS[0]), seed=5)
    )

    assert [
        segment.get("restore_random", False)
        for segment in worker.calls[0]["request"]["segments"]
    ] == [False, True, False]


def test_one_text_alone_never_asks_to_restore_the_random_state(tmp_path):
    root = _project(tmp_path)
    worker = FakeWorker(frames=FRAMES)

    _backend(root, worker).synthesize(_request(root, seed=7))

    assert all(
        "restore_random" not in segment
        for segment in worker.calls[0]["request"]["segments"]
    )


# --- errors -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("written", "expected"),
    (
        (
            0,
            "Chatterbox se paró en la frase 1 de 2: Chatterbox falló: RuntimeError: CUDA out of memory",
        ),
        (
            1,
            "Chatterbox se paró en la frase 1 de 2: Chatterbox falló: RuntimeError: CUDA out of memory",
        ),
        (
            2,
            "Chatterbox se paró en la frase 2 de 2: Chatterbox falló: RuntimeError: CUDA out of memory",
        ),
        (
            3,
            "Chatterbox leyó las 2 frases, pero falló al terminar: Chatterbox falló: RuntimeError: CUDA out of memory",
        ),
    ),
)
def test_a_worker_that_stops_says_in_which_phrase(tmp_path, written, expected):
    root = _project(tmp_path)
    worker = StoppingWorker(
        written,
        {
            "status": "error",
            "kind": "synthesis",
            "message": "RuntimeError: CUDA out of memory",
        },
    )

    with pytest.raises(TtsBackendError) as caught:
        _backend(root, worker).synthesize_many(_batch(root))

    assert caught.value.diagnostic.detail == expected
    assert caught.value.diagnostic.kind is TtsBackendErrorKind.SYNTHESIS


def test_a_crash_without_result_says_in_which_phrase_and_shows_the_log(tmp_path):
    root = _project(tmp_path)

    with pytest.raises(TtsBackendError) as caught:
        _backend(root, StoppingWorker(2, {}, exit_code=3)).synthesize_many(_batch(root))

    assert caught.value.diagnostic.detail == (
        "Chatterbox se paró en la frase 2 de 2: el proceso de Chatterbox terminó "
        "(código 3) sin dejar su resultado. Última línea de su registro: "
        "«RuntimeError: CUDA out of memory»."
    )


def test_a_missing_gpu_keeps_its_kind_and_names_the_phrase(tmp_path):
    root = _project(tmp_path)
    worker = StoppingWorker(
        0,
        {"status": "error", "kind": "resource_unavailable", "message": "sin GPU"},
    )

    with pytest.raises(TtsBackendError) as caught:
        _backend(root, worker).synthesize_many(_batch(root))

    assert caught.value.diagnostic.kind is TtsBackendErrorKind.RESOURCE_UNAVAILABLE
    assert caught.value.diagnostic.detail == (
        "Chatterbox se paró en la frase 1 de 2: Chatterbox falló: sin GPU"
    )


def test_a_worker_configuration_error_stays_a_config_error(tmp_path):
    root = _project(tmp_path)
    worker = StoppingWorker(
        0,
        {"status": "error", "kind": "configuration", "message": "protocolo"},
    )

    with pytest.raises(TtsVoiceConfigurationError, match="^Chatterbox: protocolo$"):
        _backend(root, worker).synthesize_many(_batch(root))


def test_a_segment_that_cannot_be_joined_names_its_phrase(tmp_path):
    root = _project(tmp_path)
    worker = FakeWorker(frames=FRAMES)

    def lose_the_last_segment(command, **arguments):
        exit_code = worker(command, **arguments)
        request = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        Path(request["segments"][-1]["output"]).unlink()
        return exit_code

    with pytest.raises(TtsBackendError) as caught:
        _backend(root, lose_the_last_segment).synthesize_many(_batch(root))

    assert caught.value.diagnostic.kind is TtsBackendErrorKind.AUDIO_INVALID
    assert caught.value.diagnostic.detail == (
        "frase 2 de 2: Falta el audio de una frase: segment_003.wav."
    )


def test_a_phrase_without_letters_is_a_config_error_naming_it(tmp_path):
    root = _project(tmp_path)
    worker = FakeWorker(frames=FRAMES)

    with pytest.raises(
        TtsVoiceConfigurationError,
        match="^la frase 2 de 2 no tiene nada que leer.$",
    ):
        _backend(root, worker).synthesize_many(_batch(root, texts=("Hola.", "...")))

    assert worker.calls == []


def test_a_batch_request_of_another_type_or_backend_is_rejected(tmp_path):
    root = _project(tmp_path)
    backend = _backend(root, FakeWorker())

    with pytest.raises(TtsBackendError, match="no es válida") as caught:
        backend.synthesize_many(_request(root))
    assert caught.value.diagnostic.kind is TtsBackendErrorKind.CONFIGURATION
    with pytest.raises(TtsBackendError, match="otro backend") as caught:
        backend.synthesize_many(_batch(root, backend_key="dummy_backend"))
    assert caught.value.diagnostic.kind is TtsBackendErrorKind.CONFIGURATION


def test_the_batch_checks_the_voice_document_like_one_text(tmp_path):
    root = _project(tmp_path)
    options = _options(synthesis={"speed": 1.0})

    with pytest.raises(TtsVoiceConfigurationError, match="speed"):
        _backend(root, FakeWorker()).synthesize_many(_batch(root, options=options))
    options = _options(segment_trim={"threshold_db": -40.0})
    with pytest.raises(TtsVoiceConfigurationError, match="segment_trim"):
        _backend(root, FakeWorker(frames=FRAMES)).synthesize_many(
            _batch(root, options=options)
        )


def test_run_groups_needs_segments_in_every_group(tmp_path):
    process = ExternalTtsProcess(launcher=None)
    segment = SpeechSegment(text="Hola.", pause_after_seconds=0.0)

    for groups in ((), ((segment,), ())):
        with pytest.raises(ValueError, match="at least one segment"):
            process.run_groups(
                engine_label="Chatterbox",
                runtime=None,
                worker_path=Path("worker.py"),
                workspace=tmp_path,
                groups=groups,
                seed=None,
                engine_request={},
            )


def test_batch_request_contract(tmp_path):
    workspace = TtsSynthesisWorkspace(workspace_id="w", path=tmp_path)
    request = TtsBatchSynthesisRequest(
        texts=[" Uno ", "Dos"], voice=_voice(), workspace=workspace
    )
    assert request.texts == ("Uno", "Dos")
    with pytest.raises(TypeError):
        TtsBatchSynthesisRequest(texts="Uno", voice=_voice(), workspace=workspace)
    with pytest.raises(ValueError):
        TtsBatchSynthesisRequest(texts=(), voice=_voice(), workspace=workspace)
    with pytest.raises(ValueError):
        TtsBatchSynthesisRequest(
            texts=("Uno", " "), voice=_voice(), workspace=workspace
        )
    with pytest.raises(TypeError):
        TtsBatchSynthesisRequest(texts=("Uno",), voice=None, workspace=workspace)
    with pytest.raises(TypeError):
        TtsBatchSynthesisRequest(texts=("Uno",), voice=_voice(), workspace=tmp_path)


# --- the record of the run ----------------------------------------------------


def test_the_load_and_reading_times_go_to_the_record_only(
    tmp_path, capsys, run_log_text
):
    root = _project(tmp_path)
    worker = FakeWorker(
        frames=FRAMES,
        result={
            "status": "ok",
            "sample_rate": RATE,
            "load_seconds": 31.456,
            "generation_seconds": 12.5,
        },
    )

    _backend(root, worker).synthesize_many(_batch(root))

    assert (
        "Chatterbox: modelo cargado en 31.46 s; lectura de todas las partes en 12.50 s"
        in run_log_text()
    )
    assert "cargado" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "timings",
    (
        {},
        {"load_seconds": 1.0},
        {"generation_seconds": 1.0},
        {"load_seconds": True, "generation_seconds": 1.0},
        {"load_seconds": "1", "generation_seconds": 1.0},
    ),
)
def test_a_result_without_both_times_writes_no_time_line(
    tmp_path, run_log_text, timings
):
    root = _project(tmp_path)
    worker = FakeWorker(
        frames=FRAMES, result={"status": "ok", "sample_rate": RATE, **timings}
    )

    _backend(root, worker).synthesize_many(_batch(root))

    assert "modelo cargado" not in run_log_text()


# --- the worker restores the random state ------------------------------------


class _FakeWav:
    def __init__(self, value):
        self.value = value

    def squeeze(self, _axis):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return [self.value]


def _fake_engine(monkeypatch, events):
    """numpy, soundfile, torch and chatterbox stand-ins that log each step."""
    numpy = types.ModuleType("numpy")
    numpy.float32 = "float32"
    numpy_state = {"value": 0}

    class _NumpyRandom:
        @staticmethod
        def seed(value):
            numpy_state["value"] = value

        @staticmethod
        def get_state():
            return numpy_state["value"]

        @staticmethod
        def set_state(value):
            events.append(("numpy", value))
            numpy_state["value"] = value

    class _Array(list):
        def reshape(self, _shape):
            return self

    numpy.random = _NumpyRandom
    numpy.asarray = lambda data, dtype=None: _Array(data)

    soundfile = types.ModuleType("soundfile")
    soundfile.write = lambda path, audio, rate, subtype: events.append(
        ("write", list(audio))
    )

    torch_state = {"value": 0}
    torch = types.ModuleType("torch")

    class _Cuda:
        @staticmethod
        def is_available():
            return False

    torch.cuda = _Cuda
    torch.manual_seed = lambda value: torch_state.update(value=value)
    torch.get_rng_state = lambda: torch_state["value"]

    def set_rng_state(value):
        events.append(("torch", value))
        torch_state["value"] = value

    torch.set_rng_state = set_rng_state

    class _Model:
        sr = RATE

        @classmethod
        def from_local(cls, checkpoint_dir, device):
            # Loading draws from the random sources.
            torch_state["value"] += 100
            numpy_state["value"] += 100
            random.random()
            return cls()

        def generate(self, text, language_id, **synthesis):
            # Each reading draws from the random sources too.
            value = (torch_state["value"], numpy_state["value"])
            torch_state["value"] += 1
            numpy_state["value"] += 1
            events.append(("generate", text, value))
            events.append(("python", text, random.random()))
            return _FakeWav(value[0])

    mtl_tts = types.ModuleType("chatterbox.mtl_tts")
    mtl_tts.ChatterboxMultilingualTTS = _Model
    chatterbox = types.ModuleType("chatterbox")
    chatterbox.mtl_tts = mtl_tts
    for name, module in (
        ("numpy", numpy),
        ("soundfile", soundfile),
        ("torch", torch),
        ("chatterbox", chatterbox),
        ("chatterbox.mtl_tts", mtl_tts),
    ):
        monkeypatch.setitem(sys.modules, name, module)


def _worker_request(tmp_path, seed):
    return {
        "device": "cpu",
        "seed": seed,
        "checkpoint_dir": str(tmp_path),
        "language_id": "es",
        "synthesis": {},
        "segments": [
            {"text": "a1", "output": str(tmp_path / "1.wav")},
            {"text": "a2", "output": str(tmp_path / "2.wav")},
            {"text": "b1", "output": str(tmp_path / "3.wav"), "restore_random": True},
            {"text": "c1", "output": str(tmp_path / "4.wav"), "restore_random": True},
        ],
    }


def test_with_a_seed_each_text_starts_from_the_state_after_loading(
    tmp_path, monkeypatch, capsys
):
    events = []
    _fake_engine(monkeypatch, events)
    python_state = random.getstate()
    try:
        rate, timings = chatterbox_worker.synthesize(_worker_request(tmp_path, 1234))
        after_python = random.random()
    finally:
        random.setstate(python_state)

    generated = [event for event in events if event[0] == "generate"]
    # Seed 1234 + 100 of the load: a1 and b1 and c1 start there; a2 follows a1.
    assert generated == [
        ("generate", "a1", (1334, 1334)),
        ("generate", "a2", (1335, 1335)),
        ("generate", "b1", (1334, 1334)),
        ("generate", "c1", (1334, 1334)),
    ]
    assert events.count(("torch", 1334)) == 2
    assert events.count(("numpy", 1334)) == 2
    python_draws = {event[1]: event[2] for event in events if event[0] == "python"}
    assert python_draws["a1"] == python_draws["b1"] == python_draws["c1"]
    assert python_draws["a2"] != python_draws["a1"]
    # Python's own random source goes back too: c1 drew the second number.
    reference = random.Random(1234)
    reference.random()
    reference.random()
    assert after_python == reference.random()
    assert rate == RATE
    assert set(timings) == {"load_seconds", "generation_seconds"}
    assert capsys.readouterr().out.splitlines() == [
        "AIVC_PROGRESS 1 4",
        "AIVC_PROGRESS 2 4",
        "AIVC_PROGRESS 3 4",
        "AIVC_PROGRESS 4 4",
    ]


def test_without_a_seed_the_random_state_is_never_touched(tmp_path, monkeypatch):
    events = []
    _fake_engine(monkeypatch, events)

    chatterbox_worker.synthesize(_worker_request(tmp_path, None))

    assert [event for event in events if event[0] in ("torch", "numpy")] == []
    generated = [event[2] for event in events if event[0] == "generate"]
    assert generated == [(100, 100), (101, 101), (102, 102), (103, 103)]
    draws = [event[2] for event in events if event[0] == "python"]
    assert len(set(draws)) == 4


def test_the_cuda_state_is_kept_and_restored_when_there_is_a_gpu():
    calls = []

    class _Cuda:
        @staticmethod
        def is_available():
            return True

        @staticmethod
        def get_rng_state_all():
            return ["gpu0"]

        @staticmethod
        def set_rng_state_all(state):
            calls.append(("cuda", state))

    class _Torch:
        cuda = _Cuda

        @staticmethod
        def get_rng_state():
            return "cpu"

        @staticmethod
        def set_rng_state(state):
            calls.append(("torch", state))

    class _NumpyRandom:
        @staticmethod
        def get_state():
            return "np"

        @staticmethod
        def set_state(state):
            calls.append(("numpy", state))

    class _Numpy:
        random = _NumpyRandom

    state = chatterbox_worker.capture_random_state(_Numpy, _Torch)
    assert state["cuda"] == ["gpu0"]
    saved = random.getstate()
    try:
        chatterbox_worker.restore_random_state(state, _Numpy, _Torch)
    finally:
        random.setstate(saved)
    assert calls == [("numpy", "np"), ("torch", "cpu"), ("cuda", ["gpu0"])]


# --- VoiceBuilder.build_many --------------------------------------------------


class _ConfigurationManager:
    def __init__(self, voice):
        self.voice = voice

    def get_tts_voice_configuration(self):
        return types.SimpleNamespace(voice=self.voice, display_name="Voz de prueba")


class _BatchBackend:
    """A backend with ``synthesize_many``: one call for every text."""

    backend_key = "chatterbox_multilingual"

    def __init__(self, *, error=None, missing=0):
        self.error = error
        self.missing = missing
        self.batches = []
        self.single = []

    def synthesize(self, request):
        self.single.append(request.text)
        raise AssertionError(
            "a backend with synthesize_many is not called text by text"
        )

    def synthesize_many(self, request, on_text_read=None):
        self.batches.append(request)
        if self.error is not None:
            raise self.error
        results = []
        for number, text in enumerate(request.texts, start=1):
            path = request.workspace.path / f"staged_{number}.wav"
            path.write_bytes(text.encode("utf-8"))
            results.append(
                TtsSynthesisResult(
                    staged_audio=TtsAudioArtifact(
                        path=path,
                        container="wav",
                        codec="pcm_s16le",
                        sample_rate_hz=RATE,
                        channels=1,
                    ),
                    word_timings=None,
                )
            )
            if on_text_read is not None:
                on_text_read(number)
        return tuple(results[: len(results) - self.missing])


class _SingleBackend(_BatchBackend):
    """A backend without ``synthesize_many`` (Piper): text by text."""

    synthesize_many = None

    def synthesize(self, request):
        self.single.append(request.text)
        path = request.workspace.path / "staged.wav"
        path.write_bytes(request.text.encode("utf-8"))
        return TtsSynthesisResult(
            staged_audio=TtsAudioArtifact(
                path=path,
                container="wav",
                codec="pcm_s16le",
                sample_rate_hz=RATE,
                channels=1,
            ),
            word_timings=None,
        )


def _builder(tmp_path, backend):
    return VoiceBuilder(
        config_manager=_ConfigurationManager(_voice()),
        backend_registry=TtsBackendRegistry((backend,)),
        workspace_parent=tmp_path / "workspaces",
    )


def test_build_many_reads_every_text_in_one_call_and_publishes_each(tmp_path, capsys):
    backend = _BatchBackend()
    outputs = [tmp_path / "out" / "voz_001.wav", tmp_path / "out" / "voz_002.wav"]
    read = []

    paths = _builder(tmp_path, backend).build_many(
        TEXTS, outputs, on_text_read=read.append
    )

    assert paths == tuple(outputs)
    assert len(backend.batches) == 1
    assert backend.batches[0].texts == TEXTS
    assert [path.read_text(encoding="utf-8") for path in outputs] == list(TEXTS)
    assert read == [1, 2]
    assert backend.single == []
    # The private workspace is removed; no start or end lines on screen.
    assert list((tmp_path / "workspaces").iterdir()) == []
    assert capsys.readouterr().out == ""


def test_build_many_reads_text_by_text_when_the_voice_cannot_batch(tmp_path):
    backend = _SingleBackend()
    outputs = [tmp_path / "voz_001.wav", tmp_path / "voz_002.wav"]
    read = []

    paths = _builder(tmp_path, backend).build_many(
        TEXTS, outputs, on_text_read=read.append
    )

    assert paths == tuple(outputs)
    assert backend.single == list(TEXTS)
    assert backend.batches == []
    assert [path.read_text(encoding="utf-8") for path in outputs] == list(TEXTS)
    assert read == [1, 2]


def test_build_many_without_a_listener(tmp_path):
    for backend in (_BatchBackend(), _SingleBackend()):
        outputs = [tmp_path / f"{type(backend).__name__}_{n}.wav" for n in (1, 2)]
        assert _builder(tmp_path, backend).build_many(TEXTS, outputs) == tuple(outputs)


@pytest.mark.parametrize(
    ("texts", "outputs", "message"),
    (
        (("Uno",), ("a.wav", "b.wav"), "Cada texto necesita su archivo de voz."),
        ((), (), "No se puede generar voz a partir de un texto vacío."),
        (
            ("Uno", "  "),
            ("a.wav", "b.wav"),
            "No se puede generar voz a partir de un texto vacío.",
        ),
    ),
)
def test_build_many_rejects_wrong_input(tmp_path, texts, outputs, message):
    backend = _BatchBackend()

    with pytest.raises(ValueError) as caught:
        _builder(tmp_path, backend).build_many(
            texts, [tmp_path / name for name in outputs]
        )

    assert str(caught.value) == message
    assert backend.batches == []


def test_a_batch_that_fails_is_an_audio_error_naming_the_voice_and_never_changes_it(
    tmp_path,
):
    error = TtsBackendError(
        __import__(
            "app.modules.audio.tts_contracts", fromlist=["x"]
        ).TtsBackendDiagnostic(
            kind=TtsBackendErrorKind.SYNTHESIS,
            detail="Chatterbox se paró en la frase 2 de 2: Chatterbox falló: sin memoria.",
        )
    )
    backend = _BatchBackend(error=error)
    outputs = [tmp_path / "voz_001.wav", tmp_path / "voz_002.wav"]

    with pytest.raises(OperationalError) as caught:
        _builder(tmp_path, backend).build_many(TEXTS, outputs)

    context = caught.value.context
    assert context.family == "AUDIO"
    assert context.user_message == (
        "No se pudo generar la voz «Voz de prueba»: Chatterbox se paró en la "
        "frase 2 de 2: Chatterbox falló: sin memoria."
    )
    assert "no cambia de voz" in context.recommended_action
    assert backend.single == []
    assert not any(path.exists() for path in outputs)
    assert list((tmp_path / "workspaces").iterdir()) == []


def test_a_batch_with_a_missing_audio_is_an_error(tmp_path):
    backend = _BatchBackend(missing=1)
    outputs = [tmp_path / "voz_001.wav", tmp_path / "voz_002.wav"]

    with pytest.raises(OperationalError) as caught:
        _builder(tmp_path, backend).build_many(TEXTS, outputs)

    assert caught.value.context.family == "AUDIO"
    assert not any(path.exists() for path in outputs)


def test_a_batch_audio_outside_the_private_workspace_is_never_published(tmp_path):
    class _Outside(_BatchBackend):
        def synthesize_many(self, request, on_text_read=None):
            results = super().synthesize_many(request, on_text_read)
            outside = tmp_path / "fuera.wav"
            outside.write_bytes(b"fuera")
            staged = dataclasses_replace(results[1].staged_audio, path=outside)
            return (results[0], dataclasses_replace(results[1], staged_audio=staged))

    outputs = [tmp_path / "voz_001.wav", tmp_path / "voz_002.wav"]

    with pytest.raises(OperationalError) as caught:
        _builder(tmp_path, _Outside()).build_many(TEXTS, outputs)

    assert caught.value.context.family == "AUDIO"
    assert caught.value.context.resource == str(outputs[1])
    assert not outputs[1].exists()


def test_a_batch_config_error_is_a_config_error(tmp_path):
    backend = _BatchBackend(error=TtsVoiceConfigurationError("falta algo."))

    with pytest.raises(OperationalError) as caught:
        _builder(tmp_path, backend).build_many(
            TEXTS, [tmp_path / "a.wav", tmp_path / "b.wav"]
        )

    assert caught.value.context.family == "CONFIG"
    assert caught.value.context.user_message == (
        "La configuración de la voz «Voz de prueba» no es válida: falta algo."
    )
