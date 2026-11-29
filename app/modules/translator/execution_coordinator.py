"""One TRADUCTOR run, from the checked video to its files in output/.

Order: settings, prompts and the voice document (before anything slow) →
Whisper → phrases (the long ones split) → English SRT → Ollama, phrase by
phrase → Spanish SRT and bilingual text → the Spanish voice, phrase by
phrase, in its place, mixed over the original audio (``dubbing.py``).
"""

from dataclasses import dataclass
import tempfile

from app.modules.audio.tts_contracts import TtsVoiceConfigurationError
from app.modules.audio.voice_builder import VoiceBuilder
from app.modules.translator.dubbing import Dubber, DubbingResult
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
from app.shared.config_manager import ConfigManager
from app.shared.operational_error import create_operational_error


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


class TranslatorExecutionCoordinator:

    def __init__(
        self,
        settings=None,
        transcriber=None,
        translator=None,
        dubber=None,
        voice_config=None,
    ):
        self._settings = settings
        self._transcriber = transcriber
        self._translator = translator
        self._dubber = dubber
        self._voice_config = voice_config

    def run(self, *, route, project):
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
        voice_config = self._voice_config or ConfigManager(
            voice_config_id=route.voice_config_id
        )
        voice_name = _voice_name(voice_config, route.voice_config_id)
        dubber = self._dubber or Dubber(
            dubbing_rules, VoiceBuilder(config_manager=voice_config)
        )
        transcriber = self._transcriber or TranslatorTranscriber(settings)
        paths = output_paths(project, names)
        project.base_path.mkdir(parents=True, exist_ok=True)
        words, transcription_seconds = transcriber.transcribe(route.video.path)
        build = build_split_phrases(words, rules, long_rules)
        phrases = build.phrases
        write_source_subtitles(paths.source_subtitles, phrases)
        translated, translation_seconds = translator.translate(phrases)
        write_translation(paths, translated, names)
        work_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="run_", dir=work_dir, ignore_cleanup_errors=True
        ) as directory:
            dubbing = dubber.dub(
                translated,
                route.video.path,
                route.video.duration,
                directory,
                paths.voice,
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
        )


def _voice_name(voice_config, voice_config_id):
    """The menu name of the chosen voice (a CONFIG error if its document is wrong)."""
    try:
        return voice_config.get_tts_voice_configuration().display_name
    except (OSError, ValueError, TtsVoiceConfigurationError) as error:
        raise create_operational_error(
            family="CONFIG",
            user_message=f"No se pudo leer la voz «{voice_config_id}»: {error}",
            recommended_action=(
                f"Revisa «config/voice_configs/{voice_config_id}.json» o elige otra voz."
            ),
            operation="Cargar la voz del TRADUCTOR",
        ) from error
