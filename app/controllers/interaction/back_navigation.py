"""«Volver» (VOLVER): one step back from any menu but the main one.

Every numbered menu shown by ``RunController`` adds «Volver» as its last
option (its text: ``back_label`` of ``config/menu_navigation.json``). The main
menu has none, nor the confirmation of «Eliminar output», which already goes
back with «No».

Going back works the same in every menu, with no menu knowing its previous
step: ``RunController`` keeps the answers given since the main menu and, on
«Volver», goes through the menus again from the start, answering each one by
itself with the kept answers and printing nothing, all but the last one. So the
menu shown again is the one answered just before, with everything chosen
before it; from the first step of a component it is the main menu.
"""

from collections import deque
from dataclasses import dataclass
import json
from pathlib import Path

from app.shared.operational_error import create_operational_error

MENU_NAVIGATION_SETTINGS_PATH = Path("config/menu_navigation.json")
_OPERATION = "Leer los textos de los menús"
STYLE_MARK = "{style}"


class StepBack(Exception):
    """The user chose «Volver»: show again the menu answered before."""


@dataclass(frozen=True)
class MenuNavigationSettings:
    """Texts shared by every menu."""

    back_label: str
    # What is shown instead of FAMILIA and PERFIL when a format has only one
    # subtitle style; STYLE_MARK is where its name goes.
    single_subtitle_style: str

    def single_subtitle_style_line(self, display_name):
        return self.single_subtitle_style.replace(STYLE_MARK, display_name)


class AnswerReplay:
    """Answers of the menus since the main menu, to go one step back.

    ``answer`` gives the kept answer while there is one to replay and
    otherwise asks; either way it keeps it. ``step_back`` forgets the last
    one, and ``start`` begins a new pass that replays every answer kept.
    """

    def __init__(self):
        self._kept = []
        self._pending = deque()
        self._answers = []

    @property
    def replaying(self):
        """True while kept answers remain: nothing is printed then."""
        return bool(self._pending)

    def start(self):
        self._pending = deque(self._kept)
        self._answers = []

    def answer(self, ask, valid=None):
        """The kept answer (if ``valid`` accepts it) or the one ``ask`` gives."""
        if self._pending:
            value = self._pending.popleft()
            if valid is None or valid(value):
                self._answers.append(value)
                return value
            # The menu changed (a file is gone): ask from here on.
            self._pending.clear()
        value = ask()
        self._answers.append(value)
        return value

    def step_back(self):
        """Keep every answer but the last: its menu is shown again."""
        self._kept = self._answers[:-1]


def load_menu_navigation(path=MENU_NAVIGATION_SETTINGS_PATH):
    """The texts declared in ``config/menu_navigation.json``."""
    path = Path(path)
    if not path.is_file():
        raise _config_error(
            f"Falta el archivo de configuración «{_display(path)}».",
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
    back_label = _text(document, "back_label", path, example="Volver")
    example = f"Subtítulos: {STYLE_MARK}"
    single_style = _text(document, "single_subtitle_style", path, example=example)
    if STYLE_MARK not in single_style:
        raise _config_error(
            f"En «{_display(path)}», «single_subtitle_style» debe llevar "
            f"«{STYLE_MARK}», que es donde va el nombre del estilo.",
            f"Escriba, por ejemplo, «{example}».",
            path,
            key="single_subtitle_style",
        )
    return MenuNavigationSettings(
        back_label=back_label,
        single_subtitle_style=single_style,
    )


def _text(document, key, path, *, example):
    if key not in document:
        raise _config_error(
            f"«{_display(path)}» no declara «{key}».",
            f"Añada «{key}» al archivo, por ejemplo «{example}».",
            path,
            key=key,
        )
    value = document[key]
    if not isinstance(value, str) or not value.strip():
        raise _config_error(
            f"En «{_display(path)}», «{key}» debe ser un texto no vacío.",
            f"Escriba el texto de «{key}», por ejemplo «{example}».",
            path,
            key=key,
        )
    return value.strip()


def _display(path):
    return Path(path).as_posix()


def _config_error(user_message, recommended_action, path, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=user_message,
        recommended_action=recommended_action,
        operation=_OPERATION,
        resource=_display(path),
        technical_metadata=({"key": key} if key is not None else None),
    )
