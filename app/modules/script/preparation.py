from pathlib import Path
import re

from app.modules.script.models import PreparedScript
from app.shared.operational_error import create_operational_error
from app.shared.progress_logger import ProgressLogger


def _script_input_error(
    *,
    family,
    user_message,
    recommended_action
):
    """User input error: the input file is missing or empty."""
    return create_operational_error(
        family=family,
        user_message=user_message,
        recommended_action=recommended_action,
        operation="Preparar el guion"
    )


class ScriptPreparationService:

    def prepare(
        self,
        *,
        builders,
        input_script_path,
        output_script_path,
    ) -> PreparedScript:
        """The owner's script (``input_script_path``), saved in the project."""
        input_script_path = Path(
            input_script_path
        )
        output_script_path = Path(
            output_script_path
        )

        should_prepare_script = builders.get(
            "script",
            True
        )

        if should_prepare_script:
            prepared_script = self._prepare_manual(
                input_script_path=input_script_path,
                output_script_path=output_script_path
            )
        else:
            prepared_script = self._prepare_existing(
                output_script_path
            )

        if should_prepare_script:
            self._persist(
                prepared_script
            )

        return prepared_script

    def _prepare_manual(
        self,
        *,
        input_script_path,
        output_script_path
    ) -> PreparedScript:
        manual_script = ""

        if input_script_path.exists():
            manual_script = input_script_path.read_text(
                encoding="utf-8"
            ).strip()

        if manual_script:
            ProgressLogger.info(
                "Usando guion manual."
            )

            return self._build_prepared_script(
                text=str(
                    manual_script
                ).strip(),
                source="manual",
                path=output_script_path
            )

        if input_script_path.exists():
            raise _script_input_error(
                family="VALIDATION",
                user_message=(
                    f"El archivo {input_script_path.as_posix()} "
                    "está vacío."
                ),
                recommended_action=(
                    "Escribe el guion en "
                    f"{input_script_path.as_posix()} "
                    "y vuelve a intentarlo."
                )
            )

        raise _script_input_error(
            family="FILESYSTEM",
            user_message=(
                f"No existe {input_script_path.as_posix()}."
            ),
            recommended_action=(
                f"Crea {input_script_path.as_posix()} "
                "con el guion y vuelve a intentarlo."
            )
        )

    def _prepare_existing(
        self,
        output_script_path
    ) -> PreparedScript:
        if not output_script_path.exists():
            raise FileNotFoundError(
                "El paso del guion está desactivado "
                "y no existe el guion esperado: "
                f"{output_script_path}"
            )

        script = output_script_path.read_text(
            encoding="utf-8"
        ).strip()

        if not script:
            raise ValueError(
                "El paso del guion está desactivado "
                "y el guion existente está vacío: "
                f"{output_script_path}"
            )

        ProgressLogger.info(
            "Usando guion existente."
        )

        return self._build_prepared_script(
            text=script,
            source="existing",
            path=output_script_path
        )

    def _build_prepared_script(
        self,
        *,
        text,
        source,
        path,
    ) -> PreparedScript:
        script = str(
            text
        ).strip()

        return PreparedScript(
            text=script,
            source=source,
            path=Path(
                path
            ),
            word_count=count_script_words(
                script
            ),
        )

    def _persist(
        self,
        prepared_script
    ):
        prepared_script.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        prepared_script.path.write_text(
            prepared_script.text,
            encoding="utf-8"
        )


def count_script_words(
    text: str
) -> int:
    return len(
        re.findall(
            r"\b[\wÁÉÍÓÚÜÑáéíóúüñ]+\b",
            text,
        )
    )
