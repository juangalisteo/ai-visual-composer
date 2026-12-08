"""Cloned voices (CV1a): one WAV of a person's voice, one voice of the VOZ menu.

``config/cloned_voices.json`` declares:

- ``folder``: the folder of the cloned voices, relative to the project folder
  and inside it (``assets/voces_clonadas``). Each audio file with the declared
  ``audio_extension`` is one voice; its file name without the extension is
  the voice's name, its identity in the run and its name in the menu. A
  missing or empty folder leaves the VOZ menu as it was.
- ``menu_position``: ``first`` (before the voices of ``config/voice_configs``)
  or ``last``; the cloned voices go in the alphabetical order of their names.
- ``menu_label``: how a cloned voice is shown in the menu, the record and the
  summary; ``{name}`` is replaced by its name (``{name} (voz clonada)``).
- ``min_reference_seconds``: the shortest recording accepted as reference.
- ``voice``: the ``tts_voice`` document every cloned voice uses, without
  ``voice_id``, ``display_name`` and ``menu_order`` (each WAV gives them).
  Its backend reads the WAV as ``backend_options.reference.audio_path``.
- ``segment_check``: how every segment is checked with Whisper after it is
  read (CV1c, ``cloned_voice_check.py``): nothing may sound after its last
  word; a sound without words is cut and a repeated ending is read again.

Every key is required: the code never invents a value. If a cloned voice
fails (missing, unreadable or too short recording), the run stops with a
Spanish error; the program never switches to another voice.
"""

from dataclasses import dataclass, fields
import json
import math
import os
from pathlib import Path
from string import Formatter
import subprocess

from app.modules.audio.cloned_voice_check import (
    ClonedSegmentCheck,
    SegmentCheckSettings,
    parse_segment_check,
)
from app.modules.audio.tts_backend_runtime import DEFAULT_TTS_PROJECT_ROOT
from app.modules.audio.tts_contracts import TtsVoiceConfigurationError
from app.modules.audio.voice_configuration import (
    TtsVoiceConfiguration,
    load_tts_voice_configuration,
)
from app.shared.operational_error import create_operational_error


CLONED_VOICES_SETTINGS_PATH = Path("config/cloned_voices.json")
MENU_POSITIONS = ("first", "last")
_NAME_FIELD = "name"
_REQUIRED_KEYS = (
    "folder",
    "audio_extension",
    "menu_position",
    "menu_label",
    "min_reference_seconds",
    "voice",
    "segment_check",
)
# Each WAV gives these: the template of «voice» must not declare them.
_PER_VOICE_FIELDS = ("voice_id", "display_name", "menu_order")
# A cloned voice reads at its own pace and is brought to the level of the
# built-in voices: the template must declare both.
_REQUIRED_VOICE_FIELDS = ("pacing", "loudness")
_REFERENCE_OPTION = "reference"
_OPERATION = "Preparar la voz clonada"
_ACTION_RECORDING = (
    "Pon en «{folder}» una grabación WAV de voz limpia de al menos "
    "{seconds} s (lee su README.md) o elige otra voz en el menú VOZ. El "
    "programa no cambia de voz por su cuenta."
)


@dataclass(frozen=True)
class ClonedVoiceChoice:
    """A cloned voice chosen in the VOZ menu: the name of its WAV file."""

    name: str

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name debe ser el nombre de una voz clonada.")


@dataclass(frozen=True)
class ClonedVoiceConfiguration(TtsVoiceConfiguration):
    """The voice document of a cloned voice and the check of its segments.

    ``VoiceBuilder`` calls ``segment_check.apply`` after the voice is read
    (CV1c); the voices of config/voice_configs have no such check.
    """

    segment_check: ClonedSegmentCheck | None = None


@dataclass(frozen=True)
class ClonedVoice:
    """One recording of the folder: its name and its paths."""

    name: str
    # Relative to the project folder, with «/» (what the backend receives).
    relative_path: str
    path: Path


@dataclass(frozen=True)
class ClonedVoiceSettings:
    """The parsed ``config/cloned_voices.json``."""

    source: Path
    folder: Path
    folder_text: str
    audio_extension: str
    menu_position: str
    menu_label: str
    min_reference_seconds: float
    voice_template: dict
    segment_check: SegmentCheckSettings

    def label(self, name):
        """The name shown in the menu, the record and the summary."""
        return self.menu_label.format(**{_NAME_FIELD: name})

    def discover(self):
        """The cloned voices of the folder, in alphabetical order."""
        if not self.folder.is_dir():
            return ()
        extension = self.audio_extension.casefold()
        voices = []
        for path in self.folder.iterdir():
            if not path.is_file() or path.suffix.casefold() != extension:
                continue
            name = path.name[: -len(path.suffix)]
            if not name.strip():
                continue
            voices.append(
                ClonedVoice(
                    name=name,
                    relative_path=f"{self.folder_text}/{path.name}",
                    path=path,
                )
            )
        return tuple(sorted(voices, key=lambda voice: (voice.name.casefold(), voice.name)))

    def find(self, name):
        """The cloned voice called ``name``; a Spanish error if there is none."""
        for voice in self.discover():
            if voice.name == name:
                return voice
        raise create_operational_error(
            family="AUDIO",
            user_message=(
                f"No se encuentra la voz clonada «{name}»: falta "
                f"«{self.folder_text}/{name}{self.audio_extension}»."
            ),
            recommended_action=_ACTION_RECORDING.format(
                folder=self.folder_text,
                seconds=_seconds(self.min_reference_seconds),
            ),
            operation=_OPERATION,
            resource=f"{self.folder_text}/{name}{self.audio_extension}",
        )

    def configuration(self, name, probe=None):
        """The checked voice document of the cloned voice called ``name``.

        The recording must exist, be readable and last at least
        ``min_reference_seconds``; otherwise a Spanish error says what to do.
        """
        voice = self.find(name)
        check_reference(voice, self, probe=probe)
        document = dict(self.voice_template)
        document["voice_id"] = voice.name
        document["display_name"] = self.label(voice.name)
        options = dict(document["backend_options"])
        options[_REFERENCE_OPTION] = {"audio_path": voice.relative_path}
        document["backend_options"] = options
        try:
            configuration = load_tts_voice_configuration(document)
        except (TtsVoiceConfigurationError, TypeError, ValueError) as error:
            raise _config_error(
                f"En «{_display(self.source)}», «voice» no es válido: {error}",
                "Corrija el documento de voz de «voice».",
                self.source,
                key="voice",
            ) from error
        return ClonedVoiceConfiguration(
            **{
                field.name: getattr(configuration, field.name)
                for field in fields(TtsVoiceConfiguration)
            },
            segment_check=ClonedSegmentCheck(self.segment_check),
        )


def load_cloned_voice_settings(
    path=CLONED_VOICES_SETTINGS_PATH,
    project_root=DEFAULT_TTS_PROJECT_ROOT,
) -> ClonedVoiceSettings:
    """Parse ``config/cloned_voices.json`` (CONFIG error in Spanish)."""
    path = Path(path)
    document = _load(path)
    for key in _REQUIRED_KEYS:
        if key not in document:
            raise _config_error(
                f"«{_display(path)}» no declara «{key}».",
                f"Añada «{key}» al archivo (lea docs/VOICEOVER.md, «Voces "
                "clonadas»).",
                path,
                key=key,
            )
    folder_text, folder = _folder(document["folder"], path, project_root)
    extension = document["audio_extension"]
    if (
        not isinstance(extension, str)
        or len(extension) < 2
        or not extension.startswith(".")
        or any(character in extension[1:] for character in "./\\ ")
    ):
        raise _config_error(
            f"En «{_display(path)}», «audio_extension» debe ser una extensión "
            f"como «.wav»; se recibió {extension!r}.",
            "Escriba en «audio_extension» la extensión de las grabaciones, "
            "por ejemplo «.wav».",
            path,
            key="audio_extension",
        )
    position = document["menu_position"]
    if position not in MENU_POSITIONS:
        raise _config_error(
            f"En «{_display(path)}», «menu_position» debe ser "
            f"{' o '.join(f'«{value}»' for value in MENU_POSITIONS)}; se "
            f"recibió {position!r}.",
            "Escriba «first» para ponerlas antes de las voces de serie o "
            "«last» para ponerlas detrás.",
            path,
            key="menu_position",
        )
    label = document["menu_label"]
    if not _is_label_template(label):
        raise _config_error(
            f"En «{_display(path)}», «menu_label» debe ser un texto con "
            f"«{{{_NAME_FIELD}}}» (el nombre del archivo) y ningún otro "
            f"campo entre llaves; se recibió {label!r}.",
            f"Escriba, por ejemplo, «{{{_NAME_FIELD}}} (voz clonada)».",
            path,
            key="menu_label",
        )
    seconds = document["min_reference_seconds"]
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, (int, float))
        or not math.isfinite(seconds)
        or seconds <= 0
    ):
        raise _config_error(
            f"En «{_display(path)}», «min_reference_seconds» debe ser un "
            f"número de segundos mayor que 0; se recibió {seconds!r}.",
            "Escriba la duración mínima de la grabación, por ejemplo 6.",
            path,
            key="min_reference_seconds",
        )
    template = document["voice"]
    if not isinstance(template, dict):
        raise _config_error(
            f"En «{_display(path)}», «voice» debe ser un documento de voz "
            "(un objeto JSON).",
            "Escriba en «voice» el documento de voz de las voces clonadas.",
            path,
            key="voice",
        )
    declared = [field for field in _PER_VOICE_FIELDS if field in template]
    if declared:
        raise _config_error(
            f"En «{_display(path)}», «voice» no puede declarar "
            f"{', '.join(f'«{field}»' for field in declared)}: los da cada "
            "grabación (su nombre de archivo).",
            f"Quite {', '.join(f'«{field}»' for field in declared)} de «voice».",
            path,
            key="voice",
        )
    missing = [field for field in _REQUIRED_VOICE_FIELDS if field not in template]
    if missing:
        raise _config_error(
            f"En «{_display(path)}», «voice» debe declarar "
            f"{' y '.join(f'«{field}»' for field in missing)}: una voz clonada "
            "lleva su propio ritmo medido y el volumen al que se iguala.",
            f"Añada {' y '.join(f'«{field}»' for field in missing)} a «voice» "
            "(lea docs/VOICEOVER.md, «Voces clonadas»).",
            path,
            key="voice",
        )
    options = template.get("backend_options")
    if isinstance(options, dict) and _REFERENCE_OPTION in options:
        raise _config_error(
            f"En «{_display(path)}», «voice.backend_options» no puede declarar "
            f"«{_REFERENCE_OPTION}»: el programa pone ahí la grabación de "
            "cada voz.",
            f"Quite «{_REFERENCE_OPTION}» de «voice.backend_options».",
            path,
            key="voice",
        )
    try:
        segment_check = parse_segment_check(document["segment_check"])
    except ValueError as error:
        raise _config_error(
            f"En «{_display(path)}», «segment_check» no es válido: {error}",
            "Corrija «segment_check» (lea docs/VOICEOVER.md, «Voces clonadas»).",
            path,
            key="segment_check",
        ) from error
    settings = ClonedVoiceSettings(
        source=path,
        folder=folder,
        folder_text=folder_text,
        audio_extension=extension,
        menu_position=position,
        menu_label=label,
        min_reference_seconds=float(seconds),
        voice_template=template,
        segment_check=segment_check,
    )
    # The template must make a valid voice document on its own.
    _check_template(settings)
    return settings


def check_reference(voice, settings, probe=None):
    """Stop with a Spanish error unless the recording can be used.

    It must exist, have an audio stream that FFprobe can read and last at
    least ``settings.min_reference_seconds``.
    """
    action = _ACTION_RECORDING.format(
        folder=settings.folder_text,
        seconds=_seconds(settings.min_reference_seconds),
    )
    if not voice.path.is_file():
        raise create_operational_error(
            family="AUDIO",
            user_message=(
                f"No se encuentra la grabación de la voz clonada "
                f"«{voice.name}»: «{voice.relative_path}»."
            ),
            recommended_action=action,
            operation=_OPERATION,
            resource=voice.relative_path,
        )
    duration, problem = (probe or probe_audio_duration)(voice.path)
    if duration is None:
        raise create_operational_error(
            family="AUDIO",
            user_message=(
                f"No se puede leer la grabación de la voz clonada "
                f"«{voice.name}» («{voice.relative_path}»): {problem}"
            ),
            recommended_action=action,
            operation=_OPERATION,
            resource=voice.relative_path,
        )
    if duration < settings.min_reference_seconds:
        raise create_operational_error(
            family="AUDIO",
            user_message=(
                f"La grabación de la voz clonada «{voice.name}» "
                f"(«{voice.relative_path}») dura {_seconds(duration)} s y "
                "hace falta al menos "
                f"{_seconds(settings.min_reference_seconds)} s de voz."
            ),
            recommended_action=action,
            operation=_OPERATION,
            resource=voice.relative_path,
            technical_metadata={"duration_seconds": round(duration, 3)},
        )
    return duration


def probe_audio_duration(path):
    """``(seconds, None)`` of the first audio stream, or ``(None, problem)``."""
    command = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=duration:format=duration",
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True)
    except OSError as error:
        return None, f"no se pudo ejecutar FFprobe ({error})."
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        reason = detail[-1] if detail else f"FFprobe salió con {result.returncode}"
        # FFprobe starts the line with the path, already in the message.
        prefix = f"{path}: "
        if reason.startswith(prefix):
            reason = reason[len(prefix):]
        return None, f"no es un audio válido ({reason})."
    try:
        document = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return None, "FFprobe no devolvió información del archivo."
    streams = document.get("streams") or []
    if not streams:
        return None, "no tiene sonido."
    for value in (
        streams[0].get("duration"),
        (document.get("format") or {}).get("duration"),
    ):
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(seconds) and seconds >= 0:
            return seconds, None
    return None, "FFprobe no sabe cuánto dura."


def _check_template(settings):
    document = dict(settings.voice_template)
    document["voice_id"] = "cloned_voice_template_check"
    document["display_name"] = settings.label("")
    options = document.get("backend_options")
    if isinstance(options, dict):
        document["backend_options"] = {
            **options,
            _REFERENCE_OPTION: {"audio_path": f"{settings.folder_text}/x"},
        }
    try:
        load_tts_voice_configuration(document)
    except (TtsVoiceConfigurationError, TypeError, ValueError) as error:
        raise _config_error(
            f"En «{_display(settings.source)}», «voice» no es válido: {error}",
            "Corrija el documento de voz de «voice».",
            settings.source,
            key="voice",
        ) from error


def _is_label_template(label):
    if not isinstance(label, str) or not label.strip():
        return False
    try:
        fields = [
            field for _, field, _, _ in Formatter().parse(label) if field is not None
        ]
    except ValueError:
        return False
    return fields == [_NAME_FIELD]


def _folder(value, path, project_root):
    if not isinstance(value, str) or not value.strip():
        raise _config_error(
            f"En «{_display(path)}», «folder» debe ser una ruta relativa a la "
            f"carpeta del proyecto; se recibió {value!r}.",
            "Escriba en «folder» una ruta como «assets/voces_clonadas».",
            path,
            key="folder",
        )
    declared = Path(value.strip())
    root = Path(os.path.abspath(project_root))
    folder = Path(os.path.normpath(root / declared))
    if declared.is_absolute() or not folder.is_relative_to(root) or folder == root:
        raise _config_error(
            f"En «{_display(path)}», «folder» debe ser una carpeta dentro de la "
            f"carpeta del proyecto; se recibió «{declared.as_posix()}».",
            "Escriba en «folder» una ruta relativa como «assets/voces_clonadas» "
            "(nunca absoluta ni con «..» hacia fuera).",
            path,
            key="folder",
        )
    return folder.relative_to(root).as_posix(), folder


def _load(path):
    if not path.is_file():
        raise _config_error(
            f"Falta el archivo de configuración «{_display(path)}» de las voces "
            "clonadas.",
            "Restaure el archivo en la carpeta config/.",
            path,
        )
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise _config_error(
            f"«{_display(path)}» no es un JSON válido (línea {error.lineno}).",
            "Corrija el JSON del archivo.",
            path,
        ) from error
    if not isinstance(document, dict):
        raise _config_error(
            f"«{_display(path)}» debe ser un objeto JSON.",
            "Escriba el contenido entre llaves { }.",
            path,
        )
    return document


def _seconds(value):
    """Seconds in Spanish style: «6», «3,2»."""
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation="Cargar la configuración de las voces clonadas",
        resource=_display(path),
        technical_metadata=None if key is None else {"key": key},
    )
