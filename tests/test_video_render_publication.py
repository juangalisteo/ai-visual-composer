import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app.modules.video.ffmpeg.diagnostics import FFmpegDiagnostics
from app.modules.video.video_build_context import (
    VideoBuildArtifacts,
)
from app.modules.video.video_render_service import VideoRenderService
from app.modules.video.video_validator import VideoValidator
from app.shared.config_manager import ConfigManager
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.profile_resolver import ProfileResolver
from app.shared.operational_error import OperationalError


class VideoRenderPublicationTest(unittest.TestCase):
    def make_config(
        self,
        width=1080,
        height=1920,
    ):
        return SimpleNamespace(
            width=width,
            height=height,
            fps=30,
            pixel_format="yuv420p",
            codec="libx264",
            preset="medium",
            crf=18,
            movflags="+faststart",
            transitions=SimpleNamespace(
                enabled=True,
                duration=0.4,
            ),
            validation=SimpleNamespace(
                max_duration_difference=0.2,
                max_stream_duration_difference=0.25,
            ),
        )

    def test_diagnostics_uses_structured_profile_identity(self):
        profile_key = OperationalProfileKey(
            ProfileComponent.GUION,
            "vertical",
            "guion_vertical",
        )
        environment = {
            "MC_PROFILE_PATH": "C:/arbitrary/profile.json",
        }

        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, environment, clear=True),
        ):
            output_path = Path(directory) / "video" / "final.mp4"
            diagnostics = FFmpegDiagnostics(
                output_path=output_path,
                scene_count=2,
                config_manager=ConfigManager(operational_profile_key=profile_key),
            )
            persisted = json.loads(diagnostics.path.read_text(encoding="utf-8"))

        self.assertEqual(
            {
                "component": "guion",
                "format": "vertical",
                "profile_id": "guion_vertical",
                "path": str(ProfileResolver().resolve_operational(profile_key)),
            },
            persisted["profile"],
        )

    def test_failed_render_keeps_final_path_unpublished(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            final_path = root / "final.mp4"
            render_path = root / "final.rendering.mp4"
            render_path.write_bytes(b"partial")
            context = SimpleNamespace(
                media=SimpleNamespace(output_path=final_path),
                timeline=SimpleNamespace(audio_duration=4.0),
                config=SimpleNamespace(
                    validation=SimpleNamespace(
                        max_duration_difference=0.2,
                        max_stream_duration_difference=0.25,
                    ),
                ),
            )
            artifacts = VideoBuildArtifacts(
                filter_complex="[vout]",
                command=["ffmpeg"],
                render_output_path=render_path,
            )
            diagnostics = FFmpegDiagnostics(
                output_path=final_path,
                scene_count=1,
            )

            with patch("app.modules.video.video_render_service.Runner") as runner_class:
                runner_class.return_value.run.side_effect = (
                    subprocess.CalledProcessError(
                        12,
                        ["ffmpeg"],
                        stderr="allocation failed",
                    )
                )

                with self.assertRaises(OperationalError) as caught:
                    VideoRenderService().render_final(
                        build_context=context,
                        artifacts=artifacts,
                        diagnostics=diagnostics,
                    )

            self.assertEqual("FFMPEG", caught.exception.context.family)
            self.assertEqual(
                str(diagnostics.path), caught.exception.context.diagnostic_reference
            )
            self.assertIsInstance(
                caught.exception.__cause__, subprocess.CalledProcessError
            )

            self.assertFalse(final_path.exists())
            self.assertTrue(render_path.exists())
            self.assertIn(
                '"status": "FAILED"',
                diagnostics.path.read_text(encoding="utf-8"),
            )

    def test_successful_render_promotes_validated_temporary_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            final_path = root / "final.mp4"
            render_path = root / "final.rendering.mp4"
            context = SimpleNamespace(
                media=SimpleNamespace(output_path=final_path),
                timeline=SimpleNamespace(audio_duration=4.0),
                config=SimpleNamespace(
                    validation=SimpleNamespace(
                        max_duration_difference=0.2,
                        max_stream_duration_difference=0.25,
                    ),
                ),
            )
            artifacts = VideoBuildArtifacts(
                filter_complex="[vout]",
                command=["ffmpeg"],
                render_output_path=render_path,
            )
            diagnostics = FFmpegDiagnostics(
                output_path=final_path,
                scene_count=1,
            )

            def render_file(command):
                render_path.write_bytes(b"valid")
                return SimpleNamespace(stderr="")

            with (
                patch.object(
                    VideoRenderService,
                    "run",
                    side_effect=render_file,
                ),
                patch.object(
                    VideoRenderService,
                    "validate",
                ) as validate,
            ):
                VideoRenderService().render_final(
                    build_context=context,
                    artifacts=artifacts,
                    diagnostics=diagnostics,
                )

            validate.assert_called_once_with(
                build_context=context,
                output_path=render_path,
            )
            self.assertTrue(final_path.exists())
            self.assertFalse(render_path.exists())

    def test_failed_duration_validation_keeps_final_path_unpublished(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            final_path = root / "final.mp4"
            render_path = root / "final.rendering.mp4"
            context = SimpleNamespace(
                media=SimpleNamespace(output_path=final_path),
                timeline=SimpleNamespace(audio_duration=4.0),
                config=SimpleNamespace(
                    validation=SimpleNamespace(
                        max_duration_difference=0.2,
                        max_stream_duration_difference=0.25,
                    ),
                ),
            )
            artifacts = VideoBuildArtifacts(
                filter_complex="[vout]",
                command=["ffmpeg"],
                render_output_path=render_path,
            )
            diagnostics = FFmpegDiagnostics(
                output_path=final_path,
                scene_count=1,
            )

            def render_file(command):
                render_path.write_bytes(b"wrong-duration")
                return SimpleNamespace(stderr="")

            with (
                patch.object(
                    VideoRenderService,
                    "run",
                    side_effect=render_file,
                ),
                patch.object(
                    VideoRenderService,
                    "validate",
                    side_effect=RuntimeError("wrong duration"),
                ),
                self.assertRaisesRegex(RuntimeError, "wrong duration"),
            ):
                VideoRenderService().render_final(
                    build_context=context,
                    artifacts=artifacts,
                    diagnostics=diagnostics,
                )

            self.assertFalse(final_path.exists())
            self.assertTrue(render_path.exists())

    def test_duration_outside_tolerance_is_not_valid(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "video.mp4"
            output_path.write_bytes(b"video")

            with (
                patch(
                    "app.modules.video.video_validator.MediaProbe.get_duration",
                    return_value=3.0,
                ),
                self.assertRaises(OperationalError) as caught,
            ):
                VideoValidator().validate(
                    output_path=output_path,
                    expected_duration=4.0,
                    max_duration_difference=0.2,
                    max_stream_duration_difference=0.25,
                )

        self.assertEqual("VALIDATION", caught.exception.context.family)
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)


if __name__ == "__main__":
    unittest.main()
