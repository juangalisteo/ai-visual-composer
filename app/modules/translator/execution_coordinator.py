"""One TRADUCTOR run, from the checked video to its files in output/."""

from dataclasses import dataclass

from app.modules.translator.phrases import Phrase, build_phrases
from app.modules.translator.settings import TranslatorSettings
from app.modules.translator.transcription import TranslatorTranscriber
from app.modules.translator.video_input import TranslatorVideo


@dataclass(frozen=True)
class TranslatorResult:
    video: TranslatorVideo
    word_count: int
    phrases: tuple[Phrase, ...]
    transcription_seconds: float


class TranslatorExecutionCoordinator:

    def __init__(self, settings=None, transcriber=None):
        self._settings = settings
        self._transcriber = transcriber

    def run(self, *, route, project):
        settings = self._settings or TranslatorSettings()
        transcriber = self._transcriber or TranslatorTranscriber(settings)
        rules = settings.phrase_rules()
        project.base_path.mkdir(parents=True, exist_ok=True)
        words, transcription_seconds = transcriber.transcribe(route.video.path)
        phrases = build_phrases(words, rules)
        return TranslatorResult(
            video=route.video,
            word_count=len(words),
            phrases=phrases,
            transcription_seconds=transcription_seconds,
        )
