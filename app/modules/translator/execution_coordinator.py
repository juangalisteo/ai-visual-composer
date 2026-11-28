"""One TRADUCTOR run, from the checked video to its files in output/."""

from dataclasses import dataclass

from app.modules.translator.video_input import TranslatorVideo


@dataclass(frozen=True)
class TranslatorResult:
    video: TranslatorVideo


class TranslatorExecutionCoordinator:

    def run(self, *, route, project):
        project.base_path.mkdir(parents=True, exist_ok=True)
        return TranslatorResult(video=route.video)
