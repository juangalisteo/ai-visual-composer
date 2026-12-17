"""Stable VoiceBuilder facade over the neutral TTS backend boundary."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave

from app.managers.project_manager import ProjectManager
from app.modules.audio import PUBLISHED_MP3_SAMPLE_RATE_HZ
from app.modules.audio.loudness import LoudnessError, normalize_loudness
from app.modules.audio.tts_contracts import (
    TtsAudioArtifact,
    TtsBackendError,
    TtsBatchSynthesisRequest,
    TtsSynthesisRequest,
    TtsSynthesisResult,
    TtsSynthesisWorkspace,
    TtsVoiceConfigurationError,
)
from app.modules.audio.tts_backend_runtime import build_default_tts_backend_registry
from app.modules.audio.voice_settings import voice_workspace_dir
from app.modules.audio.voice_timing_adapter import VoiceTimingAdapter
from app.shared.config_manager import ConfigManager
from app.shared.number_words import number_words
from app.shared.operational_error import OperationalError, create_operational_error
from app.shared.progress_logger import ProgressLogger


class VoiceBuilder:
    """Publish project voice audio without exposing a concrete TTS backend."""

    def __init__(
        self,
        config_manager=None,
        backend_registry=None,
        timing_adapter=None,
        workspace_parent=None,
    ):
        self._config_manager = (
            config_manager if config_manager is not None else ConfigManager()
        )
        self._backend_registry = (
            backend_registry
            if backend_registry is not None
            else build_default_tts_backend_registry()
        )
        self._timing_adapter = (
            timing_adapter if timing_adapter is not None else VoiceTimingAdapter()
        )
        self._workspace_parent = (
            Path(workspace_parent) if workspace_parent is not None else None
        )
        # Silences the backend wrote into the last published voice
        # (``TtsPause``, seconds of the published audio); empty otherwise.
        self.last_pauses = ()
        # Name of the voice of the last ``build`` (its display_name, for the
        # record and the summary); None before the first one.
        self.last_voice_name = None

    def build(
        self,
        text,
        output_path=None,
        announce=True,
    ):
        """Generate and publish one voice artifact at the established path.

        ``announce`` false leaves the start and end lines to the caller (the
        TRADUCTOR reads one phrase at a time and says it once for all).

        Every voice reads the numbers in words (NUM1), and the check of a
        cloned voice compares with that text.
        """
        if announce:
            ProgressLogger.start("GENERANDO VOCES")
        start = time.perf_counter()
        self.last_pauses = ()

        if not str(text).strip():
            raise ValueError("No se puede generar voz a partir de un texto vacío.")
        text = number_words(text)

        if output_path is None:
            output_path = ProjectManager().audio_path()
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        workspace_path = None
        voice = None
        display_name = None
        try:
            configuration = self._config_manager.get_tts_voice_configuration()
            voice = configuration.voice
            display_name = configuration.display_name
            self.last_voice_name = display_name
            if announce:
                ProgressLogger.info(f"Voz: {display_name}")
            backend = self._backend_registry.resolve(voice.backend_key)
            workspace_path = self._create_workspace()
            request = TtsSynthesisRequest(
                text=text,
                voice=voice,
                workspace=TtsSynthesisWorkspace(
                    workspace_id=workspace_path.name,
                    path=workspace_path,
                ),
            )
            result = backend.synthesize(request)
            self._validate_result(result, request.workspace)
            # A cloned voice (CV1c) checks every segment with Whisper; the
            # voices of config/voice_configs have no such check.
            segment_check = getattr(configuration, "segment_check", None)
            if segment_check is not None:
                result = segment_check.apply(
                    result, request, backend, f"la voz «{display_name}»"
                )
                self._validate_result(result, request.workspace)

            # Validate neutral timing without persisting provider-specific
            # metadata. Subtitle timing now resolves from Whisper or None.
            self._timing_adapter.adapt(result.word_timings)
            staged_audio = self._level(
                result.staged_audio,
                getattr(configuration, "loudness", None),
                workspace_path,
            )
            self._publish_audio(staged_audio, output_path)
            self.last_pauses = result.pauses
        except OperationalError:
            raise
        except Exception as error:
            raise self._operational_error(
                error=error,
                output_path=output_path,
                voice=voice,
                display_name=display_name,
            ) from error
        finally:
            if workspace_path is not None:
                self._cleanup_workspace(workspace_path)

        elapsed = time.perf_counter() - start
        if announce:
            ProgressLogger.finish("Finalizado", elapsed)
        return output_path

    def build_many(self, texts, output_paths, on_text_read=None):
        """Read several texts with the chosen voice and publish one file each.

        A backend that offers ``synthesize_many`` (one process, one load of
        the model for every text) reads them all at once; any other backend
        reads them one by one with ``build``, as before. ``on_text_read``
        is called with the number of each text (from 1) as soon as it is
        read. The start and end lines are the caller's. A cloned voice
        (CV1d) is checked with Whisper and every text gets the same gain
        (``_level_together``). If the voice fails, the error says why and
        the voice is never changed.
        """
        texts = tuple(texts)
        output_paths = tuple(Path(path) for path in output_paths)
        if len(texts) != len(output_paths):
            raise ValueError("Cada texto necesita su archivo de voz.")
        if not texts or any(not str(text).strip() for text in texts):
            raise ValueError("No se puede generar voz a partir de un texto vacío.")
        texts = tuple(map(number_words, texts))
        self.last_pauses = ()

        workspace_path = None
        voice = None
        display_name = None
        output_path = output_paths[0]
        try:
            configuration = self._config_manager.get_tts_voice_configuration()
            voice = configuration.voice
            display_name = configuration.display_name
            backend = self._backend_registry.resolve(voice.backend_key)
            if not callable(getattr(backend, "synthesize_many", None)):
                return self._build_one_by_one(texts, output_paths, on_text_read)
            workspace_path = self._create_workspace()
            request = TtsBatchSynthesisRequest(
                texts=texts,
                voice=voice,
                workspace=TtsSynthesisWorkspace(
                    workspace_id=workspace_path.name,
                    path=workspace_path,
                ),
            )
            results = tuple(backend.synthesize_many(request, on_text_read=on_text_read))
            if len(results) != len(texts):
                raise ValueError(
                    "La voz devolvió un número de audios distinto del de textos."
                )
            # The error names the audio that fails, not the last one set.
            for result, path in zip(results, output_paths):
                output_path = path
                self._validate_result(result, request.workspace)
                self._timing_adapter.adapt(result.word_timings)
            output_path = output_paths[0]
            # A cloned voice (CV1d) checks the segments of every text with
            # Whisper, all at once, after the voice process has ended.
            segment_check = getattr(configuration, "segment_check", None)
            if segment_check is not None:
                results = tuple(
                    segment_check.apply_many(
                        results, request, backend, f"la voz «{display_name}»"
                    )
                )
                for result, path in zip(results, output_paths):
                    output_path = path
                    self._validate_result(result, request.workspace)
                output_path = output_paths[0]
            staged = self._level_together(
                tuple(result.staged_audio for result in results),
                getattr(configuration, "loudness", None),
                workspace_path,
            )
            for staged_audio, path in zip(staged, output_paths):
                output_path = path
                path.parent.mkdir(parents=True, exist_ok=True)
                self._publish_audio(staged_audio, path)
        except OperationalError:
            raise
        except Exception as error:
            raise self._operational_error(
                error=error,
                output_path=output_path,
                voice=voice,
                display_name=display_name,
            ) from error
        finally:
            if workspace_path is not None:
                self._cleanup_workspace(workspace_path)
        return output_paths

    @classmethod
    def _level_together(cls, staged, loudness, workspace_path):
        """Every text at the declared ``loudness`` with one leveling (CV1d).

        Leveled one by one, each phrase of the TRADUCTOR got its own gain
        (its peaks limit it): some ended 5 dB under others. Like the whole
        voice of GUION, the texts are joined, leveled once and split again at
        the same samples (FFmpeg's loudnorm keeps the length and the place of
        every sample). Without ``loudness``, the staged voices as they are.
        """
        if loudness is None:
            return staged
        workspace_path = Path(workspace_path)
        joined = workspace_path / "voz_junta.wav"
        counts = []
        rate = None
        with wave.open(str(joined), "wb") as output:
            for artifact in staged:
                with wave.open(str(artifact.path), "rb") as source:
                    if source.getsampwidth() != 2 or source.getnchannels() != 1:
                        raise ValueError("La voz no es un WAV mono de 16 bits.")
                    if rate is None:
                        rate = source.getframerate()
                        output.setnchannels(1)
                        output.setsampwidth(2)
                        output.setframerate(rate)
                    elif source.getframerate() != rate:
                        raise ValueError(
                            "Los audios de la voz tienen frecuencias de muestreo "
                            "distintas."
                        )
                    frames = source.readframes(source.getnframes())
                output.writeframes(frames)
                counts.append(len(frames) // 2)
        leveled = cls._level(
            TtsAudioArtifact(
                path=joined,
                container="wav",
                codec="pcm_s16le",
                sample_rate_hz=rate,
                channels=1,
            ),
            loudness,
            workspace_path,
        )
        with wave.open(str(leveled.path), "rb") as source:
            if source.getnframes() != sum(counts) or source.getframerate() != rate:
                raise LoudnessError(
                    "FFmpeg cambió la duración de la voz al igualar el volumen."
                )
            pieces = [source.readframes(count) for count in counts]
        artifacts = []
        for number, frames in enumerate(pieces, start=1):
            path = workspace_path / f"voz_volumen_{number:03d}.wav"
            with wave.open(str(path), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(rate)
                output.writeframes(frames)
            artifacts.append(
                TtsAudioArtifact(
                    path=path,
                    container="wav",
                    codec="pcm_s16le",
                    sample_rate_hz=rate,
                    channels=1,
                )
            )
        return tuple(artifacts)

    @staticmethod
    def _level(staged_audio, loudness, workspace_path):
        """The staged voice at the declared ``loudness`` (CV1a).

        Without ``loudness`` the voice is returned untouched (every voice of
        config/voice_configs). With it, FFmpeg brings it to that level
        without letting the true peak go over the declared limit, inside the
        private workspace, and the record says how much it changed.
        """
        if loudness is None:
            return staged_audio
        leveled_path = Path(workspace_path) / "voz_volumen.wav"
        result = normalize_loudness(
            staged_audio.path,
            leveled_path,
            loudness,
            staged_audio.sample_rate_hz,
        )
        ProgressLogger.detail(
            "Volumen de la voz igualado: "
            f"{_decibels(result.input_lufs)} -> {_decibels(result.output_lufs)} LUFS"
            f" (pico real {_decibels(result.output_true_peak_dbtp)} dBTP; "
            f"objetivo {_decibels(loudness.integrated_lufs)} LUFS, pico máximo "
            f"{_decibels(loudness.true_peak_dbtp)} dBTP)"
        )
        return TtsAudioArtifact(
            path=leveled_path,
            container="wav",
            codec="pcm_s16le",
            sample_rate_hz=staged_audio.sample_rate_hz,
            channels=1,
        )

    def _build_one_by_one(self, texts, output_paths, on_text_read):
        paths = []
        for number, (text, path) in enumerate(zip(texts, output_paths), start=1):
            paths.append(Path(self.build(text, output_path=path, announce=False)))
            if on_text_read is not None:
                on_text_read(number)
        return tuple(paths)

    def _create_workspace(self) -> Path:
        """New private folder for one synthesis, never in the system TEMP.

        Its parent is ``workspace_parent`` when given and, otherwise, the
        ``workspace_dir`` declared in ``config/voice.json`` (inside the
        project; a missing or invalid key is a CONFIG error).
        """
        parent = (
            self._workspace_parent
            if self._workspace_parent is not None
            else voice_workspace_dir()
        )
        parent.mkdir(parents=True, exist_ok=True)
        return Path(
            tempfile.mkdtemp(
                prefix="ai_visual_composer_tts_",
                dir=parent,
            )
        )

    @staticmethod
    def _validate_result(
        result: object,
        workspace: TtsSynthesisWorkspace,
    ) -> None:
        if not isinstance(result, TtsSynthesisResult):
            raise TypeError("TTS backend must return a TtsSynthesisResult.")

        workspace_path = workspace.path.resolve()
        staged_audio_path = result.staged_audio.path.resolve()
        try:
            staged_audio_path.relative_to(workspace_path)
        except ValueError as error:
            raise ValueError(
                "TTS backend audio must remain inside the private workspace."
            ) from error

        if not staged_audio_path.is_file():
            raise FileNotFoundError(
                "La generación de voz terminó, pero no se encontró el "
                f"archivo de staging: {staged_audio_path}"
            )
        if staged_audio_path.stat().st_size <= 0:
            raise ValueError("El archivo de voz de staging está vacío.")

    @classmethod
    def _publish_audio(
        cls,
        staged_audio: TtsAudioArtifact,
        output_path: Path,
    ) -> None:
        """Publish a neutral staging artifact at the current public path.

        The established public contract is ``voz.mp3`` at
        ``PUBLISHED_MP3_SAMPLE_RATE_HZ``. Native MP3 artifacts at that rate
        retain the historical byte-for-byte publication. Any other staging
        (lossless WAV or MP3 at another rate) is encoded only at this public
        boundary, where current consumers need an MP3 artifact; it is never
        down-converted inside a backend workspace.
        """
        staged_audio_path = staged_audio.path
        if cls._can_copy_to_public_path(staged_audio, output_path):
            shutil.copyfile(staged_audio_path, output_path)
        elif output_path.suffix.casefold() == ".mp3":
            cls._transcode_to_mp3(staged_audio_path, output_path)
        else:
            # Preserve the historic generic behavior for an explicitly chosen
            # non-MP3 public path.
            shutil.copyfile(staged_audio_path, output_path)
        if not output_path.is_file():
            raise FileNotFoundError(
                "La generación de voz terminó sin crear el archivo esperado: "
                f"{output_path}"
            )
        if output_path.stat().st_size <= 0:
            raise ValueError("La generación de voz creó un archivo vacío.")

    @staticmethod
    def _can_copy_to_public_path(
        staged_audio: TtsAudioArtifact,
        output_path: Path,
    ) -> bool:
        return (
            output_path.suffix.casefold() == ".mp3"
            and staged_audio.container.casefold() == "mp3"
            and staged_audio.codec.casefold() == "mp3"
            and staged_audio.sample_rate_hz == PUBLISHED_MP3_SAMPLE_RATE_HZ
        )

    @staticmethod
    def _transcode_to_mp3(staged_audio_path: Path, output_path: Path) -> None:
        command = [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-i",
            str(staged_audio_path),
            "-map",
            "0:a:0",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "0",
            "-ar",
            str(PUBLISHED_MP3_SAMPLE_RATE_HZ),
            str(output_path),
        ]
        subprocess.run(command, capture_output=True, text=True, check=True)

    @staticmethod
    def _cleanup_workspace(workspace_path: Path) -> None:
        try:
            shutil.rmtree(workspace_path)
        except OSError:
            # Staging cleanup must never hide the backend or publication result.
            pass

    @staticmethod
    def _operational_error(*, error, output_path: Path, voice, display_name=None):
        """Stop with a Spanish error that says which voice failed and why.

        The selected voice is never replaced by another one: the user chooses
        another voice in the VOZ menu.
        """
        technical_metadata = {"phase": "voice_generation"}
        if voice is not None:
            technical_metadata["voice_id"] = voice.voice_id
            technical_metadata["backend_key"] = voice.backend_key
        if isinstance(error, TtsBackendError):
            technical_metadata["backend_error_kind"] = error.diagnostic.kind.value
        voice_label = "la voz" if display_name is None else f"la voz «{display_name}»"
        if isinstance(error, TtsVoiceConfigurationError):
            return create_operational_error(
                family="CONFIG",
                user_message=(
                    f"La configuración de {voice_label} no es válida: {error}"
                ),
                recommended_action=(
                    "Corrige el documento de la voz en config/voice_configs/ "
                    "o elige otra voz en el menú VOZ."
                ),
                operation="Generar voz",
                resource=str(output_path),
                technical_metadata=technical_metadata,
            )

        user_message = f"No se pudo generar {voice_label}."
        if isinstance(error, LoudnessError):
            user_message = f"No se pudo igualar el volumen de {voice_label}: {error}"
        if isinstance(error, TtsBackendError):
            detail = error.diagnostic.detail.rstrip(".")
            user_message = f"No se pudo generar {voice_label}: {detail}."
        return create_operational_error(
            family="AUDIO",
            user_message=user_message,
            recommended_action=(
                "Elige otra voz en el menú VOZ y vuelve a lanzar la operación, "
                "o revisa la instalación de esta voz (docs/INSTALL.md, "
                "apartado 10). El programa no cambia de voz por su cuenta."
            ),
            operation="Generar voz",
            resource=str(output_path),
            technical_metadata=technical_metadata,
        )


def _decibels(value):
    """«-16,8»: one decimal, with a comma."""
    return f"{value:.1f}".replace(".", ",")
