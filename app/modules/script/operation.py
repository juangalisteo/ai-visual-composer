from app.modules.script.preparation import ScriptPreparationService


class ScriptOperation:

    def __init__(
        self,
        preparation_service=None
    ):
        self.preparation_service = (
            preparation_service
            or ScriptPreparationService()
        )

    def execute(
        self,
        *,
        builders,
        input_script_path,
        output_script_path,
    ):
        return self.preparation_service.prepare(
            builders=builders,
            input_script_path=input_script_path,
            output_script_path=output_script_path,
        )
