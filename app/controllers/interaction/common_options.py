"""Opciones comunes reutilizables para los flujos de ejecución."""

import json
from pathlib import Path

from app.modules.audio.cloned_voices import (
    ClonedVoiceChoice,
    load_cloned_voice_settings,
)
from app.modules.audio.voice_configuration import load_tts_voice_configuration
from app.shared.operational_error import create_operational_error


class CommonOptions:
    """Compone opciones generales sobre la primitive de terminal."""

    def __init__(
        self,
        terminal,
        on_cancel,
        voice_configs_path=Path("config/voice_configs"),
        cloned_voice_loader=load_cloned_voice_settings,
    ):
        self._terminal = terminal
        self._on_cancel = on_cancel
        self._voice_configs_path = voice_configs_path
        self._cloned_voice_loader = cloned_voice_loader

    def _write(self, message, writer):
        (writer or self._terminal.write)(message)

    def _select(self, items, selector):
        if selector is not None:
            return selector(items)
        return self._terminal.select_from_list(items, self._on_cancel)

    def select_voice_config(self, writer=None, selector=None):
        """The voice chosen in VOZ.

        A voice of config/voice_configs gives its technical id (the file
        name); a cloned voice (CV1a), a ``ClonedVoiceChoice`` with the name
        of its recording. The cloned voices go first or last
        (config/cloned_voices.json, «menu_position») in alphabetical order;
        with none, the menu is the one of always.
        """
        configs = sorted(self._voice_configs_path.glob("*.json"))
        if not configs:
            raise FileNotFoundError(
                "No se encontraron configuraciones en config/voice_configs."
            )

        # Declared menu_order first (presentation only); the rest after, in
        # file-name order. sorted() is stable, so ties keep file-name order.
        entries = sorted(
            ((config, self._voice_configuration(config)) for config in configs),
            key=lambda entry: (
                entry[1].menu_order is None,
                entry[1].menu_order or 0,
            ),
        )
        options = tuple(
            (config, configuration.display_name) for config, configuration in entries
        )
        settings = self._cloned_voice_loader()
        cloned = tuple(
            (ClonedVoiceChoice(voice.name), settings.label(voice.name))
            for voice in settings.discover()
        )
        options = (
            cloned + options if settings.menu_position == "first" else options + cloned
        )
        self._write("\nVOZ\n", writer)
        for index, (_, display_name) in enumerate(options, start=1):
            self._write(f"{index}. {display_name}", writer)
        choice = self._select(tuple(choice for choice, _ in options), selector)
        return choice.stem if isinstance(choice, Path) else choice

    @staticmethod
    def _voice_configuration(config: Path):
        """Read presentation data from the canonical neutral voice document."""
        resource = config.as_posix()
        try:
            with config.open(encoding="utf-8") as voice_config_file:
                document = json.load(voice_config_file)
        except (OSError, UnicodeDecodeError) as error:
            raise create_operational_error(
                family="CONFIG",
                user_message=(
                    f"No se pudo leer la configuración de la voz «{resource}»: "
                    f"{error}"
                ),
                recommended_action=f"Revisa el archivo «{resource}».",
                operation="Elegir la voz",
                resource=resource,
            ) from error
        except json.JSONDecodeError as error:
            raise create_operational_error(
                family="CONFIG",
                user_message=(
                    f"«{resource}» no es un JSON válido (línea {error.lineno})."
                ),
                recommended_action=f"Corrige el JSON de «{resource}».",
                operation="Elegir la voz",
                resource=resource,
            ) from error
        try:
            return load_tts_voice_configuration(document)
        except (TypeError, ValueError) as error:
            raise create_operational_error(
                family="CONFIG",
                user_message=(
                    "La configuración de la voz no es válida: "
                    f"en «{resource}», {error}"
                ),
                recommended_action=f"Corrige «{resource}».",
                operation="Elegir la voz",
                resource=resource,
            ) from error

    def select_music_category(self, writer=None, selector=None):
        options = ["random", None]
        self._write("\nMÚSICA\n", writer)
        self._write("1. Aleatoria", writer)
        self._write("2. Sin música", writer)
        return self._select(options, selector)

    def select_overlays_mode(self, writer=None, selector=None):
        options = ["on", "off"]
        self._write("\nOVERLAYS\n", writer)
        self._write("1. Sí", writer)
        self._write("2. No", writer)
        return self._select(options, selector)

    def ask_project_name(self, writer=None):
        self._write("\nPROYECTO\n", writer)
        while True:
            name = self._terminal.read("Nombre: ").strip()
            if name == "0":
                self._on_cancel()
            if name:
                return name
            self._write("\nOpción no válida.", writer)
