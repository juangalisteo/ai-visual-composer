"""«Mis fotos» (FOTOS): the menu asked in the middle of a video.

When the scenes are known, the video waits for the owner's photos: it shows
the folder, «Mete N fotos …» and «1. Ya están las fotos» (texts:
config/image_source.json), which checks them; while something is wrong it says
what and shows the same menu again. It has no «Volver»: the voice and the
scenes are already made and there is no other source of images to choose.
As in every menu, «0» cancels.
"""

from app.controllers.interaction.terminal import Terminal
from app.modules.images.image_source import load_own_photos
from app.shared.error_context import ErrorContext, ErrorSeverity, ExitKind
from app.shared.operational_error import OperationalError


class OwnPhotosMenus:
    """The waiting menu of «Mis fotos»."""

    def __init__(self, terminal=None, settings_loader=load_own_photos):
        self._terminal = terminal or Terminal()
        self._settings_loader = settings_loader
        self._settings = None

    def wait(self, request, check):
        """The photo of each scene of a ``PhotosRequest``, once they are right.

        ``check()`` gives the ``PhotoCheck`` of the folder each time «Ya están
        las fotos» is chosen.
        """
        settings = self._own_photos()
        while True:
            self._show_request(settings, request)
            self._terminal.select_from_list((True,), self._cancel)
            result = check()
            if result.ready:
                return tuple(result.photos)
            self._terminal.write(f"\n{settings.text('not_ready')}")
            for problem in result.problems:
                self._terminal.write(settings.text("problem_line", problem=problem))

    def _show_request(self, settings, request):
        self._terminal.write(f"\n{settings.text('wait_title')}\n")
        self._terminal.write(settings.text("folder_line", folder=request.folder))
        self._terminal.write(
            settings.text(
                "request_line",
                count=request.count,
                shape=request.shape,
                extensions=settings.text("extensions_label"),
            )
        )
        self._terminal.write(settings.text("scenes_line", file=request.scenes_file))
        self._terminal.write("")
        self._terminal.write(f"1. {settings.text('ready')}")

    def _own_photos(self):
        if self._settings is None:
            self._settings = self._settings_loader()
        return self._settings

    def _cancel(self):
        raise OperationalError(
            ErrorContext(
                family="CANCELLATION",
                severity=ErrorSeverity.RECOVERABLE,
                user_message=self._own_photos().text("cancelled"),
                exit_kind=ExitKind.CANCELLATION,
                operation="Esperar mis fotos",
            )
        )
