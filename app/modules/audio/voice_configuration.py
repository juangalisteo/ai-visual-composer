"""Neutral declarative voice-configuration parsing.

This module validates data already loaded from JSON. It neither selects a
backend nor performs synthesis.
"""

from dataclasses import dataclass
import math
from types import MappingProxyType
from typing import Mapping

from app.modules.audio.loudness import LoudnessTarget, parse_loudness
from app.modules.audio.tts_contracts import (
    ResolvedTtsVoice,
    TtsProsody,
    TtsVoiceConfigurationError,
    require_tts_seed,
)


_VOICE_CONFIGURATION_KIND = "tts_voice"
_PROSODY_FIELDS = (
    "speaking_rate",
    "volume_gain_db",
    "sentence_pause_seconds",
    "paragraph_pause_seconds",
)
_OPTIONAL_PROSODY_FIELDS = frozenset(
    {"sentence_pause_seconds", "paragraph_pause_seconds"}
)
# Measured reading rate of the voice.
_PACING_FIELDS = (
    "letters_per_second",
    "words_per_second",
)
_VOICE_CONFIGURATION_FIELDS = frozenset(
    {
        "kind",
        "voice_id",
        "display_name",
        "backend_key",
        "backend_voice_id",
        "language",
        "prosody",
        "pacing",
        "backend_options",
        "seed",
        "menu_order",
        "loudness",
    }
)


def _positive_number(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} debe ser un número.")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} debe ser un número mayor que cero.")
    return float(value)


@dataclass(frozen=True)
class SpeechPacing:
    """Reading rate measured for one voice and declared in its voice document."""

    letters_per_second: float
    words_per_second: float

    def __post_init__(self):
        object.__setattr__(
            self,
            "letters_per_second",
            _positive_number(self.letters_per_second, "letters_per_second"),
        )
        object.__setattr__(
            self,
            "words_per_second",
            _positive_number(self.words_per_second, "words_per_second"),
        )


@dataclass(frozen=True)
class TtsVoiceConfiguration:
    """One declarative, presentation-separated technical voice document."""

    voice: ResolvedTtsVoice
    display_name: str
    kind: str = _VOICE_CONFIGURATION_KIND
    # None when the document does not declare its reading rate.
    pacing: SpeechPacing | None = None
    # Position in the VOZ menu (presentation only); None goes after the
    # numbered ones.
    menu_order: int | None = None
    # Level the published voice is brought to (CV1a); None publishes it as
    # the backend wrote it.
    loudness: LoudnessTarget | None = None

    def __post_init__(self):
        if self.kind != _VOICE_CONFIGURATION_KIND:
            raise ValueError(f"kind must be {_VOICE_CONFIGURATION_KIND}.")
        if not isinstance(self.voice, ResolvedTtsVoice):
            raise TypeError("voice must be a ResolvedTtsVoice.")
        if self.pacing is not None and not isinstance(self.pacing, SpeechPacing):
            raise TypeError("pacing must be a SpeechPacing or None.")
        if self.loudness is not None and not isinstance(
            self.loudness, LoudnessTarget
        ):
            raise TypeError("loudness must be a LoudnessTarget or None.")
        if not isinstance(self.display_name, str) or not self.display_name.strip():
            raise ValueError("display_name must be text.")
        object.__setattr__(self, "display_name", self.display_name.strip())


def load_tts_voice_configuration(document: Mapping[str, object]) -> TtsVoiceConfiguration:
    """Parse one neutral voice document without consulting its filename or labels."""
    if not isinstance(document, Mapping):
        raise TypeError("voice configuration must be a mapping.")
    _reject_unknown_fields(document)

    prosody_document = _required_mapping(document, "prosody")
    _reject_unknown_prosody_fields(prosody_document)
    backend_options = document.get("backend_options")
    if not isinstance(backend_options, Mapping):
        raise TypeError("backend_options must be a mapping.")

    voice = ResolvedTtsVoice(
        voice_id=_required_text(document, "voice_id"),
        backend_key=_required_text(document, "backend_key"),
        language=_required_text(document, "language"),
        backend_voice_id=_optional_text(document, "backend_voice_id"),
        prosody=TtsProsody(
            speaking_rate=_required_value(prosody_document, "speaking_rate"),
            volume_gain_db=_required_value(prosody_document, "volume_gain_db"),
            **{
                name: prosody_document[name]
                for name in _OPTIONAL_PROSODY_FIELDS
                if name in prosody_document
            },
        ),
        backend_options=backend_options,
        seed=_optional_seed(document),
    )
    return TtsVoiceConfiguration(
        kind=_required_text(document, "kind"),
        voice=voice,
        display_name=_required_text(document, "display_name"),
        pacing=_optional_pacing(document),
        menu_order=_optional_menu_order(document),
        loudness=_optional_loudness(document),
    )


def _optional_loudness(document: Mapping[str, object]) -> LoudnessTarget | None:
    """Parse the optional level of the published voice (Spanish messages)."""
    if "loudness" not in document:
        return None
    loudness = document["loudness"]
    try:
        return parse_loudness(
            dict(loudness) if isinstance(loudness, Mapping) else loudness
        )
    except ValueError as error:
        raise TtsVoiceConfigurationError(str(error)) from error


def _optional_pacing(document: Mapping[str, object]) -> SpeechPacing | None:
    """Parse the optional measured reading rate with Spanish messages."""
    if "pacing" not in document:
        return None
    pacing = document["pacing"]
    if not isinstance(pacing, Mapping):
        raise TtsVoiceConfigurationError(
            "pacing debe ser un objeto con "
            + " y ".join(_PACING_FIELDS)
            + "."
        )
    unknown_fields = sorted(
        str(field_name) for field_name in pacing if field_name not in _PACING_FIELDS
    )
    if unknown_fields:
        raise TtsVoiceConfigurationError(
            "pacing no admite las claves: "
            + ", ".join(unknown_fields)
            + ". Claves válidas: "
            + ", ".join(_PACING_FIELDS)
            + "."
        )
    missing_fields = [name for name in _PACING_FIELDS if name not in pacing]
    if missing_fields:
        raise TtsVoiceConfigurationError(
            "pacing debe declarar " + " y ".join(missing_fields) + "."
        )
    try:
        return SpeechPacing(
            letters_per_second=pacing["letters_per_second"],
            words_per_second=pacing["words_per_second"],
        )
    except (TypeError, ValueError) as error:
        raise TtsVoiceConfigurationError(f"pacing.{error}") from error


def _optional_menu_order(document: Mapping[str, object]) -> int | None:
    """Optional position in the VOZ menu: a whole number from 1."""
    if "menu_order" not in document:
        return None
    value = document["menu_order"]
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise TtsVoiceConfigurationError(
            "menu_order debe ser un número entero mayor que 0 (la posición de "
            f"la voz en el menú VOZ); se recibió {value!r}."
        )
    return value


def _optional_seed(document: Mapping[str, object]) -> int | None:
    """Optional seed; when the key is present it must hold a valid seed."""
    if "seed" not in document:
        return None
    return require_tts_seed(document["seed"])


def _required_mapping(
    document: Mapping[str, object],
    name: str,
) -> Mapping[str, object]:
    value = document.get(name)
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} must be a mapping.")
    return MappingProxyType(dict(value))


def _required_value(document: Mapping[str, object], name: str) -> object:
    if name not in document:
        raise ValueError(f"{name} is required.")
    return document[name]


def _required_text(document: Mapping[str, object], name: str) -> str:
    value = _required_value(document, name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be text.")
    return value.strip()


def _optional_text(document: Mapping[str, object], name: str) -> str | None:
    value = document.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be text or null.")
    if not value.strip():
        raise ValueError(f"{name} must not be empty when present.")
    return value.strip()


def _reject_unknown_prosody_fields(prosody: Mapping[str, object]) -> None:
    unknown_fields = sorted(
        str(field_name)
        for field_name in prosody
        if field_name not in _PROSODY_FIELDS
    )
    if unknown_fields:
        raise TtsVoiceConfigurationError(
            "prosody no admite las claves: "
            + ", ".join(unknown_fields)
            + ". Claves válidas: "
            + ", ".join(_PROSODY_FIELDS)
            + "."
        )


def _reject_unknown_fields(document: Mapping[str, object]) -> None:
    unknown_fields = []
    for field_name in document:
        if not isinstance(field_name, str):
            raise TypeError("voice configuration field names must be text.")
        if field_name not in _VOICE_CONFIGURATION_FIELDS:
            unknown_fields.append(field_name)
    if unknown_fields:
        raise ValueError(
            "unknown tts_voice fields: "
            + ", ".join(sorted(unknown_fields))
        )
