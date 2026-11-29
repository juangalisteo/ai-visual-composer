"""The final video of TRADUCTOR, made with the render STUDIO already has.

- **Profiles.** Each format of ``config/translator.json`` names its STUDIO
  profile (size, codec and the output contract that is checked) and its fixed
  subtitle profile; they are resolved when the run starts, before Whisper. A
  profile that does not exist is a CONFIG error that names the key.
- **Subtitles** (when asked for). The text is the translation; each phrase
  lasts where its Spanish voice is (``DubTimeline``). That SRT
  (``subtitles/<proyecto>.srt``) is turned into the cues of the profile with
  STUDIO's ``persist_render_subtitle`` and no word times, so each phrase's
  time is shared among its words by their letters (A1, as CONVERTIR):
  ``subtitles/<proyecto>_<modo>.srt`` is what is painted.
- **Render.** STUDIO's VIDEO + AUDIO | SRT render
  (``StudioVideoAudioSrtService``: scale to the profile, subtitles, output
  validation) with the dubbed audio and ``freeze_last_frame``: if the voice
  ends after the video, its last frame is held. What STUDIO paints in its own
  modes does not change.
"""

from dataclasses import dataclass
from pathlib import Path
import time

from app.modules.studio.execution_coordinator import StudioExecutionCoordinator
from app.modules.studio.profile import StudioProfileLoader
from app.modules.studio.video_audio_srt import (
    StudioVideoAudioSrtPlan,
    StudioVideoAudioSrtService,
)
from app.modules.translator.output import srt_text
from app.shared.operational_error import OperationalError, create_operational_error
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent
from app.shared.profile_resolver import ProfileResolver
from app.shared.progress_logger import ProgressLogger
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver


_SETTINGS_FILE = "config/translator.json"


@dataclass(frozen=True)
class FinalVideoProfiles:
    profile: object
    subtitle_profile: object | None


@dataclass(frozen=True)
class FinalVideoResult:
    video_path: Path
    duration: float
    render_seconds: float
    subtitle_path: Path | None
    painted_subtitle_path: Path | None
    subtitle_profile_name: str | None


def resolve_profiles(
    settings,
    profile_format,
    subtitles,
    profile_resolver=None,
    subtitle_resolver=None,
    profile_loader=None,
):
    """The STUDIO profile and, with ``subtitles``, the subtitle profile of the format."""
    ids = settings.output_profiles(profile_format)
    key_name = f"formats.{profile_format}"
    try:
        key = OperationalProfileKey(
            ProfileComponent.STUDIO, profile_format, ids.studio_profile_id
        )
        document = (profile_resolver or ProfileResolver()).load_operational(key)
        profile = (profile_loader or StudioProfileLoader()).load(document, key)
    except (OperationalError, ValueError, TypeError) as error:
        raise _missing(f"{key_name}.studio_profile", ids.studio_profile_id, error) from error
    subtitle_profile = None
    if subtitles:
        try:
            subtitle_profile = (subtitle_resolver or SubtitleProfileResolver()).load(
                SubtitleProfileKey(
                    ProfileComponent.STUDIO,
                    profile_format,
                    ids.subtitle_profile_id,
                    ids.subtitle_family,
                )
            )
        except (OperationalError, ValueError, TypeError) as error:
            raise _missing(
                f"{key_name}.subtitle_profile",
                f"{ids.subtitle_family}/{ids.subtitle_profile_id}",
                error,
            ) from error
    return FinalVideoProfiles(profile=profile, subtitle_profile=subtitle_profile)


def _missing(key, value, error):
    return create_operational_error(
        family="CONFIG",
        user_message=(
            f"En «{_SETTINGS_FILE}», «{key}» nombra un perfil de STUDIO que no "
            f"existe o no vale: «{value}»."
        ),
        recommended_action=(
            "Escribe el identificador de un perfil de STUDIO de ese formato "
            "(config/profiles/studio/)."
        ),
        operation="Cargar los perfiles del TRADUCTOR",
        technical_metadata={"key": key, "cause": str(error)},
    )


class FinalVideoMaker:

    def __init__(self, service=None, studio=None):
        self.service = service or StudioVideoAudioSrtService()
        self.studio = studio or StudioExecutionCoordinator

    def make(self, profiles, timeline, video_path, mix_path, output_path, work_dir):
        output_path = Path(output_path)
        subtitle_path = None
        painted = None
        subtitle_profile = profiles.subtitle_profile
        if subtitle_profile is not None:
            work_srt = Path(work_dir) / "subtitulos_doblados.srt"
            work_srt.write_text(
                srt_text(
                    (phrase.start, phrase.end, phrase.spanish)
                    for phrase in timeline.phrases
                ),
                encoding="utf-8",
                newline="\n",
            )
            subtitle_path = self.studio.persist_subtitle_base(work_srt, output_path)
            painted = self.studio.persist_render_subtitle(
                base_subtitle_path=subtitle_path,
                output_path=output_path,
                subtitle_profile=subtitle_profile,
                render_fps=profiles.profile.fps,
            )
        plan = StudioVideoAudioSrtPlan(
            video_path=Path(video_path),
            audio_path=Path(mix_path),
            subtitle_path=painted,
            audio_tail_mode="silence",
            freeze_last_frame=True,
        )
        ProgressLogger.start("RENDERIZANDO STUDIO")
        start = time.perf_counter()
        rendered_path, duration, _command = self.service.render(
            plan,
            output_path,
            profiles.profile,
            subtitle_profile=subtitle_profile,
        )
        render_seconds = time.perf_counter() - start
        ProgressLogger.finish("RENDER STUDIO COMPLETADO", render_seconds)
        return FinalVideoResult(
            video_path=Path(rendered_path),
            duration=duration,
            render_seconds=render_seconds,
            subtitle_path=subtitle_path,
            painted_subtitle_path=painted,
            subtitle_profile_name=(
                subtitle_profile.display_name if subtitle_profile is not None else None
            ),
        )
