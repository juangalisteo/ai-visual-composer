"""One TRADUCTOR run, from the checked video to its files in output/.

Order: settings, prompts, the voice document and the STUDIO profiles
(before anything slow) → Whisper → phrases (the long ones split) → English
SRT → Ollama, phrase by phrase → the Spanish numbers in words (NUM1; the
English stays as Whisper writes it) → Spanish SRT and bilingual text → the
Spanish voice, phrase by phrase, in its place, mixed over the original audio
(``dubbing.py``) → with a subtitle style that lights up the word that
sounds, Whisper listens to the Spanish voice to time each word of the
translation (``word_times.py``) → the final video with STUDIO's render, with
the Spanish subtitles in the chosen style if they were asked for
(``final_video.py``).
"""

from dataclasses import dataclass, replace
from pathlib import Path
import tempfile

from app.modules.audio.tts_contracts import TtsVoiceConfigurationError
from app.modules.audio.voice_builder import VoiceBuilder
from app.modules.translator.dubbing import Dubber, DubbingResult
from app.modules.translator.final_video import (
    FinalVideoMaker,
    FinalVideoResult,
    lights_up_words,
    resolve_profiles,
)
from app.modules.translator.output import (
    TranslatorOutputPaths,
    output_paths,
    write_source_subtitles,
    write_translation,
)
from app.modules.translator.phrases import Phrase, build_split_phrases
from app.modules.translator.settings import TranslatorSettings
from app.modules.translator.transcription import TranslatorTranscriber
from app.modules.translator.translation import PhraseTranslator, TranslatedPhrase
from app.modules.translator.video_input import TranslatorVideo
from app.modules.translator.word_times import DubbedVoiceListener, phrase_word_times
from app.shared.config_manager import ConfigManager
from app.shared.media_probe import MediaProbe
from app.shared.number_words import number_words
from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger


@dataclass(frozen=True)
class TranslatorResult:
    video: TranslatorVideo
    word_count: int
    phrases: tuple[Phrase, ...]
    split_count: int
    translated: tuple[TranslatedPhrase, ...]
    transcription_seconds: float
    translation_seconds: float
    paths: TranslatorOutputPaths
    voice_name: str
    dubbing: DubbingResult
    final_video: FinalVideoResult
    word_times_seconds: float | None = None
    heard_words: int | None = None
    timed_words: int | None = None


class TranslatorExecutionCoordinator:
    def __init__(
        self,
        settings=None,
        transcriber=None,
        translator=None,
        dubber=None,
        voice_config=None,
        video_maker=None,
        profiles=None,
        media_probe=None,
        voice_listener=None,
    ):
        self._settings = settings
        self._transcriber = transcriber
        self._translator = translator
        self._dubber = dubber
        self._voice_config = voice_config
        self._video_maker = video_maker
        self._profiles = profiles
        self._media_probe = media_probe
        self._voice_listener = voice_listener

    def run(self, *, route, project, subtitle_profile_key=None):
        """``subtitle_profile_key``: the style chosen in FAMILIA and PERFIL
        (None: the format's default, if subtitles were asked for)."""
        settings = self._settings or TranslatorSettings()
        rules = settings.phrase_rules()
        long_rules = settings.long_phrase_rules()
        names = settings.output_names()
        dubbing_rules = settings.dubbing_rules()
        work_dir = settings.work_dir()
        # Settings, prompts and the voice are read before Whisper: a CONFIG
        # error stops the run before the slow steps.
        translator = self._translator or PhraseTranslator(
            ConfigManager().get_ai_config(),
            settings.translation_rules(),
            rules,
        )
        translator.prepare()
        # A cloned voice (CV1d) is checked here too (its recording exists,
        # can be read and is long enough): a Spanish error before Whisper.
        voice_config = self._voice_config or ConfigManager(
            voice_config_id=route.voice_config_id,
            cloned_voice=route.cloned_voice,
        )
        voice_name = _voice_name(voice_config, route)
        dubber = self._dubber or Dubber(
            dubbing_rules, VoiceBuilder(config_manager=voice_config)
        )
        profiles = self._profiles or resolve_profiles(
            settings,
            route.profile_format,
            route.subtitles,
            subtitle_profile_key=subtitle_profile_key,
        )
        # Only a style that lights up the word that sounds needs its time.
        voice_listener = None
        if lights_up_words(profiles):
            # Read now: a CONFIG error stops the run before Whisper.
            settings.voice_language()
            voice_listener = self._voice_listener or DubbedVoiceListener(settings)
        video_seconds = self._video_seconds(route.video, profiles.profile)
        video_maker = self._video_maker or FinalVideoMaker()
        transcriber = self._transcriber or TranslatorTranscriber(settings)
        paths = output_paths(project, names)
        project.base_path.mkdir(parents=True, exist_ok=True)
        words, transcription_seconds = transcriber.transcribe(route.video.path)
        build = build_split_phrases(words, rules, long_rules)
        phrases = build.phrases
        write_source_subtitles(paths.source_subtitles, phrases)
        translated, translation_seconds = translator.translate(phrases)
        translated = tuple(
            replace(item, spanish=number_words(item.spanish)) for item in translated
        )
        write_translation(paths, translated, names)
        work_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="run_", dir=work_dir, ignore_cleanup_errors=True
        ) as directory:
            dubbing = dubber.dub(
                translated,
                route.video.path,
                video_seconds,
                directory,
                paths.voice,
            )
            word_times = None
            word_times_seconds = None
            if voice_listener is not None:
                heard, word_times_seconds = voice_listener.listen(
                    dubbing.voice_path, Path(directory) / "palabras"
                )
                word_times = phrase_word_times(
                    (
                        (phrase.start, phrase.end, phrase.spanish)
                        for phrase in dubbing.timeline.phrases
                    ),
                    heard,
                )
                if word_times is not None:
                    ProgressLogger.info(
                        f"Palabras con el tiempo de Whisper: {word_times.heard} "
                        f"de {word_times.total} (las demás, repartidas por letras)"
                    )
            final_video = video_maker.make(
                profiles,
                dubbing.timeline,
                route.video.path,
                dubbing.mix_path,
                project.video_path(),
                directory,
                **(
                    {"word_timing": word_times.timing} if word_times is not None else {}
                ),
            )
        return TranslatorResult(
            video=route.video,
            word_count=len(words),
            phrases=phrases,
            split_count=build.split_count,
            translated=translated,
            transcription_seconds=transcription_seconds,
            translation_seconds=translation_seconds,
            paths=paths,
            voice_name=voice_name,
            dubbing=dubbing,
            final_video=final_video,
            word_times_seconds=word_times_seconds,
            heard_words=None if word_times is None else word_times.heard,
            timed_words=None if word_times is None else word_times.total,
        )

    def _video_seconds(self, video, profile):
        """How long the dubbed video lasts before the voice (S1: the picture rules).

        With the tolerance of the format's STUDIO profile: an English sound
        that lasts longer than the picture is cut at the end and a shorter
        one is filled with silence; when both already last the same, the
        file's length, as before S1.
        """
        info = (self._media_probe or MediaProbe()).inspect(video.path)
        return info.output_duration(profile.max_stream_duration_difference)


def _voice_name(voice_config, route):
    """The menu name of the chosen voice (a CONFIG error if its document is wrong).

    A cloned voice that cannot be used stops with its own Spanish error
    (``cloned_voices.py``); the voice is never changed.
    """
    try:
        return voice_config.get_tts_voice_configuration().display_name
    except (OSError, ValueError, TtsVoiceConfigurationError) as error:
        if route.cloned_voice is not None:
            name = route.cloned_voice
            action = (
                "Revisa «config/cloned_voices.json» y la grabación de la voz "
                "o elige otra voz."
            )
        else:
            name = route.voice_config_id
            action = f"Revisa «config/voice_configs/{name}.json» o elige otra voz."
        raise create_operational_error(
            family="CONFIG",
            user_message=f"No se pudo leer la voz «{name}»: {error}",
            recommended_action=action,
            operation="Cargar la voz del TRADUCTOR",
        ) from error
