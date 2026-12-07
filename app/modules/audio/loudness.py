"""Bring a voice to a declared loudness without clipping (CV1a).

A voice document may declare ``loudness`` (``integrated_lufs``,
``true_peak_dbtp`` and ``loudness_range_lu``). ``VoiceBuilder`` then passes
the synthesized voice through FFmpeg's ``loudnorm`` in two passes: the first
measures it, the second applies the gain (linear when the peaks allow it,
otherwise with loudnorm's own true-peak limiter), so the voice ends at the
declared level and its true peak never goes over ``true_peak_dbtp``. A voice
without ``loudness`` is published exactly as before.
"""

from dataclasses import dataclass
import json
import math
from pathlib import Path
import subprocess


_LOUDNESS_FIELDS = ("integrated_lufs", "true_peak_dbtp", "loudness_range_lu")
# Ranges FFmpeg's loudnorm accepts for I, TP and LRA.
_RANGES = {
    "integrated_lufs": (-70.0, -5.0),
    "true_peak_dbtp": (-9.0, 0.0),
    "loudness_range_lu": (1.0, 50.0),
}


class LoudnessError(Exception):
    """The voice could not be brought to its loudness (Spanish message)."""


@dataclass(frozen=True)
class LoudnessTarget:
    """The level a voice must end at, declared in its voice document."""

    integrated_lufs: float
    true_peak_dbtp: float
    loudness_range_lu: float

    def __post_init__(self):
        for name in _LOUDNESS_FIELDS:
            value = getattr(self, name)
            low, high = _RANGES[name]
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not low <= value <= high
            ):
                raise ValueError(
                    f"loudness.{name} debe ser un número entre {low:g} y "
                    f"{high:g}; se recibió {value!r}."
                )
            object.__setattr__(self, name, float(value))


@dataclass(frozen=True)
class LoudnessResult:
    """What the two passes measured: before and after."""

    input_lufs: float
    input_true_peak_dbtp: float
    output_lufs: float
    output_true_peak_dbtp: float
    normalization_type: str


def parse_loudness(document, field_names=_LOUDNESS_FIELDS):
    """``LoudnessTarget`` from the ``loudness`` object of a voice document."""
    if not isinstance(document, dict):
        raise ValueError(
            "loudness debe ser un objeto con " + ", ".join(field_names) + "."
        )
    unknown = sorted(str(name) for name in document if name not in field_names)
    if unknown:
        raise ValueError(
            "loudness no admite las claves: "
            + ", ".join(unknown)
            + ". Claves válidas: "
            + ", ".join(field_names)
            + "."
        )
    missing = [name for name in field_names if name not in document]
    if missing:
        raise ValueError("loudness debe declarar " + ", ".join(missing) + ".")
    return LoudnessTarget(**{name: document[name] for name in field_names})


def normalize_loudness(input_path, output_path, target, sample_rate_hz, run=None):
    """Write ``output_path`` (16-bit mono WAV) at ``target``; return the measures."""
    run = run or _run_ffmpeg
    input_path = Path(input_path)
    output_path = Path(output_path)
    base = (
        f"loudnorm=I={target.integrated_lufs:g}"
        f":TP={target.true_peak_dbtp:g}"
        f":LRA={target.loudness_range_lu:g}"
    )
    measured = _last_json(
        run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-i",
                str(input_path),
                "-af",
                f"{base}:print_format=json",
                "-f",
                "null",
                "-",
            ]
        )
    )
    values = {
        name: _measure(measured, name)
        for name in (
            "input_i",
            "input_tp",
            "input_lra",
            "input_thresh",
            "target_offset",
        )
    }
    if not math.isfinite(values["input_i"]):
        raise LoudnessError("la voz no tiene sonido que medir (silencio).")
    second = (
        f"{base}"
        f":measured_I={values['input_i']:g}"
        f":measured_TP={values['input_tp']:g}"
        f":measured_LRA={values['input_lra']:g}"
        f":measured_thresh={values['input_thresh']:g}"
        f":offset={values['target_offset']:g}"
        ":linear=true:print_format=json"
    )
    applied = _last_json(
        run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-y",
                "-i",
                str(input_path),
                "-af",
                second,
                "-ar",
                str(int(sample_rate_hz)),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ]
        )
    )
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise LoudnessError("FFmpeg no creó la voz con el volumen igualado.")
    return LoudnessResult(
        input_lufs=values["input_i"],
        input_true_peak_dbtp=values["input_tp"],
        output_lufs=_measure(applied, "output_i"),
        output_true_peak_dbtp=_measure(applied, "output_tp"),
        normalization_type=str(applied.get("normalization_type", "")),
    )


def _run_ffmpeg(command):
    """FFmpeg's error output (loudnorm prints its JSON there)."""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as error:
        raise LoudnessError(f"no se pudo ejecutar FFmpeg ({error}).") from error
    if result.returncode != 0:
        lines = (result.stderr or "").strip().splitlines()
        detail = lines[-1] if lines else f"salió con {result.returncode}"
        raise LoudnessError(f"FFmpeg no pudo igualar el volumen ({detail}).")
    return result.stderr or ""


def _last_json(text):
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise LoudnessError("FFmpeg no devolvió la medida del volumen.")
    try:
        document = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        raise LoudnessError("FFmpeg no devolvió la medida del volumen.") from error
    if not isinstance(document, dict):
        raise LoudnessError("FFmpeg no devolvió la medida del volumen.")
    return document


def _measure(document, name):
    try:
        return float(document[name])
    except (KeyError, TypeError, ValueError) as error:
        raise LoudnessError(
            f"FFmpeg no devolvió «{name}» al medir el volumen."
        ) from error
