"""Check of a cloned voice, segment by segment (CV1c).

Chatterbox, with a cloned voice, sometimes does not stop at the end of a
segment: it adds a sound without words (a grunt or a murmur) or reads part
of the text again. The quiet-edge trim does not remove it because it is loud.
After the voice is read, this check listens to every segment with Whisper:

- after the last word of the segment's text there must be no sound and no
  word. A sound without words is cut, leaving after the last word the same
  margin the voice keeps at the end of every segment
  (``backend_options.segment_trim.keep_seconds``);
- words after the last one (a repeated sentence), a missing ending or a sound
  stuck to the last word (a cut that would not be safe) make the segment be
  read again with another seed, up to ``max_rereads`` times. If it is still
  wrong, the run stops with a Spanish error; the voice is never changed;
- every word of the segment's text must be heard (CV1e): Chatterbox sometimes
  reads the first sentence of a segment and skips the others. The heard words
  are compared with the written ones in order (without case, marks or
  accents; ``word_similarity`` forgives small Whisper errors); when more than
  ``max_missing_words`` are not heard, the segment is read again like above,
  and the error names the sentences that are missing. The text has its
  numbers in words and so do the heard words (``convert_heard_words``, NUM1):
  Whisper writes «2027» where the voice says «dos mil veintisiete».

The TRADUCTOR (CV1d) reads its phrases in one batch: ``apply_many`` checks the
segments of every phrase with one Whisper process per round and reads the
wrong ones again with one load of the voice.

The values and the new texts come from ``segment_check`` in
``config/cloned_voices.json`` (``parse_segment_check``). The GPU never holds
both models: the voice process has finished (and freed it) before Whisper
starts, and Whisper has finished before a segment is read again.
"""

from array import array
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
import json
import math
import os
from pathlib import Path
import random
from string import Formatter
import subprocess
import sys
import time
import unicodedata
import wave

from app.modules.audio.external_tts_process import (
    parse_segment_trim,
    parse_segmentation,
    split_speech_segments,
)
from app.modules.audio.tts_contracts import (
    TTS_SEED_MAX,
    TtsAudioArtifact,
    TtsBatchSynthesisRequest,
    TtsPause,
    TtsSynthesisResult,
    TtsSynthesisWorkspace,
)
from app.modules.subtitles.io.whisper_settings import (
    whisper_cuda_cache_dir,
    whisper_model_dir,
    whisper_transcription_config,
    whisper_triton_cache_dir,
)
from app.modules.subtitles.policies.heard_numbers import convert_heard_words
from app.shared.number_word_settings import number_word_settings
from app.shared.operational_error import (
    create_operational_error,
    summarize_technical_text,
)
from app.shared.progress_logger import ProgressLogger


_FULL_SCALE = 32768.0
_CHECK_FOLDER = "comprobacion_voz"
_CHECKED_AUDIO_NAME = "voz_comprobada.wav"
_OPERATION = "Comprobar la voz clonada"
_ACTION = (
    "Vuelve a lanzar la operación (cada lectura usa otra semilla) o elige "
    "otra voz en el menú VOZ. El programa no cambia de voz por su cuenta."
)
# Each key: (Spanish description for the error, lowest, highest, integer).
_FIELDS = {
    "max_rereads": ("las veces que se vuelve a leer un trozo", 0, 10, True),
    "threshold_db": ("el nivel en dB a partir del que hay sonido", -120, -1, False),
    "window_seconds": (
        "la ventana en segundos con que se mide el sonido",
        0.005,
        1,
        False,
    ),
    "word_gap_seconds": (
        "el silencio más largo dentro de la última palabra",
        0,
        1,
        False,
    ),
    "min_noise_seconds": (
        "el sonido más corto que cuenta tras la última palabra",
        0,
        1,
        False,
    ),
    "max_word_overhang_seconds": (
        "lo que la última palabra puede sonar tras el final que oye Whisper",
        0,
        2,
        False,
    ),
    "word_similarity": (
        "el parecido mínimo entre la palabra oída y la escrita",
        0.1,
        1,
        False,
    ),
    "max_missing_words": (
        "las palabras del texto de un trozo que pueden no oírse sin volver a leerlo",
        0,
        50,
        True,
    ),
}
_TEXTS_KEY = "texts"
# Each text of ``segment_check.texts``: (what it is for, the fields it may
# use, the fields it must use).
_TEXT_FIELDS = {
    "missing_words": (
        "el motivo cuando faltan palabras en un trozo",
        {"phrase", "count"},
        {"phrase"},
    ),
    "reread_one": ("el resumen con una lectura de nuevo", {"count"}, set()),
    "rereads": ("el resumen con varias lecturas de nuevo", {"count"}, {"count"}),
    "missing_rereads_all": (
        "la nota del resumen cuando todas las lecturas de nuevo son por palabras "
        "que faltan",
        {"count"},
        set(),
    ),
    "missing_rereads_some": (
        "la nota del resumen cuando parte de las lecturas de nuevo son por "
        "palabras que faltan",
        {"count"},
        {"count"},
    ),
}
# A word that ends with one of these (before closing quotes or brackets)
# closes a sentence, as in the split of the text into segments.
_SENTENCE_ENDS = (".", "!", "?", "…")
_CLOSING_MARKS = "\"'”’»)]"

OK = "ok"
TRIM = "trim"
REREAD = "reread"


@dataclass(frozen=True)
class SegmentCheckTexts:
    """``segment_check.texts``: the Spanish texts of the missing words (CV1e)."""

    missing_words: str
    reread_one: str
    rereads: str
    missing_rereads_all: str
    missing_rereads_some: str


@dataclass(frozen=True)
class SegmentCheckSettings:
    """``segment_check`` of ``config/cloned_voices.json``."""

    max_rereads: int
    threshold_db: float
    window_seconds: float
    word_gap_seconds: float
    min_noise_seconds: float
    max_word_overhang_seconds: float
    word_similarity: float
    max_missing_words: int
    texts: SegmentCheckTexts


@dataclass(frozen=True)
class HeardWord:
    """One word Whisper heard, in seconds of its segment."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class _Segment:
    """One segment to check: of which text, its place there and its text."""

    text_index: int
    index: int
    count: int
    text: str


@dataclass(frozen=True)
class SegmentVerdict:
    """What the check decided for one segment."""

    action: str
    reason: str = ""
    frames: bytes | None = None
    # Seconds of the segment: where its last word ends and what was cut.
    speech_end: float | None = None
    cut_from: float | None = None
    cut_to: float | None = None
    # Written words of the segment that Whisper did not hear (CV1e).
    missing_words: int = 0


def parse_segment_check(value):
    """Parse ``segment_check``; a ValueError says in Spanish what is wrong."""
    if not isinstance(value, dict):
        raise ValueError(
            "debe ser un objeto con "
            + ", ".join(f"«{key}»" for key in (*_FIELDS, _TEXTS_KEY))
            + "."
        )
    unknown = sorted(
        str(key) for key in value if key not in _FIELDS and key != _TEXTS_KEY
    )
    if unknown:
        raise ValueError("no admite " + ", ".join(f"«{key}»" for key in unknown) + ".")
    parsed = {}
    for key, (description, lowest, highest, integer) in _FIELDS.items():
        if key not in value:
            raise ValueError(f"falta «{key}» ({description}).")
        number = value[key]
        valid = (
            not isinstance(number, bool)
            and isinstance(number, (int, float))
            and math.isfinite(number)
            and lowest <= number <= highest
            and (not integer or isinstance(number, int))
        )
        if not valid:
            kind = "un número entero" if integer else "un número"
            raise ValueError(
                f"«{key}» ({description}) debe ser {kind} entre "
                f"{_number(lowest)} y {_number(highest)}; se recibió {number!r}."
            )
        parsed[key] = int(number) if integer else float(number)
    if _TEXTS_KEY not in value:
        raise ValueError(
            f"falta «{_TEXTS_KEY}» (los textos de las palabras que faltan)."
        )
    return SegmentCheckSettings(**parsed, texts=_parse_texts(value[_TEXTS_KEY]))


def _parse_texts(value):
    """Parse ``segment_check.texts``; a ValueError says what is wrong."""
    if not isinstance(value, dict):
        raise ValueError(
            f"«{_TEXTS_KEY}» debe ser un objeto con "
            + ", ".join(f"«{key}»" for key in _TEXT_FIELDS)
            + "."
        )
    unknown = sorted(str(key) for key in value if key not in _TEXT_FIELDS)
    if unknown:
        raise ValueError(
            f"«{_TEXTS_KEY}» no admite "
            + ", ".join(f"«{key}»" for key in unknown)
            + "."
        )
    parsed = {}
    for key, (description, allowed, required) in _TEXT_FIELDS.items():
        if key not in value:
            raise ValueError(f"falta «{_TEXTS_KEY}.{key}» ({description}).")
        text = value[key]
        fields = _template_fields(text)
        if fields is None or not required <= fields <= allowed:
            names = ", ".join(f"{{{name}}}" for name in sorted(allowed)) or "ninguno"
            must = ", ".join(f"{{{name}}}" for name in sorted(required))
            rule = f"con {must} y " if must else ""
            raise ValueError(
                f"«{_TEXTS_KEY}.{key}» ({description}) debe ser un texto {rule}sin "
                f"más campos entre llaves que {names}; se recibió {text!r}."
            )
        parsed[key] = text
    return SegmentCheckTexts(**parsed)


def _template_fields(text):
    """The fields between braces of ``text``; None if it is not a template."""
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        return {
            field for _, field, _, _ in Formatter().parse(text) if field is not None
        }
    except ValueError:
        return None


class ClonedSegmentCheck:
    """Check every segment of a cloned voice and fix it or read it again."""

    def __init__(self, settings, transcribe=None, seeds=None):
        if not isinstance(settings, SegmentCheckSettings):
            raise TypeError("settings must be SegmentCheckSettings.")
        self.settings = settings
        self._transcribe = transcribe or transcribe_words
        self._seeds = seeds or random.SystemRandom()

    def apply(self, result, request, backend, voice_label):
        """The checked voice: ``result`` itself when nothing had to change."""
        (checked,) = self._check(
            (result,),
            (request.text,),
            request.voice,
            request.workspace.path,
            backend,
            voice_label,
            batch=False,
        )
        return checked

    def apply_many(self, results, request, backend, voice_label):
        """``apply`` for every text of a batch (the TRADUCTOR's phrases, CV1d).

        ``results`` are those of ``request`` (a ``TtsBatchSynthesisRequest``),
        one per text and in order. Every round checks the segments of every
        text with one Whisper process, and the segments to read again are read
        with one load of the voice. Returns one result per text: the same
        object when nothing of that text had to change.
        """
        results = tuple(results)
        if len(results) != len(request.texts):
            raise ValueError("Cada texto de la voz necesita su audio para comprobarlo.")
        return self._check(
            results,
            request.texts,
            request.voice,
            request.workspace.path,
            backend,
            voice_label,
            batch=True,
        )

    def _check(
        self, results, texts, voice, workspace_path, backend, voice_label, batch
    ):
        start = time.perf_counter()
        max_characters = parse_segmentation(voice.backend_options)
        keep_seconds = parse_segment_trim(voice.backend_options).keep_seconds
        text_count = len(texts)
        # One entry per segment of every text: (text, segment, its text).
        segments = []
        pieces = []
        pause_frames = []
        sample_rate = None
        for text_index, (result, text) in enumerate(zip(results, texts)):
            text_segments = split_speech_segments(
                text,
                sentence_pause_seconds=voice.prosody.sentence_pause_seconds,
                paragraph_pause_seconds=voice.prosody.paragraph_pause_seconds,
                max_characters=max_characters,
            )
            rate, frames = _read_wav(result.staged_audio.path)
            if sample_rate is None:
                sample_rate = rate
            elif rate != sample_rate:
                raise ValueError(
                    "Los audios de la voz tienen frecuencias de muestreo distintas."
                )
            text_pieces, text_pauses = _split_at_pauses(
                frames, rate, result.pauses, len(text_segments), voice_label
            )
            pause_frames.append(text_pauses)
            for segment_index, segment in enumerate(text_segments):
                segments.append(
                    _Segment(
                        text_index=text_index,
                        index=segment_index,
                        count=len(text_segments),
                        text=segment.text,
                    )
                )
            pieces.extend(text_pieces)

        def label(position):
            segment = segments[position]
            text = f"trozo {segment.index + 1} de {segment.count}"
            if batch:
                text += f" de la frase {segment.text_index + 1} de {text_count}"
            return text

        def file_name(position):
            segment = segments[position]
            name = f"trozo_{segment.index + 1:03d}.wav"
            if batch:
                name = f"frase_{segment.text_index + 1:03d}_{name}"
            return name

        total = len(segments)
        folder = workspace_path / _CHECK_FOLDER
        readings = [1] * total
        changed = set()
        pending = list(range(total))
        trimmed = 0
        reread = 0
        reread_missing = 0
        round_number = 0
        while pending:
            round_number += 1
            round_folder = folder / f"ronda_{round_number}"
            round_folder.mkdir(parents=True, exist_ok=True)
            paths = []
            for position in pending:
                path = round_folder / file_name(position)
                _write_wav(path, sample_rate, pieces[position])
                paths.append(path)
            heard = self._transcribe(paths, round_folder)
            again = []
            for position, words in zip(pending, heard):
                verdict = analyze_segment(
                    pieces[position],
                    sample_rate,
                    words,
                    segments[position].text,
                    self.settings,
                    keep_seconds,
                )
                if verdict.action == TRIM:
                    pieces[position] = verdict.frames
                    changed.add(segments[position].text_index)
                    trimmed += 1
                    ProgressLogger.detail(
                        f"Voz clonada, {label(position)}: "
                        f"{verdict.reason} ({_seconds(verdict.cut_from)}–"
                        f"{_seconds(verdict.cut_to)} s del trozo); recortado "
                        "tras la última palabra."
                    )
                elif verdict.action == REREAD:
                    again.append((position, verdict.reason))
                    if verdict.missing_words:
                        reread_missing += 1
            if not again:
                break
            for position, reason in again:
                if readings[position] > self.settings.max_rereads:
                    raise _unreadable_error(
                        voice_label,
                        label(position),
                        readings[position],
                        reason,
                        _error_metadata(segments[position], readings[position], batch),
                    )
            seed = self._next_seed(voice.seed, round_number)
            for position, reason in again:
                readings[position] += 1
                ProgressLogger.info(
                    f"Voz clonada: el {label(position)} se vuelve a "
                    f"leer con otra semilla ({reason}; lectura "
                    f"{readings[position]} de {self.settings.max_rereads + 1})."
                )
            new_pieces = self._read_again(
                backend,
                voice,
                seed,
                [segments[position].text for position, _ in again],
                folder / f"lectura_{round_number}",
                sample_rate,
            )
            for (position, _), piece in zip(again, new_pieces):
                pieces[position] = piece
                changed.add(segments[position].text_index)
            reread += len(again)
            if batch:
                which = "; ".join(label(position) for position, _ in again)
            else:
                which = (
                    ", ".join(
                        str(segments[position].index + 1) for position, _ in again
                    )
                    + f" de {total}"
                )
            ProgressLogger.detail(
                f"Voz clonada: semilla {seed} para volver a leer {which}."
            )
            pending = [position for position, _ in again]

        elapsed = time.perf_counter() - start
        texts_note = f"{text_count} frases, " if batch else ""
        ProgressLogger.detail(
            f"Voz clonada comprobada con Whisper en {_seconds(elapsed)} s: "
            f"{texts_note}{total} trozos, {trimmed} recortados, "
            f"{_rereads_note(self.settings.texts, reread, reread_missing)}."
        )
        checked = []
        first = 0
        for text_index, result in enumerate(results):
            count = len(pause_frames[text_index]) + 1
            if text_index not in changed:
                checked.append(result)
                first += count
                continue
            name = (
                f"voz_comprobada_{text_index + 1:03d}.wav"
                if batch
                else _CHECKED_AUDIO_NAME
            )
            checked_path = workspace_path / name
            pauses = _join(
                checked_path,
                sample_rate,
                pieces[first : first + count],
                pause_frames[text_index],
            )
            first += count
            checked.append(
                TtsSynthesisResult(
                    staged_audio=TtsAudioArtifact(
                        path=checked_path,
                        container="wav",
                        codec="pcm_s16le",
                        sample_rate_hz=sample_rate,
                        channels=1,
                    ),
                    word_timings=result.word_timings,
                    pauses=pauses,
                    diagnostic=result.diagnostic,
                )
            )
        return tuple(checked)

    def _next_seed(self, voice_seed, round_number):
        """With a voice seed, the same seeds in every run; otherwise new ones."""
        if voice_seed is None:
            return self._seeds.randint(0, TTS_SEED_MAX)
        return (voice_seed + round_number) % (TTS_SEED_MAX + 1)

    @staticmethod
    def _read_again(backend, voice, seed, texts, folder, sample_rate):
        """Read ``texts`` again with ``seed``: one load of the model for all."""
        folder.mkdir(parents=True, exist_ok=True)
        voice = replace(voice, seed=seed)
        workspace = TtsSynthesisWorkspace(workspace_id=folder.name, path=folder)
        many = getattr(backend, "synthesize_many", None)
        if not callable(many):
            # A backend without batch reuses its staging file name: read
            # each result before synthesizing the next one.
            from app.modules.audio.tts_contracts import TtsSynthesisRequest

            pieces = []
            for text in texts:
                result = backend.synthesize(
                    TtsSynthesisRequest(text=text, voice=voice, workspace=workspace)
                )
                pieces.append(_read_again_frames(result, sample_rate))
            return pieces
        results = tuple(
            many(
                TtsBatchSynthesisRequest(
                    texts=tuple(texts), voice=voice, workspace=workspace
                )
            )
        )
        if len(results) != len(texts):
            raise ValueError(
                "La voz devolvió un número de audios distinto del de textos."
            )
        return [_read_again_frames(result, sample_rate) for result in results]


def _read_again_frames(result, sample_rate):
    rate, frames = _read_wav(result.staged_audio.path)
    if rate != sample_rate:
        raise ValueError(
            "El trozo leído de nuevo tiene otra frecuencia de muestreo."
        )
    return frames


def analyze_segment(frames, sample_rate, words, text, settings, keep_seconds):
    """Decide what to do with one segment (16-bit mono ``frames``).

    ``words`` are the words Whisper heard in it and ``text`` the text it
    reads. Every word of ``text`` must be heard (up to ``max_missing_words``
    may not) and nothing may sound after its last word.
    """
    expected = _tokens(text)
    heard = [word for word in words if _normalize(word.text)]
    if not heard:
        return SegmentVerdict(REREAD, "Whisper no oye ninguna palabra")
    heard_tokens = [_normalize(word.text) for word in heard]
    last = _last_word_index(expected, heard_tokens, settings)
    if last is None:
        return SegmentVerdict(REREAD, "falta el final del texto")
    missing = _unheard_words(expected, heard_tokens[: last + 1], settings)
    if len(missing) > settings.max_missing_words:
        return SegmentVerdict(
            REREAD,
            settings.texts.missing_words.format(
                phrase=_sentences_of(text, missing), count=len(missing)
            ),
            missing_words=len(missing),
        )
    extra = heard[last + 1 :]
    if extra:
        shown = " ".join(word.text for word in extra[:8])
        if len(extra) > 8:
            shown += " …"
        return SegmentVerdict(REREAD, f"palabras de más: «{shown}»")

    whisper_end = heard[last].end
    samples = _samples(frames)
    window = max(1, round(settings.window_seconds * sample_rate))
    threshold = _FULL_SCALE * 10 ** (settings.threshold_db / 20)
    runs = _sound_runs(samples, window, threshold)
    gap = settings.word_gap_seconds * sample_rate
    merged = []
    for begin, end in runs:
        if merged and begin - merged[-1][1] < gap:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((begin, end))
    limit = whisper_end * sample_rate
    spoken = [run for run in merged if run[0] < limit]
    if not spoken:
        return SegmentVerdict(REREAD, "no se encuentra la última palabra")
    speech_end = spoken[-1][1]
    if speech_end - limit > settings.max_word_overhang_seconds * sample_rate:
        return SegmentVerdict(
            REREAD,
            "sonido pegado a la última palabra",
            speech_end=speech_end / sample_rate,
        )
    min_noise = settings.min_noise_seconds * sample_rate
    noise = [
        run for run in runs if run[0] >= speech_end and run[1] - run[0] >= min_noise
    ]
    if not noise:
        return SegmentVerdict(OK, speech_end=speech_end / sample_rate)
    target = speech_end + round(keep_seconds * sample_rate)
    cut = min(target, noise[0][0])
    kept = samples[:cut]
    # A fade over the last window before the cut: no click, no onset left.
    fade = min(window, cut - speech_end)
    for step in range(fade):
        position = cut - fade + step
        kept[position] = int(kept[position] * (fade - step) / (fade + 1))
    kept.extend([0] * max(0, target - cut))
    if sys.byteorder != "little":
        kept.byteswap()
    loudest = max(_rms_db(samples[begin:end]) for begin, end in noise)
    return SegmentVerdict(
        TRIM,
        f"sonido sin palabras tras «{heard[last].text}» (hasta "
        f"{_number(round(loudest))} dB)",
        frames=kept.tobytes(),
        speech_end=speech_end / sample_rate,
        cut_from=noise[0][0] / sample_rate,
        cut_to=noise[-1][1] / sample_rate,
    )


def transcribe_words(paths, output_dir):
    """Whisper (``config/whisper.json``) over every file, in one process.

    Returns the words of each file, in order, with their numbers in words
    (NUM1). Same model and options as the subtitles; no time limit.
    """
    paths = [Path(path) for path in paths]
    config = whisper_transcription_config()
    in_words = number_word_settings().converts(config.language)
    arguments = list(config.cli_arguments())
    if "--output_format" in arguments:
        arguments[arguments.index("--output_format") + 1] = "json"
    else:
        arguments += ["--output_format", "json"]
    command = [
        "python",
        "-m",
        "whisper",
        *(str(path) for path in paths),
        *arguments,
        "--model_dir",
        str(whisper_model_dir()),
        "--output_dir",
        str(output_dir),
    ]
    cuda_cache_dir = whisper_cuda_cache_dir()
    cuda_cache_dir.mkdir(parents=True, exist_ok=True)
    environment = {
        **os.environ,
        "TRITON_CACHE_DIR": str(whisper_triton_cache_dir()),
        "CUDA_CACHE_PATH": str(cuda_cache_dir),
        "PYTHONIOENCODING": "utf-8",
    }
    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=environment,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise create_operational_error(
            family="AUDIO",
            user_message="No se pudo comprobar la voz clonada con Whisper.",
            recommended_action=(
                "Comprueba la instalación de Whisper (docs/INSTALL.md) y vuelve "
                "a lanzar la operación."
            ),
            operation=_OPERATION,
            resource=str(output_dir),
            technical_metadata={
                "output_summary": summarize_technical_text(
                    getattr(error, "output", None) or str(error)
                ),
            },
        ) from error
    heard = []
    for path in paths:
        document_path = Path(output_dir) / f"{path.stem}.json"
        try:
            document = json.loads(document_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise create_operational_error(
                family="AUDIO",
                user_message=(
                    "Whisper terminó sin dejar las palabras de un trozo de la voz "
                    "clonada."
                ),
                recommended_action="Vuelve a lanzar la operación.",
                operation=_OPERATION,
                resource=str(document_path),
            ) from error
        words = [
            word
            for segment in document.get("segments", ())
            for word in segment.get("words", ())
        ]
        if in_words:
            words = [word for word, _ in convert_heard_words(words)[0]]
        heard.append(
            tuple(
                HeardWord(
                    text=str(word.get("word", "")).strip(),
                    start=float(word.get("start", 0.0)),
                    end=float(word.get("end", 0.0)),
                )
                for word in words
            )
        )
    return heard


def _last_word_index(expected, heard, settings):
    """Index of the heard word where the text ends, or None without text.

    Word alignment by edit distance (a heard word matches a written one when
    they are alike; a misheard word costs 1, a missing or an added one too).
    The last written word goes where the text read up to it costs least; on
    a tie, the earliest place, so a repeated ending is always extra. A last
    word heard as two words takes both.
    """
    if not expected or not heard:
        return None
    rows, columns = len(expected), len(heard)
    # cost[column]: the text without its last word against heard[:column].
    previous = list(range(columns + 1))
    for row in range(1, rows):
        current = [row] + [0] * columns
        for column in range(1, columns + 1):
            pair = 0 if _similar(expected[row - 1], heard[column - 1], settings) else 1
            current[column] = min(
                previous[column - 1] + pair,
                previous[column] + 1,
                current[column - 1] + 1,
            )
        previous = current
    last = expected[-1]
    candidates = []
    for column in range(columns):
        alone = _ratio(last, heard[column])
        if column + 1 < columns:
            joined = _ratio(last, heard[column] + heard[column + 1])
            if joined >= settings.word_similarity and joined > alone:
                candidates.append((previous[column], 0, column + 1))
                continue
        pair = 0 if alone >= settings.word_similarity else 1
        candidates.append((previous[column] + pair, pair, column))
    return min(candidates)[2]


def _unheard_words(expected, heard, settings):
    """Indexes of the written words that no heard word matches (CV1e).

    The most written words matched in order with alike heard words (a common
    subsequence by ``word_similarity``): a misheard word that is still alike
    counts as heard; a skipped sentence leaves all its words unmatched.
    """
    rows, columns = len(expected), len(heard)
    alike = [
        [_similar(written, spoken, settings) for spoken in heard]
        for written in expected
    ]
    matched = [[0] * (columns + 1) for _ in range(rows + 1)]
    for row in range(1, rows + 1):
        for column in range(1, columns + 1):
            matched[row][column] = max(
                matched[row - 1][column],
                matched[row][column - 1],
                matched[row - 1][column - 1] + 1 if alike[row - 1][column - 1] else 0,
            )
    unheard = []
    row, column = rows, columns
    while row > 0:
        if (
            column > 0
            and alike[row - 1][column - 1]
            and matched[row][column] == matched[row - 1][column - 1] + 1
        ):
            row -= 1
            column -= 1
        elif column > 0 and matched[row][column] == matched[row][column - 1]:
            column -= 1
        else:
            row -= 1
            unheard.append(row)
    return sorted(unheard)


def _sentences_of(text, indexes):
    """The sentences of ``text`` that hold the words at ``indexes``.

    ``indexes`` count the words of ``_tokens(text)``; the sentences keep the
    text as it is written (with its marks).
    """
    wanted = set(indexes)
    sentences = []
    current = []
    has_wanted = False
    position = 0
    for raw in str(text).split():
        current.append(raw)
        if _normalize(raw):
            has_wanted = has_wanted or position in wanted
            position += 1
        if raw.rstrip(_CLOSING_MARKS).endswith(_SENTENCE_ENDS):
            if has_wanted:
                sentences.append(" ".join(current))
            current = []
            has_wanted = False
    if current and has_wanted:
        sentences.append(" ".join(current))
    return " ".join(sentences)


def _rereads_note(texts, rereads, missing):
    """«1 lectura de nuevo (faltaban palabras)» and the like (CV1e)."""
    template = texts.reread_one if rereads == 1 else texts.rereads
    note = template.format(count=rereads)
    if missing:
        reason = (
            texts.missing_rereads_all
            if missing == rereads
            else texts.missing_rereads_some
        )
        note += f" ({reason.format(count=missing)})"
    return note


def _similar(written, spoken, settings):
    return _ratio(written, spoken) >= settings.word_similarity


def _ratio(written, spoken):
    if written == spoken:
        return 1.0
    return SequenceMatcher(None, written, spoken).ratio()


def _tokens(text):
    return [
        token for token in (_normalize(word) for word in str(text).split()) if token
    ]


def _normalize(word):
    decomposed = unicodedata.normalize("NFD", str(word).casefold())
    return "".join(
        character
        for character in decomposed
        if character.isalnum() and not unicodedata.combining(character)
    )


def _split_at_pauses(frames, sample_rate, pauses, count, voice_label):
    """The segments of the joined voice and the silence after each one."""
    if len(pauses) != count - 1:
        raise create_operational_error(
            family="AUDIO",
            user_message=(
                f"No se pueden separar los trozos de {voice_label} para "
                "comprobarlos: las pausas no cuadran con el texto."
            ),
            recommended_action=_ACTION,
            operation=_OPERATION,
            technical_metadata={"segments": count, "pauses": len(pauses)},
        )
    total = len(frames) // 2
    pieces = []
    pause_frames = []
    begin = 0
    for pause in pauses:
        start = round(pause.start_seconds * sample_rate)
        end = round(pause.end_seconds * sample_rate)
        pieces.append(frames[begin * 2 : start * 2])
        pause_frames.append(end - start)
        begin = end
    pieces.append(frames[begin * 2 : total * 2])
    return pieces, pause_frames


def _join(path, sample_rate, pieces, pause_frames):
    pauses = []
    written = 0
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        for index, piece in enumerate(pieces):
            output.writeframes(piece)
            written += len(piece) // 2
            if index < len(pause_frames):
                silence = pause_frames[index]
                output.writeframes(bytes(silence * 2))
                pauses.append(
                    TtsPause(
                        start_seconds=written / sample_rate,
                        end_seconds=(written + silence) / sample_rate,
                    )
                )
                written += silence
    return tuple(pauses)


def _read_wav(path):
    with wave.open(str(path), "rb") as source:
        if source.getsampwidth() != 2 or source.getnchannels() != 1:
            raise ValueError("La voz no es un WAV mono de 16 bits.")
        return source.getframerate(), source.readframes(source.getnframes())


def _write_wav(path, sample_rate, frames):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(frames)


def _samples(frames):
    samples = array("h")
    samples.frombytes(frames)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _sound_runs(samples, window, threshold):
    """(start, end) sample positions of consecutive windows over ``threshold``."""
    runs = []
    total = len(samples)
    for start in range(0, total, window):
        piece = samples[start : start + window]
        rms = math.sqrt(sum(value * value for value in piece) / len(piece))
        if rms < threshold:
            continue
        end = min(total, start + window)
        if runs and runs[-1][1] == start:
            runs[-1] = (runs[-1][0], end)
        else:
            runs.append((start, end))
    return runs


def _rms_db(samples):
    if not samples:
        return -120.0
    rms = math.sqrt(sum(value * value for value in samples) / len(samples))
    return 20 * math.log10(rms / _FULL_SCALE) if rms > 0 else -120.0


def _error_metadata(segment, readings, batch):
    metadata = {"segment": segment.index + 1, "readings": readings}
    if batch:
        metadata["phrase"] = segment.text_index + 1
    return metadata


def _unreadable_error(voice_label, segment_label, readings, reason, metadata):
    return create_operational_error(
        family="AUDIO",
        user_message=(
            f"{voice_label[:1].upper()}{voice_label[1:]} no leyó bien el "
            f"{segment_label} en {readings} lecturas ({reason})."
        ),
        recommended_action=_ACTION,
        operation=_OPERATION,
        technical_metadata=metadata,
    )


def _seconds(value):
    return f"{value:.2f}".replace(".", ",")


def _number(value):
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")
