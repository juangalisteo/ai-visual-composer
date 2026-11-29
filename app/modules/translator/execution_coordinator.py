"""One TRADUCTOR run, from the checked video to its files in output/.

Order: settings and prompts (before anything slow) → Whisper → phrases (the long ones split) →
English SRT → Ollama, phrase by phrase → Spanish SRT and bilingual text.
"""

from dataclasses import dataclass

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


class TranslatorExecutionCoordinator:

    def __init__(self, settings=None, transcriber=None, translator=None):
        self._settings = settings
        self._transcriber = transcriber
        self._translator = translator

    def run(self, *, route, project):
        settings = self._settings or TranslatorSettings()
        rules = settings.phrase_rules()
        long_rules = settings.long_phrase_rules()
        names = settings.output_names()
        # Settings and prompts are read before Whisper: a CONFIG error stops
        # the run before the slow steps.
        translator = self._translator or PhraseTranslator(
            ConfigManager().get_ai_config(),
            settings.translation_rules(),
            rules,
        )
        translator.prepare()
        transcriber = self._transcriber or TranslatorTranscriber(settings)
        paths = output_paths(project, names)
        project.base_path.mkdir(parents=True, exist_ok=True)
        words, transcription_seconds = transcriber.transcribe(route.video.path)
        build = build_split_phrases(words, rules, long_rules)
        phrases = build.phrases
        write_source_subtitles(paths.source_subtitles, phrases)
        translated, translation_seconds = translator.translate(phrases)
        write_translation(paths, translated, names)
        return TranslatorResult(
            video=route.video,
            word_count=len(words),
            phrases=phrases,
            split_count=build.split_count,
            translated=translated,
            transcription_seconds=transcription_seconds,
            translation_seconds=translation_seconds,
            paths=paths,
        )
