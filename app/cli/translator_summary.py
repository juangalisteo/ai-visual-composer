"""Terminal summary of a TRADUCTOR run, with the block STUDIO uses.

``Formato`` (by its menu name), the video with its size and duration, the
phrases (and how many long ones were split) and words, the answers Ollama had to repeat, the voice
and what the dubbing did (phrases sped up, pushed and seconds added), the
subtitles (the name of the chosen profile, or «No»; with a style that lights
up the word that sounds, how many words got Whisper's time), the output
files with the final video and its length, ``Estado final`` and the block of
times (Whisper, Ollama, the voice, the dubbed audio, the words, the render
and the total).
"""

from app.managers.pipeline_summary import PipelineSummary
from app.modules.translator.settings import TranslatorSettings
from app.shared.screen_number import screen_decimal


def print_translator_summary(request, result, elapsed_seconds, settings=None):
    route = request.route
    summary = PipelineSummary(request.project_name, include_visual_metrics=False)
    summary.add_detail("Formato", _format_name(route.profile_format, settings))
    video = result.video
    summary.add_detail("Video fuente", video.path)
    summary.add_detail("Tamaño", f"{video.width} × {video.height}")
    summary.add_detail("Duración vídeo", f"{screen_decimal(video.duration, 2)} s")
    summary.add_detail("Frases", len(result.phrases))
    summary.add_detail("Frases partidas", result.split_count)
    summary.add_detail("Palabras (inglés)", result.word_count)
    summary.add_detail(
        "Frases repetidas a Ollama",
        sum(1 for item in result.translated if item.attempts > 1),
    )
    timeline = result.dubbing.timeline
    final_video = result.final_video
    summary.add_detail("Voz", result.voice_name)
    summary.add_detail("Subtítulos", final_video.subtitle_profile_name or "No")
    if getattr(result, "timed_words", None) is not None:
        summary.add_detail(
            "Palabras a su tiempo", f"{result.heard_words} de {result.timed_words}"
        )
    summary.add_detail("Frases aceleradas", timeline.accelerated)
    summary.add_detail("Frases desplazadas", timeline.displaced)
    summary.add_detail(
        "Segundos añadidos", f"{screen_decimal(timeline.added_seconds, 2)} s"
    )
    summary.add_detail("SRT inglés", result.paths.source_subtitles)
    summary.add_detail("SRT español", result.paths.translated_subtitles)
    summary.add_detail("Texto bilingüe", result.paths.bilingual_text)
    summary.add_detail("Voz en español", result.paths.voice)
    if final_video.painted_subtitle_path is not None:
        summary.add_detail("SRT pintado", final_video.painted_subtitle_path)
    if getattr(final_video, "word_times_path", None) is not None:
        summary.add_detail("Archivo de palabras", final_video.word_times_path)
    summary.add_detail("Video final", final_video.video_path)
    summary.add_detail("Duración final", f"{screen_decimal(final_video.duration, 2)} s")
    summary.add_detail("Estado final", "TRADUCTOR COMPLETADO")
    summary.add_stage("Transcripción (Whisper)", result.transcription_seconds)
    summary.add_stage("Traducción (Ollama)", result.translation_seconds)
    summary.add_stage("Voz en español", result.dubbing.voice_seconds)
    summary.add_stage("Audio doblado", result.dubbing.audio_seconds)
    if getattr(result, "word_times_seconds", None) is not None:
        summary.add_stage("Tiempos de palabras (Whisper)", result.word_times_seconds)
    summary.add_stage("Render STUDIO", final_video.render_seconds)
    summary.set_total_time(elapsed_seconds)
    summary.print()


def _format_name(profile_format, settings):
    for translator_format in (settings or TranslatorSettings()).formats():
        if translator_format.format_id == profile_format:
            return translator_format.display_name
    return profile_format
