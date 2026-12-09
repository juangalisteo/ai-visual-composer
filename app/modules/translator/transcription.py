"""The English words of the video, each with its time, from Whisper.

It is the transcription STUDIO uses for a video (the audio taken out with
FFmpeg, ``SubtitleBuilder`` and its Triton and CUDA caches inside the
project), with one change: the language is ``source_language`` of
``config/translator.json`` (or, to time the words of the dubbed voice, its
``voice_language``, given as ``language``: ``word_times.py``). The model and
the device stay those of ``config/whisper.json``, whose ``language`` (GUION and STUDIO) is not touched.
The work files go to a subfolder of ``work_dir``, removed at the end.
"""

from dataclasses import replace
import tempfile
import time

from app.modules.subtitles.io.external_media_subtitles import (
    ExternalMediaSubtitlePreparationService,
)
from app.modules.subtitles.io.subtitle_builder import SubtitleBuilder
from app.modules.subtitles.io.whisper_settings import whisper_transcription_config
from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger


class TranslatorTranscriber:

    def __init__(self, settings, preparation_service=None, language=None):
        self.settings = settings
        self._preparation_service = preparation_service
        self._language = language

    def preparation_service(self):
        if self._preparation_service is None:
            config = replace(
                whisper_transcription_config(),
                language=(self._language or self.settings.source_language)(),
            )
            self._preparation_service = ExternalMediaSubtitlePreparationService(
                subtitle_builder=SubtitleBuilder(transcription_config=config),
            )
        return self._preparation_service

    def transcribe(self, video_path):
        """``(words, seconds)``: Whisper's timed words and how long it took."""
        service = self.preparation_service()
        work_dir = self.settings.work_dir()
        ProgressLogger.start("TRANSCRIBIENDO EL INGLÉS")
        start = time.perf_counter()
        work_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="run_", dir=work_dir, ignore_cleanup_errors=True
        ) as directory:
            try:
                prepared = service.prepare(
                    media_path=video_path,
                    working_directory=directory,
                )
            except RuntimeError as error:
                if type(error) is not RuntimeError:
                    raise
                raise create_operational_error(
                    family="SUBTITLES",
                    user_message=(
                        f"Whisper no sacó ninguna palabra del audio de «{video_path.name}»."
                    ),
                    recommended_action=(
                        "Comprueba que el vídeo tenga voz en inglés que se oiga y "
                        "vuelve a intentarlo."
                    ),
                    operation="Transcribir el inglés con Whisper",
                    resource=str(video_path),
                ) from error
        words = prepared.timing.words
        elapsed = time.perf_counter() - start
        ProgressLogger.finish(f"INGLÉS TRANSCRITO: {len(words)} palabras", elapsed)
        return words, elapsed
