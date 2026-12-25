import unittest
from pathlib import Path
from unittest.mock import patch

from app.controllers.run_controller import RunController
from app.core.execution_request import StandardExecutionRequest
from app.shared.error_context import ExitKind
from app.shared.operational_error import OperationalError
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from tests.test_menu_helpers import MenuAnswers
from app.modules.images.image_source import ImageSourceOption
from app.modules.images.protagonist import ProtagonistMenuOption


NO_PROTAGONIST = ProtagonistMenuOption(kind="none", label="No")
GENERATE_WITH_AI = ImageSourceOption(kind="generate", label="Generar con IA")


class RunControllerVisualPipelineTest(unittest.TestCase):

    def test_selects_script_pipeline_from_main_menu(self):
        controller = RunController()

        answers = MenuAnswers("Guion")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_visual_pipeline()

        self.assertEqual(
            "script",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "1. Guion",
            printed
        )
        self.assertIn(
            "2. Studio",
            printed
        )
        self.assertIn(
            "3. Traductor",
            printed
        )
        for removed in ("Imagen", "Video", "Diseño", "4."):
            self.assertNotIn(removed, printed)

    def test_zero_from_menu_raises_controlled_cancellation(self):
        controller = RunController()

        with patch("builtins.input", return_value="0"):
            with self.assertRaises(OperationalError) as caught:
                controller.select_visual_pipeline()

        self.assertEqual("CANCELLATION", caught.exception.context.family)
        self.assertIs(ExitKind.CANCELLATION, caught.exception.context.exit_kind)

    def test_normal_script_selection_still_discovers_and_transports_subtitles(self):
        controller = RunController()
        answers = MenuAnswers(
            "Vertical 9:16",
            "MODO CONCIENCIA",
            "Modo Conciencia | Palabra única",
        )

        with patch("builtins.input", side_effect=answers.input), patch(
            "builtins.print", side_effect=answers.print
        ) as print_mock:
            selected = controller.select_profile()

        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn("subtitle_profile_key", selected)
        self.assertIn("SUBTÍTULOS", printed)
        self.assertIn("FAMILIA", printed)
        self.assertIn("PERFIL", printed)

    def test_profile_selection_uses_the_guion_profiles(self):
        controller = RunController()

        answers = MenuAnswers(
            "Vertical 9:16",
            "MODO CONCIENCIA",
            "Modo Conciencia | Palabra única",
        )
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_profile()

        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            selected["profile_key"].format,
            ("horizontal", "vertical"),
        )
        self.assertEqual(
            Path(
                "config/profiles/guion/vertical/"
                "perfil_guion_vertical.json"
            ),
            selected["path"]
        )
        self.assertIn(
            "FORMATO",
            printed
        )

    def test_existing_modes_keep_internal_identifiers(self):
        cases = (
            ("Proyecto completo", "full"),
            ("Solo audio", "audio"),
            ("Audio + subtítulos", "subtitles"),
            ("Audio + subtítulos + storyboard", "storyboard"),
        )

        for option, expected_mode in cases:
            with self.subTest(
                option=option
            ):
                controller = RunController()
                answers = MenuAnswers(option)

                with patch(
                    "builtins.input",
                    side_effect=answers.input
                ), patch("builtins.print", side_effect=answers.print):
                    self.assertEqual(
                        expected_mode,
                        controller.select_pipeline_mode()
                    )

    def test_the_mode_menu_offers_the_five_modes(self):
        controller = RunController()

        answers = MenuAnswers("Proyecto completo sin subtítulos")
        with patch(
            "builtins.input",
            side_effect=answers.input,
        ), patch(
            "builtins.print",
            side_effect=answers.print,
        ) as print_mock:
            selected = controller.select_pipeline_mode()

        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertEqual("full_without_subtitles", selected)
        self.assertIn("1. Proyecto completo", printed)
        self.assertIn("2. Solo audio", printed)
        self.assertIn("3. Audio + subtítulos", printed)
        self.assertIn("4. Audio + subtítulos + storyboard", printed)
        self.assertIn(
            "5. Proyecto completo sin subtítulos",
            printed,
        )
        self.assertNotIn("Solo guion", printed)

    def test_the_script_entry_goes_to_the_mode_and_builds_the_image_project(self):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.GUION,
            "vertical",
            "guion_vertical",
        )
        subtitle_key = SubtitleProfileKey(
            ProfileComponent.GUION,
            "vertical",
            "dummy_subtitle_profile",
            "test_family",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="script"
                ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="full"
        ) as mode_mock, patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/guion/vertical/estandar/"
                    "perfil_guion_vertical.json"
                ),
                "profile_key": profile_key,
                "subtitle_profile_key": subtitle_key,
            }
        ) as profile_mock, patch.object(
            controller,
            "select_voice_config",
            return_value="masculina"
        ) as voice_mock, patch.object(
            controller,
            "select_music_category",
            return_value="random"
        ) as music_mock, patch.object(
            controller,
            "select_image_source",
            return_value=GENERATE_WITH_AI,
        ), patch.object(
            controller,
            "select_image_quality",
            return_value="rapida"
        ) as quality_mock, patch.object(
            controller,
            "select_protagonist",
            return_value=NO_PROTAGONIST
        ), patch.object(
            controller,
            "select_overlays_mode",
            return_value="on"
        ) as overlays_mock, patch.object(
            controller,
            "select_intro_outro",
            return_value=None
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("script image project", False)) as project_mock:
            request = controller.run()

        self.assertEqual(
            "full",
            request.route.pipeline_mode
        )
        self.assertEqual(
            "script image project",
            request.project_name
        )
        mode_mock.assert_called_once()
        profile_mock.assert_called_once_with()
        project_mock.assert_called_once()
        self.assertIs(subtitle_key, request.subtitle_profile_key)
        voice_mock.assert_called_once()
        music_mock.assert_called_once()
        overlays_mock.assert_called_once()
        intro_outro_mock.assert_called_once()
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)

    def test_run_carries_the_chosen_options(self):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.GUION,
            "horizontal",
            "guion_horizontal",
        )
        subtitle_key = SubtitleProfileKey(
            ProfileComponent.GUION,
            "horizontal",
            "dummy_subtitle_profile",
            "test_family",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="script"
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="full"
        ), patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/guion/horizontal/estandar/"
                    "perfil_guion_horizontal.json"
                ),
                "profile_key": profile_key,
                "subtitle_profile_key": subtitle_key,
            }
        ), patch.object(
            controller,
            "select_voice_config",
            return_value="masculina"
        ), patch.object(
            controller,
            "select_music_category",
            return_value=None
        ), patch.object(
            controller,
            "select_image_source",
            return_value=GENERATE_WITH_AI,
        ), patch.object(
            controller,
            "select_image_quality",
            return_value="rapida"
        ) as quality_mock, patch.object(
            controller,
            "select_protagonist",
            return_value=NO_PROTAGONIST
        ), patch.object(
            controller,
            "select_overlays_mode",
            return_value="on"
        ), patch.object(
            controller,
            "select_intro_outro",
            return_value=None
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("project", False)):
            request = controller.run()

        self.assertEqual(
            "full",
            request.route.pipeline_mode
        )
        self.assertEqual(
            "project",
            request.project_name
        )
        self.assertEqual(
            "on",
            request.route.overlays_mode
        )
        self.assertIsInstance(request.route, StandardExecutionRequest)
        intro_outro_mock.assert_called_once()
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)

    def test_audio_mode_skips_subtitles_but_keeps_voice_and_music(self):
        controller = RunController()

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="script"
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="audio"
        ), patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/guion/horizontal/estandar/"
                    "perfil_guion_horizontal.json"
                )
            }
        ), patch.object(
            controller,
            "select_voice_config",
            return_value="femenina"
        ) as voice_mock, patch.object(
            controller,
            "select_music_category",
            return_value="calm"
        ) as music_mock, patch.object(
            controller,
            "select_image_quality",
            return_value="rapida"
        ) as quality_mock, patch.object(
            controller,
            "select_protagonist",
            return_value=NO_PROTAGONIST
        ), patch.object(
            controller,
            "select_overlays_mode"
        ) as overlays_mock, patch.object(
            controller,
            "select_intro_outro"
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("audio project", False)):
            request = controller.run()

        voice_mock.assert_called_once()
        music_mock.assert_called_once()
        overlays_mock.assert_not_called()
        quality_mock.assert_not_called()
        self.assertIsNone(request.route.image_quality)
        intro_outro_mock.assert_not_called()
        self.assertNotIn("subtitle_config", vars(request))
        self.assertNotIn("subtitle_config", vars(request.route))
        self.assertEqual(
            "femenina",
            request.route.voice_config_id
        )
        self.assertEqual(
            "calm",
            request.route.music_category
        )
        self.assertEqual(
            "off",
            request.route.overlays_mode
        )

    def test_music_menu_only_exposes_disabled_or_random_selection(self):
        controller = RunController()

        answers = MenuAnswers("Aleatoria")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_music_category()

        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertEqual(
            "random",
            selected
        )
        self.assertIn(
            "1. Aleatoria",
            printed
        )
        self.assertIn(
            "2. Sin música",
            printed
        )
        self.assertNotIn(
            "action",
            printed
        )
        self.assertNotIn(
            "ambient",
            printed
        )
        self.assertNotIn(
            "cinematic",
            printed
        )

    def test_music_menu_without_music_returns_none(self):
        controller = RunController()

        answers = MenuAnswers("Sin música")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch("builtins.print", side_effect=answers.print):
            self.assertIsNone(
                controller.select_music_category()
            )

    def test_subtitle_config_is_requested_only_for_modes_that_use_subtitles(self):
        cases = (
            "full",
            "subtitles",
            "storyboard",
        )

        for pipeline_mode in cases:
            with self.subTest(
                pipeline_mode=pipeline_mode
            ):
                controller = RunController()
                profile_key = OperationalProfileKey(
                    ProfileComponent.GUION,
                    "horizontal",
                    "guion_horizontal",
                )
                subtitle_key = SubtitleProfileKey(
                    ProfileComponent.GUION,
                    "horizontal",
                    "dummy_subtitle_profile",
                    "test_family",
                )

                with patch.object(
                    controller,
                    "select_visual_pipeline",
                    return_value="script"
                ), patch.object(
                    controller,
                    "select_pipeline_mode",
                    return_value=pipeline_mode
                ), patch.object(
                    controller,
                    "select_profile",
                    return_value={
                        "path": (
                            "config/profiles/guion/horizontal/estandar/"
                            "perfil_guion_horizontal.json"
                        ),
                        "profile_key": profile_key,
                        "subtitle_profile_key": subtitle_key,
                    }
                ), patch.object(
                    controller,
                    "select_voice_config",
                    return_value="masculina"
                ), patch.object(
                    controller,
                    "select_music_category",
                    return_value=None
                ) as music_mock, patch.object(
                    controller,
                    "select_image_source",
                    return_value=GENERATE_WITH_AI,
                ), patch.object(
                    controller,
                    "select_image_quality",
                    return_value="rapida"
                ) as quality_mock, patch.object(
                    controller,
                    "select_protagonist",
                    return_value=NO_PROTAGONIST
                ), patch.object(
                    controller,
                    "select_overlays_mode",
                    return_value="on"
                ) as overlays_mock, patch.object(
                    controller,
                    "select_intro_outro",
                    return_value=None
                ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("project", False)):
                    request = controller.run()

                self.assertIs(subtitle_key, request.subtitle_profile_key)
                music_mock.assert_called_once()
                if pipeline_mode in {
                    "full",
                }:
                    overlays_mock.assert_called_once()
                    intro_outro_mock.assert_called_once()
                    quality_mock.assert_called_once()
                    self.assertEqual("rapida", request.route.image_quality)
                    self.assertEqual(
                        "on",
                        request.route.overlays_mode
                    )
                else:
                    overlays_mock.assert_not_called()
                    quality_mock.assert_not_called()
                    self.assertIsNone(request.route.image_quality)
                    intro_outro_mock.assert_not_called()
                    self.assertEqual(
                        "off",
                        request.route.overlays_mode
                    )
                self.assertNotIn("subtitle_config", vars(request))
                self.assertNotIn("subtitle_config", vars(request.route))

    def test_full_without_subtitles_skips_subtitle_selection(self):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.GUION,
            "horizontal",
            "guion_horizontal",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="script",
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="full_without_subtitles",
        ), patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/guion/horizontal/estandar/"
                    "perfil_guion_horizontal.json"
                ),
                "profile_key": profile_key,
            },
        ), patch.object(
            controller,
            "select_voice_config",
            return_value="masculina",
        ), patch.object(
            controller,
            "select_music_category",
            return_value=None,
        ), patch.object(
            controller,
            "select_image_source",
            return_value=GENERATE_WITH_AI,
        ), patch.object(
            controller,
            "select_image_quality",
            return_value="rapida"
        ) as quality_mock, patch.object(
            controller,
            "select_protagonist",
            return_value=NO_PROTAGONIST
        ), patch.object(
            controller,
            "select_overlays_mode",
            return_value="on",
        ), patch.object(
            controller,
            "select_intro_outro",
            return_value=None,
        ), patch.object(controller, "ask_project", return_value=("project", False)):
            request = controller.run()

        self.assertNotIn("subtitle_config", vars(request))
        self.assertNotIn("subtitle_config", vars(request.route))
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)

    def test_overlay_menu_returns_on_when_enabled(
        self
    ):
        controller = RunController()

        answers = MenuAnswers("Sí")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_overlays_mode()

        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertEqual(
            "on",
            selected
        )
        self.assertIn(
            "OVERLAYS",
            printed
        )
        self.assertIn(
            "1. Sí",
            printed
        )
        self.assertIn(
            "2. No",
            printed
        )

    def test_overlay_menu_returns_off_when_disabled(
        self
    ):
        controller = RunController()

        answers = MenuAnswers("No")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch("builtins.print", side_effect=answers.print):
            self.assertEqual(
                "off",
                controller.select_overlays_mode()
            )

    def test_overlay_prompt_is_requested_only_for_full_mode(
        self
    ):
        cases = (
            "audio",
            "subtitles",
            "storyboard",
        )

        for pipeline_mode in cases:
            with self.subTest(
                pipeline_mode=pipeline_mode
            ):
                controller = RunController()

                with patch.object(
                    controller,
                    "select_visual_pipeline",
                    return_value="script"
                ), patch.object(
                    controller,
                    "select_pipeline_mode",
                    return_value=pipeline_mode
                ), patch.object(
                    controller,
                    "select_profile",
                    return_value={
                        "path": (
                            "config/profiles/guion/horizontal/estandar/"
                            "perfil_guion_horizontal.json"
                        )
                    }
                ), patch.object(
                    controller,
                    "select_voice_config",
                    return_value="masculina"
                ), patch.object(
                    controller,
                    "select_music_category",
                    return_value=None
                ), patch.object(
                    controller,
                    "select_image_quality",
                    return_value="rapida"
                ) as quality_mock, patch.object(
                    controller,
                    "select_protagonist",
                    return_value=NO_PROTAGONIST
                ), patch.object(
                    controller,
                    "select_overlays_mode"
                ) as overlays_mock, patch.object(
                    controller,
                    "select_intro_outro"
                ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("project", False)):
                    request = controller.run()

                overlays_mock.assert_not_called()
                quality_mock.assert_not_called()
                self.assertIsNone(request.route.image_quality)
                intro_outro_mock.assert_not_called()
                self.assertEqual(
                    "off",
                    request.route.overlays_mode
                )


if __name__ == "__main__":
    unittest.main()
