"""One TRADUCTOR run, from the checked video to its files in output/."""

from dataclasses import dataclass

from app.modules.translator.phrases import Phrase, build_phrases
from app.modules.translator.settings import TranslatorSettings
from app.modules.translator.transcription import TranslatorTranscriber
from app.modules.translator.translation import PhraseTranslator, TranslatedPhrase
from app.modules.translator.video_input import TranslatorVideo
from app.shared.config_manager import ConfigManager


@dataclass(frozen=True)
class TranslatorResult:
    video: TranslatorVideo
    word_count: int
    phrases: tuple[Phrase, ...]
    translated: tuple[TranslatedPhrase, ...]
    transcription_seconds: float
    translation_seconds: float


class TranslatorExecutionCoordinator:

    def __init__(self, settings=None, transcriber=None, translator=None):
        self._settings = settings
        self._transcriber = transcriber
        self._translator = translator

    def run(self, *, route, project):
        settings = self._settings or TranslatorSettings()
        rules = settings.phrase_rules()
        # Settings and prompts are read before Whisper: a CONFIG error stops
        # the run before the slow steps.
        translator = self._translator or PhraseTranslator(
            ConfigManager().get_ai_config(),
            settings.translation_rules(),
            rules,
        )
        translator.prepare()
        transcriber = self._transcriber or TranslatorTranscriber(settings)
        project.base_path.mkdir(parents=True, exist_ok=True)
        words, transcription_seconds = transcriber.transcribe(route.video.path)
        phrases = build_phrases(words, rules)
        translated, translation_seconds = translator.translate(phrases)
        return TranslatorResult(
            video=route.video,
            word_count=len(words),
            phrases=phrases,
            translated=translated,
            transcription_seconds=transcription_seconds,
            translation_seconds=translation_seconds,
        )
