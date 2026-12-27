from dataclasses import dataclass
from pathlib import Path
import subprocess
import time


from app.modules.video.config.loaders.subtitle_loader import (
    SubtitleConfigLoader,
)
from app.modules.video.ffmpeg.runner import Runner
from app.modules.video.subtitles.subtitle_style_builder import (
    SubtitleStyleBuilder,
)
from app.modules.video.subtitles.subtitle_render_preparation import (
    SubtitleRenderPreparation,
)
from app.modules.video.subtitles.ass_subtitle_builder import (
    SubtitleRenderBackend,
)
from app.modules.video.video_validator import VideoValidator
from app.modules.video.intro_outro import (
    IntroOutroComposer,
    IntroOutroPlan,
    IntroOutroSelection,
)
from app.shared.media_probe import MediaProbe
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.subtitle_profile_identity import ResolvedSubtitleProfile
from app.managers.project_manager import ProjectManager
from app.shared.operational_error import (
    create_operational_error,
    summarize_technical_text,
)
from app.shared.progress_logger import ProgressLogger


@dataclass(frozen=True)
class StudioRenderResult:
    source_video_path: Path
    source_subtitle_path: Path | None
    output_path: Path
    command: tuple[str, ...]
    expected_duration: float
    generated_duration: float
    source_had_audio: bool
    silence_added: bool
    music_path: Path | None
    intro_outro_selection: IntroOutroPlan | None = None
    intro_outro_command: tuple[str, ...] = ()
    normalized_intro_outro_positions: tuple[str, ...] = ()
    generated_subtitle_path: Path | None = None
    base_subtitle_path: Path | None = None
    subtitle_preparation_duration: float | None = None
    render_duration: float | None = None
    intro_outro_duration: float | None = None
    # The time of each word, beside base_subtitle_path and
    # generated_subtitle_path, when Whisper made them (J3b).
    word_times_paths: tuple[Path, ...] = ()


@dataclass(frozen=True)
class StudioInputLayout:
    source_video: int
    source_audio: int
    music: int | None


class StudioOutputPathResolver:

    def __init__(self, project=None):
        self.project = project

    def resolve(
        self,
        profile_key,
        project=None,
    ):
        if not isinstance(profile_key, OperationalProfileKey):
            raise TypeError("STUDIO requiere identidad operacional explícita.")
        if profile_key.component is not ProfileComponent.STUDIO:
            raise ValueError("El output STUDIO requiere component=studio.")

        project = project or self.project or ProjectManager()
        return project.video_path()

    @staticmethod
    def _intro_outro_plan(selection):
        if isinstance(selection, IntroOutroPlan):
            return selection
        if isinstance(selection, IntroOutroSelection):
            if selection.position == "intro":
                return IntroOutroPlan(intro=selection)
            return IntroOutroPlan(outro=selection)
        raise TypeError("La selección INTRO / OUTRO de STUDIO no es válida.")


class StudioOutputValidator:

    def __init__(self, probe=None, validator=None, runner=None):
        self.probe = probe or MediaProbe()
        self.validator = validator or VideoValidator()
        self.runner = runner or Runner()

    def validate(self, output_path, expected_duration, profile):
        generated_duration = self.validator.validate(
            output_path=output_path,
            expected_duration=expected_duration,
            max_duration_difference=profile.max_duration_difference,
            max_stream_duration_difference=(
                profile.max_stream_duration_difference
            ),
        )
        info = self.probe.inspect(output_path)
        mismatches = self.contract_mismatches(info, profile)
        if mismatches:
            raise RuntimeError(
                "El output STUDIO incumple el contrato: "
                + ", ".join(mismatches)
                + "."
            )

        self.runner.run([
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(Path(output_path)),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ])
        return generated_duration

    @staticmethod
    def contract_mismatches(info, profile):
        """What of the profile's output contract ``info`` does not meet."""
        expected_codec = {
            "libx264": "h264",
            "libx265": "hevc",
        }.get(profile.codec, profile.codec)
        mismatches = []
        if (info.width, info.height) != (profile.width, profile.height):
            mismatches.append("resolución")
        effective_fps = (
            info.nominal_fps
            if info.nominal_fps is not None
            else info.fps
        )
        if abs(effective_fps - profile.fps) > 0.01:
            mismatches.append("fps")
        if info.video_codec != expected_codec:
            mismatches.append("codec de video")
        if info.pixel_format != profile.pixel_format:
            mismatches.append("pixel format")
        if not info.has_audio:
            mismatches.append("stream de audio")
        if info.audio_codec != profile.audio_codec:
            mismatches.append("codec de audio")
        if info.audio_sample_rate != profile.audio_sample_rate:
            mismatches.append("sample rate de audio")
        if info.audio_channels != profile.audio_channels:
            mismatches.append("canales de audio")
        return mismatches


class StudioRenderService:

    FONTS_DIRECTORY = Path("assets/fonts")

    def __init__(
        self,
        runner=None,
        probe=None,
        output_validator=None,
        style_builder=None,
        intro_outro_composer=None,
    ):
        self.runner = runner or Runner()
        self.probe = probe or MediaProbe()
        self.output_validator = output_validator or StudioOutputValidator()
        self.style_builder = style_builder or SubtitleStyleBuilder()
        self.intro_outro_composer = (
            intro_outro_composer or IntroOutroComposer()
        )

    def render(
        self,
        video_path,
        subtitle_path=None,
        profile_key=None,
        profile=None,
        subtitle_profile=None,
        output_path=None,
        music_path=None,
        intro_outro_selection=None,
        subtitle_timing=None,
        original_subtitles=False,
    ):
        self._require_contract(
            video_path,
            subtitle_path,
            profile_key,
            subtitle_profile,
        )
        video_path = Path(video_path)
        subtitle_path = (
            Path(subtitle_path)
            if subtitle_path is not None
            else None
        )
        output_path = Path(output_path)
        music_path = Path(music_path) if music_path is not None else None
        if music_path is not None and not music_path.is_file():
            raise FileNotFoundError(
                f"No existe la pista musical STUDIO: {music_path}"
            )
        if output_path.exists():
            raise FileExistsError(
                f"Ya existe el output STUDIO determinista: {output_path}"
            )
        principal_path = (
            self._principal_path(output_path)
            if intro_outro_selection is not None
            else output_path
        )
        if principal_path != output_path and principal_path.exists():
            raise FileExistsError(
                f"Ya existe el principal STUDIO temporal: {principal_path}"
            )

        source_info = self.probe.inspect(video_path)
        # The picture rules: an original sound longer or shorter than the
        # picture is cut or filled with silence (S1).
        expected_duration = source_info.output_duration(
            profile.max_stream_duration_difference
        )
        subtitles_enabled = subtitle_path is not None
        subtitle_style = None
        subtitle_backend = None
        temporary_subtitle_path = None
        if subtitles_enabled:
            render_style = SubtitleConfigLoader().load_render_style(
                subtitle_profile.render_style
            )
            if abs(render_style.offset) > 0.000001:
                raise ValueError(
                    "STUDIO requiere offset=0 para preservar los tiempos del SRT."
                )
            prepared_subtitle = SubtitleRenderPreparation(
                style_builder=self.style_builder
            ).prepare(
                subtitle_path=subtitle_path,
                render_style=render_style,
                width=profile.width,
                height=profile.height,
                style_source=subtitle_profile.render_style,
                timing=subtitle_timing,
                cue_policy=subtitle_profile.cue_policy,
                preserve_cues=original_subtitles,
            )
            subtitle_path = prepared_subtitle.path
            subtitle_style = prepared_subtitle.force_style
            subtitle_backend = prepared_subtitle.backend
            temporary_subtitle_path = prepared_subtitle.temporary_path
        temporary_path = principal_path.with_name(
            f"{principal_path.stem}.rendering{principal_path.suffix}"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._remove_temporary(temporary_path)
        # Nothing to paint or mix and the video already has the output
        # format (a montage, or a video for INTRO / OUTRO): copy its streams
        # instead of encoding it again (PRUEBA-GS, fallo 8).
        copy_source = (
            not subtitles_enabled
            and music_path is None
            and self.source_meets_output(source_info, profile)
        )
        ProgressLogger.start(
            "COPIANDO EL VÍDEO SIN VOLVER A CODIFICARLO (ya tiene el formato de salida)"
            if copy_source
            else "RENDERIZANDO STUDIO"
        )
        render_start = time.perf_counter()
        try:
            if copy_source:
                command = self.build_copy_command(
                    video_path=video_path,
                    output_path=temporary_path,
                    profile=profile,
                )
            else:
                command = self.build_command(
                    video_path=video_path,
                    subtitle_path=subtitle_path,
                    output_path=temporary_path,
                    source_info=source_info,
                    profile=profile,
                    subtitle_style=subtitle_style,
                    subtitle_backend=subtitle_backend,
                    music_path=music_path,
                )
            try:
                self.runner.run(command)
            except subprocess.CalledProcessError as error:
                metadata = {
                    "command": tuple(map(str, error.cmd or command)),
                    "returncode": error.returncode,
                    "phase": "studio_render",
                }
                stderr = summarize_technical_text(error.stderr)
                if stderr:
                    metadata["stderr_summary"] = stderr
                raise create_operational_error(
                    family="FFMPEG",
                    user_message="FFmpeg no pudo renderizar el vídeo de STUDIO.",
                    recommended_action=(
                        "Revisa los archivos de entrada y el diagnóstico del proceso."
                    ),
                    operation="STUDIO/render",
                    resource=str(output_path),
                    technical_metadata=metadata,
                ) from error
            generated_duration = self.output_validator.validate(
                output_path=temporary_path,
                expected_duration=expected_duration,
                profile=profile,
            )
            self.promote(temporary_path, principal_path)
        except Exception:
            self._remove_temporary(temporary_path)
            raise
        finally:
            if temporary_subtitle_path is not None:
                self._remove_temporary(temporary_subtitle_path)
        render_duration = time.perf_counter() - render_start
        ProgressLogger.finish(
            "COPIA COMPLETADA" if copy_source else "RENDER STUDIO COMPLETADO",
            render_duration,
        )

        final_output_path = principal_path
        final_expected_duration = expected_duration
        final_generated_duration = generated_duration
        intro_outro_command = ()
        normalized_positions = ()
        normalized_selection = None
        intro_outro_duration = None
        if intro_outro_selection is not None:
            normalized_selection = StudioOutputPathResolver._intro_outro_plan(
                intro_outro_selection
            )
            ProgressLogger.start(
                "COMPONIENDO INTRO / OUTRO"
            )
            intro_outro_start = time.perf_counter()
            try:
                composition = self.intro_outro_composer.compose(
                    main_path=principal_path,
                    final_path=output_path,
                    selection=normalized_selection,
                    config=profile,
                    expected_main_duration=generated_duration,
                )
            except subprocess.CalledProcessError as error:
                metadata = {
                    "command": tuple(map(str, error.cmd or ())),
                    "returncode": error.returncode,
                    "phase": "intro_outro",
                }
                stderr = summarize_technical_text(error.stderr)
                if stderr:
                    metadata["stderr_summary"] = stderr
                raise create_operational_error(
                    family="FFMPEG",
                    user_message="FFmpeg no pudo componer INTRO / OUTRO.",
                    recommended_action=(
                        "Revisa los recursos de INTRO / OUTRO y el diagnóstico del proceso."
                    ),
                    operation="STUDIO/intro_outro",
                    resource=str(output_path),
                    technical_metadata=metadata,
                ) from error
            try:
                final_generated_duration = self.output_validator.validate(
                    output_path=composition.output_path,
                    expected_duration=composition.expected_duration,
                    profile=profile,
                )
                self.promote(composition.output_path, output_path)
            except Exception:
                self._remove_temporary(composition.output_path)
                raise
            principal_path.unlink()
            final_output_path = output_path
            final_expected_duration = composition.expected_duration
            intro_outro_command = composition.command
            normalized_positions = composition.normalized_positions
            intro_outro_duration = (
                time.perf_counter()
                - intro_outro_start
            )
            ProgressLogger.finish(
                "INTRO / OUTRO COMPLETADO",
                intro_outro_duration,
            )

        return StudioRenderResult(
            source_video_path=video_path,
            source_subtitle_path=subtitle_path,
            output_path=final_output_path,
            command=tuple(command),
            expected_duration=final_expected_duration,
            generated_duration=final_generated_duration,
            source_had_audio=source_info.has_audio,
            silence_added=not source_info.has_audio,
            music_path=music_path,
            intro_outro_selection=normalized_selection,
            intro_outro_command=intro_outro_command,
            normalized_intro_outro_positions=normalized_positions,
            render_duration=render_duration,
            intro_outro_duration=intro_outro_duration,
        )

    @staticmethod
    def source_meets_output(source_info, profile):
        """True when the source already meets the output contract.

        The same checks as the output validator, plus square pixels (the
        render would add ``setsar=1``) and picture and sound that already
        last the same: a copy cannot fill or cut the sound (S1).
        """
        return (
            not StudioOutputValidator.contract_mismatches(source_info, profile)
            and source_info.sample_aspect_ratio in (None, "1:1")
            and source_info.streams_agree(
                profile.max_stream_duration_difference
            )
        )

    @staticmethod
    def build_copy_command(video_path, output_path, profile):
        """Copy the first video and audio streams without encoding them."""
        return [
            "ffmpeg",
            "-y",
            "-i",
            str(Path(video_path)),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c",
            "copy",
            "-movflags",
            profile.movflags,
            str(Path(output_path)),
        ]

    def build_command(
        self,
        video_path,
        subtitle_path=None,
        output_path=None,
        source_info=None,
        profile=None,
        subtitle_style=None,
        subtitle_backend=None,
        music_path=None,
    ):
        command, inputs = self._build_inputs(
            video_path=video_path,
            source_info=source_info,
            profile=profile,
            music_path=music_path,
        )
        audio_source = f"[{inputs.source_audio}:a:0]"

        video_filters = [
            (
                f"scale={profile.width}:{profile.height}:"
                "force_original_aspect_ratio=decrease"
            ),
            (
                f"pad={profile.width}:{profile.height}:"
                "(ow-iw)/2:(oh-ih)/2"
            ),
            "setsar=1",
            f"fps={profile.fps}",
            f"format={profile.pixel_format}",
            "setpts=PTS-STARTPTS",
        ]
        filter_parts = [
            f"[{inputs.source_video}:v:0]"
            + ",".join(video_filters)
            + "[studio_base]"
        ]
        if subtitle_path is None:
            filter_parts.append("[studio_base]null[vout]")
        elif subtitle_backend is SubtitleRenderBackend.DYNAMIC:
            escaped_subtitle = self._escape_filter_path(subtitle_path)
            escaped_fonts = self._escape_filter_path(self.FONTS_DIRECTORY)
            filter_parts.append(
                f"[studio_base]ass='{escaped_subtitle}':"
                f"fontsdir='{escaped_fonts}'[vout]"
            )
        else:
            escaped_subtitle = self._escape_filter_path(subtitle_path)
            escaped_fonts = self._escape_filter_path(self.FONTS_DIRECTORY)
            filter_parts.append(
                f"[studio_base]subtitles='{escaped_subtitle}':"
                f"fontsdir='{escaped_fonts}':"
                f"force_style='{self._escape_style(subtitle_style)}'[vout]"
            )

        duration = (
            f"{source_info.output_duration(profile.max_stream_duration_difference):.6f}"
        )
        audio_format = (
            f"aresample={profile.audio_sample_rate},"
            "aformat="
            f"sample_rates={profile.audio_sample_rate}:"
            f"channel_layouts={self._channel_layout(profile.audio_channels)},"
            "apad,"
            f"atrim=duration={duration},"
            "asetpts=PTS-STARTPTS"
        )
        if inputs.music is None:
            audio_graph = audio_source + audio_format + "[aout]"
        else:
            audio_graph = (
                audio_source
                + audio_format
                + "[studio_source_audio];"
                + f"[{inputs.music}:a:0]"
                + f"volume={profile.music.volume:.6f},"
                + audio_format
                + "[studio_music];"
                + "[studio_source_audio][studio_music]"
                + "amix=inputs=2:duration=first:"
                + "dropout_transition=0:normalize=0,"
                + f"alimiter=limit={profile.music.limiter_limit:.6f}:"
                + "level=false:latency=true[aout]"
            )
        filter_complex = ";".join(filter_parts) + ";" + audio_graph
        command.extend([
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            duration,
            "-c:v",
            profile.codec,
            "-preset",
            profile.preset,
            "-crf",
            str(profile.crf),
            "-r",
            str(profile.fps),
            "-pix_fmt",
            profile.pixel_format,
            "-c:a",
            profile.audio_codec,
            "-b:a",
            profile.audio_bitrate,
            "-ar",
            str(profile.audio_sample_rate),
            "-ac",
            str(profile.audio_channels),
            "-movflags",
            profile.movflags,
            str(Path(output_path)),
        ])
        return command

    def _build_inputs(
        self,
        video_path,
        source_info,
        profile,
        music_path,
    ):
        command = ["ffmpeg", "-y", "-i", str(Path(video_path))]
        next_index = 1
        if source_info.has_audio:
            source_audio_index = 0
        else:
            command.extend([
                "-f",
                "lavfi",
                "-i",
                (
                    "anullsrc="
                    f"r={profile.audio_sample_rate}:"
                    f"cl={self._channel_layout(profile.audio_channels)}"
                ),
            ])
            source_audio_index = next_index
            next_index += 1

        music_index = None
        if music_path is not None:
            command.extend([
                "-stream_loop",
                "-1",
                "-i",
                str(Path(music_path)),
            ])
            music_index = next_index

        return command, StudioInputLayout(
            source_video=0,
            source_audio=source_audio_index,
            music=music_index,
        )

    def promote(self, temporary_path, output_path):
        Path(temporary_path).replace(output_path)

    def _require_contract(
        self,
        video_path,
        subtitle_path,
        profile_key,
        subtitle_profile,
    ):
        if not isinstance(profile_key, OperationalProfileKey):
            raise TypeError("StudioRenderService requiere identidad operacional.")
        if profile_key.component is not ProfileComponent.STUDIO:
            raise ValueError("StudioRenderService requiere component=studio.")
        if not Path(video_path).is_file():
            raise FileNotFoundError(f"No existe el MP4 STUDIO: {video_path}")
        if subtitle_path is None:
            if subtitle_profile is not None:
                raise ValueError(
                    "STUDIO sin subtítulos no admite un perfil de subtítulos."
                )
            return
        if not isinstance(subtitle_profile, ResolvedSubtitleProfile):
            raise TypeError(
                "StudioRenderService requiere ResolvedSubtitleProfile."
            )
        if subtitle_profile.key.component is not ProfileComponent.STUDIO:
            raise ValueError(
                "El perfil de subtítulos debe pertenecer a STUDIO."
            )
        if (
            subtitle_profile.key.format != profile_key.format
        ):
            raise ValueError(
                "El perfil principal y el de subtítulos deben compartir formato."
            )
        if not Path(subtitle_path).is_file():
            raise FileNotFoundError(f"No existe el SRT STUDIO: {subtitle_path}")
        if not self.FONTS_DIRECTORY.is_dir():
            raise FileNotFoundError(
                f"No existe la carpeta de fuentes: {self.FONTS_DIRECTORY}"
            )

    @staticmethod
    def _escape_filter_path(path):
        return (
            Path(path)
            .resolve()
            .as_posix()
            .replace(":", r"\:")
            .replace("'", r"\'")
        )

    @staticmethod
    def _escape_style(style):
        return str(style).replace("'", r"\'")

    @staticmethod
    def _channel_layout(channels):
        if channels == 1:
            return "mono"
        if channels == 2:
            return "stereo"
        raise ValueError("STUDIO solo admite audio mono o estéreo.")

    @staticmethod
    def _remove_temporary(path):
        path = Path(path)
        if path.exists():
            path.unlink()

    @staticmethod
    def _principal_path(output_path):
        output_path = Path(output_path)
        return output_path.with_name(
            f"{output_path.stem}.studio-principal{output_path.suffix}"
        )
