"""The Spanish voice, phrase by phrase, where each English phrase starts.

1. Each Spanish phrase is read with the chosen voice (``VoiceBuilder``, the
   backends of the VOZ menu with their own edge trimming). A voice that runs
   in its own process and can read several texts (Chatterbox) reads every
   phrase with one load of its model; the others read phrase by phrase. If
   the voice fails, the run stops with its clear error (with Chatterbox, it
   says in which phrase): the voice never changes.
2. Each one is turned into the same WAV (mono, 16 bits, ``sample_rate_hz``)
   and measured.
3. Placement (``plan_speeds`` and ``place``): a phrase starts where its
   English phrase starts or, if the one before has not ended, right after it.
   Its gap lasts until the next English phrase starts (or the video ends). A
   phrase longer than its gap is sped up without changing the pitch
   (FFmpeg ``atempo``) up to ``max_speed``; if it still does not fit, it
   pushes the next ones. Two phrases never overlap and no word is cut; if the
   voice ends after the video, the video is longer (its last frame is held
   when the final video is made).
4. The voice track is written sample by sample (exact places, no overlap)
   and saved alone as an MP3 (like GUION's voice).
5. The original audio stays under it at ``background_volume`` (0 removes
   it): the mix is the audio of the final video.

The values are those of ``config/translator.json`` → ``dubbing``.
"""

from dataclasses import dataclass
from pathlib import Path
import subprocess
import time
import wave

from app.modules.audio import PUBLISHED_MP3_SAMPLE_RATE_HZ
from app.modules.video.ffmpeg.runner import Runner
from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger
from app.shared.time_formatter import TimeFormatter


# Below a millisecond, a phrase is neither longer than its gap nor moved.
EPSILON_SECONDS = 0.001


@dataclass(frozen=True)
class DubbingRules:
    max_speed: float
    background_volume: float
    sample_rate_hz: int


@dataclass(frozen=True)
class DubbedPhrase:
    """One Spanish phrase in the dubbed audio (seconds of the final video)."""

    index: int
    source_start: float
    start: float
    end: float
    speed: float
    spanish: str


@dataclass(frozen=True)
class DubTimeline:
    phrases: tuple[DubbedPhrase, ...]
    video_duration: float

    @property
    def duration(self):
        """The video's length, or longer if the voice ends after it."""
        last = max((phrase.end for phrase in self.phrases), default=0.0)
        return max(self.video_duration, last)

    @property
    def accelerated(self):
        return sum(1 for phrase in self.phrases if phrase.speed > 1.0)

    @property
    def displaced(self):
        return sum(
            1
            for phrase in self.phrases
            if phrase.start > phrase.source_start + EPSILON_SECONDS
        )

    @property
    def added_seconds(self):
        return max(0.0, self.duration - self.video_duration)


@dataclass(frozen=True)
class DubbingResult:
    timeline: DubTimeline
    voice_path: Path
    mix_path: Path
    voice_seconds: float
    audio_seconds: float


def plan_speeds(source_starts, durations, video_duration, max_speed):
    """The speed of each phrase (1.0 = as read), placing them as ``place`` does."""
    speeds = []
    previous_end = 0.0
    count = len(source_starts)
    for position, (source_start, duration) in enumerate(zip(source_starts, durations)):
        start = max(source_start, previous_end)
        gap_end = (
            source_starts[position + 1] if position + 1 < count else video_duration
        )
        available = gap_end - start
        speed = 1.0
        if duration > available + EPSILON_SECONDS:
            needed = duration / available if available > 0 else max_speed
            speed = min(max_speed, needed)
        speeds.append(speed)
        previous_end = start + duration / speed
    return tuple(speeds)


def place(translated, durations, speeds, video_duration):
    """The timeline of the phrases with their real (already sped up) durations."""
    phrases = []
    previous_end = 0.0
    for item, duration, speed in zip(translated, durations, speeds):
        start = max(item.start, previous_end)
        end = start + duration
        phrases.append(
            DubbedPhrase(
                index=item.index,
                source_start=item.start,
                start=start,
                end=end,
                speed=speed,
                spanish=item.spanish,
            )
        )
        previous_end = end
    return DubTimeline(phrases=tuple(phrases), video_duration=video_duration)


def wav_seconds(path):
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


class Dubber:

    def __init__(self, rules: DubbingRules, voice_builder, runner=None):
        self.rules = rules
        self.voice_builder = voice_builder
        self.runner = runner or Runner()

    def dub(self, translated, video_path, video_duration, work_dir, voice_path):
        """Read, place and mix the Spanish phrases; the voice alone goes to ``voice_path``."""
        translated = tuple(translated)
        work_dir = Path(work_dir)
        read, voice_seconds = self._read(translated, work_dir)

        ProgressLogger.start("MONTANDO EL AUDIO DOBLADO")
        start = time.perf_counter()
        prepared = [
            self._prepare(path, work_dir / f"frase_{item.index:03}.wav", 1.0)
            for item, path in zip(translated, read)
        ]
        durations = [wav_seconds(path) for path in prepared]
        speeds = plan_speeds(
            [item.start for item in translated],
            durations,
            video_duration,
            self.rules.max_speed,
        )
        for position, speed in enumerate(speeds):
            if speed > 1.0:
                item = translated[position]
                prepared[position] = self._prepare(
                    prepared[position],
                    work_dir / f"frase_{item.index:03}_rapida.wav",
                    speed,
                )
                durations[position] = wav_seconds(prepared[position])
        timeline = place(translated, durations, speeds, video_duration)
        for phrase, duration in zip(timeline.phrases, durations):
            ProgressLogger.detail(
                f"Frase {phrase.index}: el inglés empieza en {phrase.source_start:.3f} s; "
                f"el español dura {duration:.3f} s a velocidad {phrase.speed:.3f} "
                f"y va de {phrase.start:.3f} a {phrase.end:.3f} s"
            )
        track = work_dir / "voz_colocada.wav"
        self._write_track(timeline, prepared, track)
        self._publish_voice(track, Path(voice_path))
        mix = work_dir / "audio_doblado.wav"
        self._mix(Path(video_path), track, timeline.duration, mix)
        audio_seconds = time.perf_counter() - start
        ProgressLogger.finish(
            f"AUDIO DOBLADO: {timeline.accelerated} frases aceleradas, "
            f"{timeline.displaced} desplazadas",
            audio_seconds,
        )
        return DubbingResult(
            timeline=timeline,
            voice_path=Path(voice_path),
            mix_path=mix,
            voice_seconds=voice_seconds,
            audio_seconds=audio_seconds,
        )

    def _read(self, translated, work_dir):
        total = len(translated)
        ProgressLogger.start(f"LEYENDO EL ESPAÑOL ({total} frases)")
        start = time.perf_counter()
        previous = [start]

        def phrase_read(number):
            now = time.perf_counter()
            ProgressLogger.info(
                f"Frase {translated[number - 1].index} de {total} leída "
                f"({TimeFormatter.format(now - previous[0])})"
            )
            previous[0] = now

        paths = self.voice_builder.build_many(
            [item.spanish for item in translated],
            [work_dir / f"voz_{item.index:03}.wav" for item in translated],
            on_text_read=phrase_read,
        )
        elapsed = time.perf_counter() - start
        ProgressLogger.finish("VOZ EN ESPAÑOL TERMINADA", elapsed)
        return [Path(path) for path in paths], elapsed

    def _prepare(self, source, target, speed):
        """``source`` as mono 16-bit WAV at the work rate, sped up by ``speed``."""
        command = ["ffmpeg", "-nostdin", "-y", "-i", str(source)]
        if speed > 1.0:
            command += ["-af", f"atempo={speed:.6f}"]
        command += [
            "-ac", "1",
            "-ar", str(self.rules.sample_rate_hz),
            "-c:a", "pcm_s16le",
            str(target),
        ]
        self._run(command, target, "Preparar la voz de una frase")
        return target

    def _write_track(self, timeline, prepared, target):
        rate = self.rules.sample_rate_hz
        total_frames = round(timeline.duration * rate)
        with wave.open(str(target), "wb") as track:
            track.setnchannels(1)
            track.setsampwidth(2)
            track.setframerate(rate)
            written = 0
            for phrase, path in zip(timeline.phrases, prepared):
                with wave.open(str(path), "rb") as audio:
                    frames = audio.readframes(audio.getnframes())
                first = max(round(phrase.start * rate), written)
                track.writeframes(bytes(2 * (first - written)))
                track.writeframes(frames)
                written = first + len(frames) // 2
            if total_frames > written:
                track.writeframes(bytes(2 * (total_frames - written)))

    def _publish_voice(self, track, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        self._run(
            [
                "ffmpeg", "-nostdin", "-y", "-i", str(track),
                "-c:a", "libmp3lame", "-q:a", "0",
                "-ar", str(PUBLISHED_MP3_SAMPLE_RATE_HZ),
                str(target),
            ],
            target,
            "Guardar la voz en español",
        )

    def _mix(self, video_path, track, duration, target):
        rate = self.rules.sample_rate_hz
        layout = f"aresample={rate},aformat=sample_fmts=fltp:channel_layouts=stereo"
        trim = f"apad,atrim=duration={duration:.6f}"
        volume = self.rules.background_volume
        if volume > 0:
            graph = (
                f"[0:a:0]{layout},volume={volume:.6f},{trim}[background];"
                f"[1:a:0]{layout},{trim}[voice];"
                "[background][voice]amix=inputs=2:normalize=0:duration=first[audio]"
            )
        else:
            graph = f"[1:a:0]{layout},{trim}[audio]"
        self._run(
            [
                "ffmpeg", "-nostdin", "-y",
                "-i", str(video_path),
                "-i", str(track),
                "-filter_complex", graph,
                "-map", "[audio]",
                "-c:a", "pcm_s16le",
                str(target),
            ],
            target,
            "Mezclar la voz con el audio original",
        )

    def _run(self, command, target, operation):
        try:
            self.runner.run(command)
        except subprocess.CalledProcessError as error:
            raise create_operational_error(
                family="FFMPEG",
                user_message=f"FFmpeg no pudo hacer este paso del doblaje: {operation.lower()}.",
                recommended_action="Revisa el registro de la ejecución y vuelve a intentarlo.",
                operation=operation,
                resource=str(target),
                technical_metadata={
                    "command": tuple(map(str, command)),
                    "returncode": error.returncode,
                    "stderr": (error.stderr or "")[-2000:],
                },
            ) from error
