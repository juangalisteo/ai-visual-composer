"""Selección de configuraciones y perfiles de subtítulos independiente.

A format with a single subtitle style asks neither FAMILIA nor PERFIL: the
style is taken and one line says which (``single_subtitle_style`` of
``config/menu_navigation.json``). With two or more, both menus are shown.
"""

from app.controllers.interaction import labels
from app.controllers.interaction.back_navigation import load_menu_navigation
from app.modules.studio import StudioInputMode
from app.shared.profile_identity import ProfileComponent
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver


class SubtitleSelection:
    """Compone la selección declarativa de subtítulos sobre un resolver."""

    def __init__(
        self,
        subtitle_profile_resolver,
        terminal,
        on_cancel,
        menu_navigation_loader=load_menu_navigation,
    ):
        self._subtitle_profile_resolver = subtitle_profile_resolver
        self._terminal = terminal
        self._on_cancel = on_cancel
        self._menu_navigation_loader = menu_navigation_loader

    def _write(self, message, writer):
        (writer or self._terminal.write)(message)

    def _select(self, items, selector):
        if selector is not None:
            return selector(items)
        return self._terminal.select_from_list(items, self._on_cancel)

    def _families(self, component, profile_format, presentation_families):
        """Families in menu order: today's order, moved by their menu_order."""
        families = presentation_families(
            self._subtitle_profile_resolver.discover_families(
                component, profile_format
            ),
        )
        return SubtitleProfileResolver.menu_ordered(
            families,
            [
                self._subtitle_profile_resolver.family_menu_order(
                    component,
                    profile_format,
                    family,
                )
                for family in families
            ],
        )

    def _only_style(self, component, profile_format, families, writer):
        """The key of the format's only style, already announced, or None."""
        if len(families) != 1:
            return None
        descriptors = self._subtitle_profile_resolver.discover_profiles_for_family(
            component,
            profile_format,
            families[0],
        )
        if len(descriptors) != 1:
            return None
        line = self._menu_navigation_loader().single_subtitle_style_line(
            descriptors[0].display_name
        )
        self._write(f"\n{line}", writer)
        return descriptors[0].key

    def select_profile_subtitle_profile(
        self,
        component,
        profile_format,
        writer=None,
        selector=None,
        family_label=None,
        presentation_families=None,
    ):
        family_label = family_label or labels.family_label
        presentation_families = presentation_families or labels.presentation_families
        families = self._families(
            component,
            profile_format,
            presentation_families,
        )
        if not families:
            raise FileNotFoundError(
                f"No hay familias de subtítulos para el formato {profile_format}."
            )
        only_style = self._only_style(component, profile_format, families, writer)
        if only_style is not None:
            return only_style
        self._write("\nSUBTÍTULOS\n", writer)
        self._write("FAMILIA\n", writer)
        for index, family in enumerate(families, start=1):
            self._write(f"{index}. {family_label(family)}", writer)
        family = self._select(families, selector)
        profiles = self._subtitle_profile_resolver.discover_profiles_for_family(
            component,
            profile_format,
            family,
        )
        self._write("\nPERFIL\n", writer)
        for index, descriptor in enumerate(profiles, start=1):
            self._write(f"{index}. {descriptor.display_name}", writer)
        return self._select(profiles, selector).key

    def select_studio_subtitle_profile(
        self,
        input_mode,
        profile_format=None,
        writer=None,
        selector=None,
        label=None,
        family_label=None,
        presentation_families=None,
        order=None,
    ):
        component = ProfileComponent.STUDIO
        label = label or labels.label
        family_label = family_label or labels.family_label
        presentation_families = presentation_families or labels.presentation_families
        if profile_format is None:
            self._write("\nFORMATO\n", writer)
            profile_formats = tuple(
                (order or sorted)(
                    self._subtitle_profile_resolver.discover_formats(component),
                )
            )
            if not profile_formats:
                raise FileNotFoundError(
                    "No hay perfiles de subtítulos STUDIO disponibles."
                )
            for index, candidate in enumerate(profile_formats, start=1):
                self._write(f"{index}. {label(candidate)}", writer)
            profile_format = self._select(profile_formats, selector)

        subtitle_original = input_mode == StudioInputMode.SRT_VIDEO.value
        families = self._families(
            component,
            profile_format,
            presentation_families,
        )
        only_style = self._only_style(component, profile_format, families, writer)
        if only_style is not None:
            return only_style, subtitle_original
        self._write("\nSUBTÍTULOS\n", writer)
        self._write("FAMILIA\n", writer)
        for index, family in enumerate(families, start=1):
            self._write(f"{index}. {family_label(family)}", writer)
        family = self._select(families, selector)
        descriptors = self._subtitle_profile_resolver.discover_profiles_for_family(
            component,
            profile_format,
            family,
        )
        selections = list(descriptors)
        self._write("\nPERFIL\n", writer)
        for index, selection in enumerate(selections, start=1):
            self._write(f"{index}. {selection.display_name}", writer)
        selection = self._select(tuple(selections), selector)
        return selection.key, subtitle_original

    def select_studio_video_audio_srt_subtitle_profile(
        self,
        profile_key,
        writer=None,
        selector=None,
        family_label=None,
        presentation_families=None,
        first=None,
    ):
        """The subtitle profile chosen in FAMILIA and PERFIL of the format.

        ``first`` (a ``SubtitleProfileKey``, the TRADUCTOR's default) puts
        its family first in FAMILIA and its profile first in PERFIL; the
        others keep their order. Without it, the menus of STUDIO as always.
        """
        component = ProfileComponent.STUDIO
        profile_format = profile_key.format
        family_label = family_label or labels.family_label
        presentation_families = presentation_families or labels.presentation_families
        families = self._families(
            component,
            profile_format,
            presentation_families,
        )
        only_style = self._only_style(component, profile_format, families, writer)
        if only_style is not None:
            return only_style
        self._write("\nFAMILIA\n", writer)
        if first is not None:
            families = _first_where(families, lambda item: item == first.family)
        if not families:
            raise FileNotFoundError(
                "No hay familias de subtítulos STUDIO para el formato "
                f"{profile_format}."
            )
        for index, family in enumerate(families, start=1):
            self._write(f"{index}. {family_label(family)}", writer)
        family = self._select(families, selector)
        descriptors = self._subtitle_profile_resolver.discover_profiles_for_family(
            component,
            profile_format,
            family,
        )
        if not descriptors:
            raise FileNotFoundError(
                f"No hay perfiles de subtítulos STUDIO para la familia {family}."
            )
        if first is not None:
            descriptors = _first_where(descriptors, lambda item: item.key == first)
        self._write("\nPERFIL\n", writer)
        for index, descriptor in enumerate(descriptors, start=1):
            self._write(f"{index}. {descriptor.display_name}", writer)
        return self._select(descriptors, selector).key


def _first_where(items, wanted):
    """``items`` with the ones ``wanted`` accepts first, each group in its order."""
    items = tuple(items)
    return tuple(item for item in items if wanted(item)) + tuple(
        item for item in items if not wanted(item)
    )
