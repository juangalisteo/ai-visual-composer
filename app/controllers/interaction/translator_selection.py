"""Menus of TRADUCTOR: the format, the video of its input folder and subtitles."""

from app.modules.translator.final_video import default_subtitle_key
from app.modules.translator.settings import TranslatorSettings
from app.modules.translator.video_input import TranslatorVideoInput
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent


class TranslatorSelection:

    def __init__(
        self,
        terminal,
        on_cancel,
        resource_selection,
        settings=None,
        video_input=None,
    ):
        self._terminal = terminal
        self._on_cancel = on_cancel
        self._resource_selection = resource_selection
        self._settings = settings or TranslatorSettings()
        self._video_input = video_input

    def _write(self, message, writer):
        (writer or self._terminal.write)(message)

    def _select(self, items, selector):
        if selector is not None:
            return selector(items)
        return self._terminal.select_from_list(items, self._on_cancel)

    def select_format(self, writer=None, selector=None):
        """The chosen ``TranslatorFormat`` (its id travels in the request)."""
        formats = self._settings.formats()
        self._write("\nFORMATO\n", writer)
        for index, translator_format in enumerate(formats, start=1):
            self._write(f"{index}. {translator_format.display_name}", writer)
        return self._select(formats, selector)

    def select_subtitles(self, writer=None, selector=None):
        """True to paint Spanish subtitles on the final video (T2)."""
        self._write("\n¿Quieres subtítulos?\n", writer)
        self._write("1. Sí", writer)
        self._write("2. No", writer)
        return self._select((True, False), selector)

    def select_subtitle_profile(
        self,
        translator_format,
        subtitle_selection,
        writer=None,
        selector=None,
        family_label=None,
        presentation_families=None,
    ):
        """The subtitle style: FAMILIA and PERFIL of STUDIO for the format (TRS).

        The same styles as STUDIO's VIDEO + AUDIO | SRT, with the format's
        default (``subtitle_profile`` of ``config/translator.json``) first in
        both menus: «1» and «1» paint what the TRADUCTOR always painted.
        """
        format_id = translator_format.format_id
        default = default_subtitle_key(self._settings, format_id)
        studio_key = OperationalProfileKey(
            ProfileComponent.STUDIO,
            format_id,
            self._settings.output_profiles(format_id).studio_profile_id,
        )
        return subtitle_selection.select_studio_video_audio_srt_subtitle_profile(
            studio_key,
            writer=writer,
            selector=selector,
            family_label=family_label,
            presentation_families=presentation_families,
            first=default,
        )

    def select_video(self, translator_format, writer=None, selector=None):
        """The video of the input folder (by name if there are several), checked."""
        video_input = self._video_input or TranslatorVideoInput(
            self._settings.input_dir()
        )
        videos = video_input.discover()
        video_path = self._resource_selection.select_studio_input_candidate(
            "VIDEO",
            videos,
            direct=len(videos) == 1,
            writer=writer,
            selector=selector,
        )
        return video_input.check(video_path, translator_format)
