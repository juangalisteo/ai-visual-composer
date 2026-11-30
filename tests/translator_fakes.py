"""Fakes shared by the TRADUCTOR coordinator tests (no voice, no FFmpeg)."""

from pathlib import Path
from types import SimpleNamespace

from app.shared.media_probe import MediaInfo
from app.modules.translator.dubbing import (
    DubbedPhrase,
    DubbingResult,
    DubbingRules,
    DubTimeline,
)


DUBBING_RULES = DubbingRules(max_speed=1.25, background_volume=0.08, sample_rate_hz=16000)
VOICE_CONFIG = SimpleNamespace(
    get_tts_voice_configuration=lambda: SimpleNamespace(display_name="Test voice")
)


def timeline_of(translated, video_duration=10.0):
    return DubTimeline(
        tuple(
            DubbedPhrase(item.index, item.start, item.start, item.end, 1.0, item.spanish)
            for item in translated
        ),
        video_duration,
    )


class FakeDubber:
    """Returns each phrase in its English place, as read, and writes nothing."""

    def __init__(self):
        self.calls = []

    def dub(self, translated, video_path, video_duration, work_dir, voice_path):
        self.calls.append((tuple(translated), Path(video_path), video_duration, Path(work_dir), Path(voice_path)))
        mix = Path(work_dir) / "audio_doblado.wav"
        return DubbingResult(
            timeline=timeline_of(translated, video_duration),
            voice_path=Path(voice_path),
            mix_path=mix,
            voice_seconds=3.0,
            audio_seconds=1.5,
        )


PROFILES = SimpleNamespace(
    profile=SimpleNamespace(fps=30, max_stream_duration_difference=0.25),
    subtitle_profile=None,
)


class FakeProbe:
    """FFprobe of a video of ``duration`` (picture and sound alike unless given)."""

    def __init__(self, duration=1.0, video_duration=None, audio_duration=None):
        self.duration = duration
        self.video_duration = video_duration
        self.audio_duration = audio_duration
        self.paths = []

    def inspect(self, path):
        self.paths.append(Path(path))
        return MediaInfo(
            duration=self.duration,
            width=720,
            height=1280,
            fps=30.0,
            pixel_format="yuv420p",
            video_codec="h264",
            audio_codec="aac",
            audio_sample_rate=48000,
            audio_channels=2,
            video_duration=self.video_duration,
            audio_duration=self.audio_duration,
        )


class FakeVideoMaker:
    """Says where the final video would go, without FFmpeg."""

    def __init__(self):
        self.calls = []

    def make(self, profiles, timeline, video_path, mix_path, output_path, work_dir):
        from app.modules.translator.final_video import FinalVideoResult

        self.calls.append((profiles, timeline, Path(video_path), Path(mix_path), Path(output_path)))
        return FinalVideoResult(
            video_path=Path(output_path),
            duration=timeline.duration,
            render_seconds=2.0,
            subtitle_path=None,
            painted_subtitle_path=None,
            subtitle_profile_name=None,
        )
