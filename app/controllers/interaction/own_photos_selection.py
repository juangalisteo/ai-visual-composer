"""«Mis fotos» (FOTOS): the menus asked in the middle of a video.

When the scenes are known, the video waits for the owner's photos: it shows
the folder, «Mete N fotos …» and «1. Ya están las fotos · 2. Volver»
(texts: config/image_source.json). «Ya están las fotos» checks them; while
something is wrong it says what and shows the same menu again.

«Volver» shows IMÁGENES there, keeping everything done and chosen (decision
of the owner): «Mis fotos» waits again; «Generar con IA» asks CALIDAD DE
IMAGEN and PROTAGONISTA, and the video generates its images as always. The
«Volver» of IMÁGENES goes back to the waiting menu. Every «Volver» is the one
of every menu (back_navigation: ``AnswerReplay`` and ``StepBack``, text of
config/menu_navigation.json): among IMÁGENES, CALIDAD DE IMAGEN, PROTAGONISTA
and «Mis personajes», each one shows again the menu answered just before.
"""

from app.controllers.interaction.back_navigation import (
    AnswerReplay,
    StepBack,
    load_menu_navigation,
)
from app.controllers.interaction.common_options import CommonOptions
from app.controllers.interaction.terminal import Terminal
from app.modules.images.image_source import load_image_source
from app.modules.images.own_photos import GenerateInstead, PhotosReady
from app.shared.error_context import ErrorContext, ErrorSeverity, ExitKind
from app.shared.operational_error import OperationalError


class OwnPhotosMenus:
    """The waiting menu of «Mis fotos» and what «Volver» opens from it."""

    def __init__(
        self,
        terminal=None,
        common_options=None,
        image_source_loader=load_image_source,
        menu_navigation_loader=load_menu_navigation,
    ):
        self._terminal = terminal or Terminal()
        self._common_options = common_options or CommonOptions(
            self._terminal,
            self._cancel,
        )
        self._image_source_loader = image_source_loader
        self._menu_navigation_loader = menu_navigation_loader
        self._settings = None

    def wait(self, request, check):
        """``PhotosReady`` or ``GenerateInstead`` for a ``PhotosRequest``.

        ``check()`` gives the ``PhotoCheck`` of the folder each time «Ya están
        las fotos» is chosen.
        """
        settings = self._own_photos()
        while True:
            self._show_request(settings, request)
            if not self._ready():
                decision = self._image_source_menus()
                if decision is not None:
                    return decision
                continue
            result = check()
            if result.ready:
                return PhotosReady(photos=tuple(result.photos))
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

    def _ready(self):
        """True for «Ya están las fotos»; False for «Volver»."""
        try:
            self._selector(AnswerReplay(), [])((True,))
        except StepBack:
            return False
        return True

    def _image_source_menus(self):
        """IMÁGENES and, to generate, CALIDAD DE IMAGEN and PROTAGONISTA.

        None to wait for the photos again («Mis fotos» or the «Volver» of
        IMÁGENES); otherwise ``GenerateInstead``.
        """
        answers = AnswerReplay()
        while True:
            answers.start()
            given = []
            writer = self._writer(answers)
            selector = self._selector(answers, given)
            try:
                source = self._common_options.select_image_source(
                    writer=writer,
                    selector=selector,
                )
                if source.own_photos:
                    return None
                image_quality = self._common_options.select_image_quality(
                    writer=writer,
                    selector=selector,
                )
                protagonist = self._common_options.select_protagonist(
                    writer=writer,
                    selector=selector,
                )
                return GenerateInstead(
                    image_quality=image_quality,
                    protagonist=protagonist,
                )
            except StepBack:
                if not given:
                    # «Volver» of IMÁGENES: the waiting menu again.
                    return None
                answers.step_back()

    def _selector(self, answers, given):
        """The selector of every menu: «Volver» last, kept answers replayed."""
        back_label = self._menu_navigation_loader().back_label

        def select(items):
            items = tuple(items)

            def ask():
                self._terminal.write(f"{len(items) + 1}. {back_label}")
                index = self._terminal.select_from_list(
                    tuple(range(len(items) + 1)),
                    self._cancel,
                )
                if index == len(items):
                    raise StepBack()
                return index

            index = answers.answer(ask, valid=lambda kept: kept < len(items))
            given.append(index)
            return items[index]

        return select

    def _writer(self, answers):
        """Write but while the kept answers are replayed."""

        def write(message):
            if not answers.replaying:
                self._terminal.write(message)

        return write

    def _own_photos(self):
        if self._settings is None:
            self._settings = self._image_source_loader().own_photos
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
