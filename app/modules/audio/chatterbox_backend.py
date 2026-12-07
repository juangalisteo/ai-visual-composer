"""Chatterbox Multilingual implementation of the neutral TTS backend boundary.

Chatterbox needs its own Python environment (torch and its dependencies), so
it runs in a separate process (``external_tts_process``): the worker
``workers/chatterbox_worker.py`` loads the model from the declared checkpoint
folder, reads each segment of whole sentences and exits, freeing the GPU.
``synthesize_many`` reads several texts (the TRADUCTOR's phrases) with one
load of the model. Every path and parameter comes from the voice document;
this class only knows the worker and which options Chatterbox accepts. A
cloned voice (CV1a) declares ``reference.audio_path``: the worker prepares
that recording once, right after loading the model, and reads every segment
with it instead of the built-in voice.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from app.modules.audio.external_tts_process import (
    ExternalTtsProcess,
    SpeechSegment,
    join_segment_wavs,
    parse_external_tts_runtime,
    parse_segment_trim,
    parse_segmentation,
    reject_unknown_options,
    require_non_negative_number,
    require_options_mapping,
    resolve_project_path,
    split_speech_segments,
)
from app.modules.audio.tts_contracts import (
    ResolvedTtsVoice,
    TtsAudioArtifact,
    TtsBackendDiagnostic,
    TtsBackendError,
    TtsBackendErrorKind,
    TtsBatchSynthesisRequest,
    TtsPause,
    TtsSynthesisRequest,
    TtsSynthesisResult,
    TtsVoiceConfigurationError,
)


_BACKEND_KEY = "chatterbox_multilingual"
_ENGINE_LABEL = "Chatterbox"
_WORKER_PATH = Path(__file__).resolve().parent / "workers" / "chatterbox_worker.py"
_STAGED_AUDIO_NAME = "chatterbox_audio.wav"
_STAGED_BATCH_AUDIO_NAME = "chatterbox_audio_{number:03d}.wav"
# Files ChatterboxMultilingualTTS.from_local reads from the checkpoint folder.
_CHECKPOINT_FILES = (
    "ve.pt",
    "t3_mtl23ls_v2.safetensors",
    "s3gen.pt",
    "grapheme_mtl_merged_expanded_v1.json",
    "conds.pt",
)
_OPTION_FIELDS = frozenset(
    {"runtime", "model", "segmentation", "segment_trim", "synthesis", "reference"}
)
_MODEL_FIELDS = frozenset({"checkpoint_dir"})
# The recording of a cloned voice (CV1a), relative to the project folder.
_REFERENCE_FIELDS = frozenset({"audio_path"})
# Optional arguments of ChatterboxMultilingualTTS.generate.
_SYNTHESIS_FIELDS = frozenset(
    {
        "exaggeration",
        "cfg_weight",
        "temperature",
        "repetition_penalty",
        "min_p",
        "top_p",
    }
)


class ChatterboxBackend:
    """Synthesize one request with Chatterbox Multilingual's built-in voice
    or, with ``reference``, with the voice of a recording (cloned voice).

    Consecutive sentences are read in one ``generate`` call up to the
    declared ``segmentation.max_characters`` (one call reads at most ~40 s);
    the parent cuts the quiet edges of each segment (``segment_trim``,
    required: Chatterbox leaves up to 2.5 s of noise there) and joins them
    with the declared pauses. A voice that declares ``seed`` gets the same
    audio for the same text in every run.
    """

    backend_key = _BACKEND_KEY

    def __init__(
        self,
        project_root: Path | str,
        *,
        process: ExternalTtsProcess | None = None,
        worker_path: Path | None = None,
    ):
        if not isinstance(project_root, (str, Path)) or not str(project_root).strip():
            raise TypeError("project_root must be a non-empty path.")
        self._project_root = Path(project_root).resolve(strict=False)
        self._process = process or ExternalTtsProcess()
        self._worker_path = Path(worker_path) if worker_path else _WORKER_PATH

    def synthesize(self, request: TtsSynthesisRequest) -> TtsSynthesisResult:
        """Create a validated 16-bit mono WAV only inside request.workspace."""
        if not isinstance(request, TtsSynthesisRequest):
            raise _backend_error(
                TtsBackendErrorKind.CONFIGURATION,
                "La solicitud técnica de Chatterbox no es válida.",
            )
        self._check_backend(request.voice)

        voice = request.voice
        engine_request = self._engine_request(voice)
        runtime = parse_external_tts_runtime(voice.backend_options, self._project_root)
        segments = _text_segments(request.text, voice)
        if not segments:
            raise TtsVoiceConfigurationError(
                "el texto no tiene ninguna frase que leer."
            )
        segment_trim = parse_segment_trim(voice.backend_options, required=True)

        workspace = request.workspace.path
        segment_paths, sample_rate_hz = self._process.run(
            engine_label=_ENGINE_LABEL,
            runtime=runtime,
            worker_path=self._worker_path,
            workspace=workspace,
            segments=segments,
            seed=voice.seed,
            engine_request=engine_request,
        )
        audio_path = workspace / _STAGED_AUDIO_NAME
        pauses = join_segment_wavs(
            segment_paths=segment_paths,
            segments=segments,
            output_path=audio_path,
            workspace=workspace,
            sample_rate_hz=sample_rate_hz,
            segment_trim=segment_trim,
        )
        return _staged_result(audio_path, sample_rate_hz, pauses)

    def synthesize_many(
        self,
        request: TtsBatchSynthesisRequest,
        on_text_read: Callable[[int], None] | None = None,
    ) -> tuple[TtsSynthesisResult, ...]:
        """Read every text of ``request`` with one load of the model.

        Each text is split, read, trimmed and joined with its pauses exactly
        as ``synthesize`` does it; only the process and the model load are
        shared (the TRADUCTOR used to load the model once per phrase, 30-40 s
        each). Returns one result per text, in order. ``on_text_read(number)``
        (from 1) is called as soon as a text is read. If the process stops,
        the error says in which phrase; the voice is never changed.
        """
        if not isinstance(request, TtsBatchSynthesisRequest):
            raise _backend_error(
                TtsBackendErrorKind.CONFIGURATION,
                "La solicitud técnica de Chatterbox no es válida.",
            )
        self._check_backend(request.voice)

        voice = request.voice
        engine_request = self._engine_request(voice)
        runtime = parse_external_tts_runtime(voice.backend_options, self._project_root)
        total = len(request.texts)
        groups = []
        for number, text in enumerate(request.texts, start=1):
            segments = _text_segments(text, voice)
            if not segments:
                raise TtsVoiceConfigurationError(
                    f"la frase {number} de {total} no tiene nada que leer."
                )
            groups.append(segments)
        segment_trim = parse_segment_trim(voice.backend_options, required=True)

        workspace = request.workspace.path
        grouped_paths, sample_rate_hz = self._process.run_groups(
            engine_label=_ENGINE_LABEL,
            runtime=runtime,
            worker_path=self._worker_path,
            workspace=workspace,
            groups=groups,
            seed=voice.seed,
            engine_request=engine_request,
            on_group_done=on_text_read,
        )
        results = []
        for number, (segments, segment_paths) in enumerate(
            zip(groups, grouped_paths),
            start=1,
        ):
            audio_path = workspace / _STAGED_BATCH_AUDIO_NAME.format(number=number)
            try:
                pauses = join_segment_wavs(
                    segment_paths=segment_paths,
                    segments=segments,
                    output_path=audio_path,
                    workspace=workspace,
                    sample_rate_hz=sample_rate_hz,
                    segment_trim=segment_trim,
                )
            except TtsBackendError as error:
                raise _backend_error(
                    error.diagnostic.kind,
                    f"frase {number} de {total}: {error.diagnostic.detail}",
                ) from error
            results.append(_staged_result(audio_path, sample_rate_hz, pauses))
        return tuple(results)

    def _check_backend(self, voice: ResolvedTtsVoice) -> None:
        if voice.backend_key != self.backend_key:
            raise _backend_error(
                TtsBackendErrorKind.CONFIGURATION,
                "La solicitud pertenece a otro backend TTS.",
            )

    def _engine_request(self, voice: ResolvedTtsVoice) -> dict[str, object]:
        """Validate Chatterbox's own options and build its part of the request."""
        if voice.backend_voice_id is not None:
            raise TtsVoiceConfigurationError(
                "Chatterbox usa su voz de serie: quita backend_voice_id."
            )
        if voice.prosody.speaking_rate != 1.0 or voice.prosody.volume_gain_db != 0.0:
            raise TtsVoiceConfigurationError(
                "Chatterbox no admite cambiar prosody.speaking_rate ni "
                "prosody.volume_gain_db: deja 1.0 y 0.0."
            )
        options = voice.backend_options
        reject_unknown_options(options, _OPTION_FIELDS, "backend_options")
        model = require_options_mapping(options, "model", "backend_options")
        reject_unknown_options(model, _MODEL_FIELDS, "backend_options.model")
        checkpoint_dir = resolve_project_path(
            model.get("checkpoint_dir"),
            self._project_root,
            "backend_options.model.checkpoint_dir",
            must_be="dir",
        )
        for file_name in _CHECKPOINT_FILES:
            resolve_project_path(
                (Path(str(model["checkpoint_dir"]).strip()) / file_name).as_posix(),
                self._project_root,
                "backend_options.model.checkpoint_dir",
                must_be="file",
            )

        synthesis = options.get("synthesis", {})
        if not isinstance(synthesis, Mapping):
            raise TtsVoiceConfigurationError(
                "backend_options.synthesis debe ser un objeto; se recibió "
                f"{synthesis!r}."
            )
        reject_unknown_options(synthesis, _SYNTHESIS_FIELDS, "backend_options.synthesis")
        engine_request = {
            "checkpoint_dir": str(checkpoint_dir),
            "language_id": _language_id(voice.language),
            "synthesis": {
                name: require_non_negative_number(
                    value,
                    f"backend_options.synthesis.{name}",
                )
                for name, value in synthesis.items()
            },
        }
        if "reference" in options:
            reference = require_options_mapping(options, "reference", "backend_options")
            reject_unknown_options(
                reference, _REFERENCE_FIELDS, "backend_options.reference"
            )
            engine_request["reference_audio"] = str(
                resolve_project_path(
                    reference.get("audio_path"),
                    self._project_root,
                    "backend_options.reference.audio_path",
                    must_be="file",
                )
            )
        return engine_request


def _text_segments(text: str, voice: ResolvedTtsVoice) -> tuple[SpeechSegment, ...]:
    """The segments one text is read in, with the voice's declared pauses."""
    return split_speech_segments(
        text,
        sentence_pause_seconds=voice.prosody.sentence_pause_seconds,
        paragraph_pause_seconds=voice.prosody.paragraph_pause_seconds,
        max_characters=parse_segmentation(voice.backend_options),
    )


def _staged_result(
    audio_path: Path,
    sample_rate_hz: int,
    pauses: tuple[TtsPause, ...],
) -> TtsSynthesisResult:
    return TtsSynthesisResult(
        staged_audio=TtsAudioArtifact(
            path=audio_path,
            container="wav",
            codec="pcm_s16le",
            sample_rate_hz=sample_rate_hz,
            channels=1,
        ),
        word_timings=None,
        pauses=pauses,
    )


def _language_id(language: str) -> str:
    """Primary subtag of the voice's BCP 47 language (``es-ES`` → ``es``)."""
    primary = language.replace("_", "-").split("-", 1)[0].casefold()
    if not primary.isalpha():
        raise TtsVoiceConfigurationError(
            f"language debe ser una etiqueta de idioma como «es-ES»; se recibió "
            f"{language!r}."
        )
    return primary


def _backend_error(kind: TtsBackendErrorKind, detail: str) -> TtsBackendError:
    return TtsBackendError(TtsBackendDiagnostic(kind=kind, detail=detail))
