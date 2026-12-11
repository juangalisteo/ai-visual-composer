"""Opciones comunes reutilizables para los flujos de ejecución."""

import json
from pathlib import Path

from app.modules.audio.cloned_voices import (
    ClonedVoiceChoice,
    load_cloned_voice_settings,
)
from app.modules.audio.tts_contracts import TtsVoiceConfigurationError
from app.modules.audio.voice_configuration import load_tts_voice_configuration
from app.modules.images.image_quality import load_image_quality
from app.modules.images.image_source import load_image_source
from app.modules.images.protagonist import load_protagonist
from app.shared.operational_error import create_operational_error


class CommonOptions:
    """Compone opciones generales sobre la primitive de terminal."""

    def __init__(
        self,
        terminal,
        on_cancel,
        voice_configs_path=Path("config/voice_configs"),
        image_quality_loader=load_image_quality,
        protagonist_loader=load_protagonist,
        cloned_voice_loader=load_cloned_voice_settings,
        image_source_loader=load_image_source,
    ):
        self._terminal = terminal
        self._on_cancel = on_cancel
        self._voice_configs_path = voice_configs_path
        self._cloned_voice_loader = cloned_voice_loader
        self._image_quality_loader = image_quality_loader
        self._protagonist_loader = protagonist_loader
        self._image_source_loader = image_source_loader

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
                "No se encontraron configuraciones en "
                "config/voice_configs."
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
            (config, configuration.display_name)
            for config, configuration in entries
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
        with config.open(encoding="utf-8") as voice_config_file:
            document = json.load(voice_config_file)
        try:
            return load_tts_voice_configuration(document)
        except TtsVoiceConfigurationError as error:
            raise create_operational_error(
                family="CONFIG",
                user_message=(
                    "La configuración de la voz no es válida: "
                    f"en «{config.as_posix()}», {error}"
                ),
                recommended_action=f"Corrige «{config.as_posix()}».",
                operation="Elegir la voz",
                resource=config.as_posix(),
            ) from error

    def select_music_category(self, writer=None, selector=None):
        options = ["random", None]
        self._write("\nMÚSICA\n", writer)
        self._write("1. Aleatoria", writer)
        self._write("2. Sin música", writer)
        return self._select(options, selector)

    def select_image_source(self, writer=None, selector=None):
        """The ``ImageSourceOption`` chosen in IMÁGENES (FOTOS).

        Its title, options, order and texts come from
        config/image_source.json («menu»): «Generar con IA» (ComfyUI, as
        always) and «Mis fotos» (the owner's photos). Its «Volver» is the
        selector's, as in every menu.
        """
        settings = self._image_source_loader()
        self._write(f"\n{settings.menu_title}\n", writer)
        for index, option in enumerate(settings.options, start=1):
            self._write(f"{index}. {option.label}", writer)
        return self._select(settings.options, selector)

    def select_image_quality(self, writer=None, selector=None):
        """Technical id of the CALIDAD DE IMAGEN mode, in the config order."""
        modes = self._image_quality_loader().modes
        self._write("\nCALIDAD DE IMAGEN\n", writer)
        for index, mode in enumerate(modes, start=1):
            self._write(f"{index}. {mode.menu_label}", writer)
        return self._select(tuple(mode.mode_id for mode in modes), selector)

    def select_protagonist(self, writer=None, selector=None):
        """The chosen ``ProtagonistMenuOption`` of PROTAGONISTA.

        Its options, their order and their texts come from
        config/protagonist.json («menu»): «Escena según el guion»,
        «Personaje aleatorio» and «Mis personajes», which opens the list of
        saved characters. Its «Volver», as in every menu, is the selector's
        (back_navigation): it shows PROTAGONISTA again. With no saved
        character it says so and PROTAGONISTA is asked again.
        """
        catalog = self._protagonist_loader()
        while True:
            self._write("\nPROTAGONISTA\n", writer)
            for index, option in enumerate(catalog.menu, start=1):
                self._write(f"{index}. {option.label}", writer)
            option = self._select(catalog.menu, selector)
            if not option.opens_characters:
                return option
            character = self._select_character(catalog, writer, selector)
            if character is not None:
                return character

    def _select_character(self, catalog, writer, selector):
        """The saved character chosen; None (none saved) to ask PROTAGONISTA again."""
        menu = catalog.characters_menu
        characters = catalog.character_options()
        if not characters:
            self._write(f"\n{menu.empty_message}", writer)
            return None
        self._write(f"\n{menu.title}\n", writer)
        for index, character in enumerate(characters, start=1):
            self._write(f"{index}. {character.label}", writer)
        return self._select(characters, selector)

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
