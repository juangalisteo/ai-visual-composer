import unittest
from pathlib import Path
from unittest.mock import patch

from app.controllers.run_controller import RunController
from app.core.execution_request import (
    DesignExecutionRequest,
    StandardExecutionRequest,
)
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

    def test_selects_image_pipeline(self):
        controller = RunController()

        answers = MenuAnswers("Imagen")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch("builtins.print", side_effect=answers.print):
            self.assertEqual(
                "image",
                controller.select_visual_pipeline()
            )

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
            "2. Imagen",
            printed
        )
        self.assertIn(
            "3. Video",
            printed
        )

    def test_selects_video_pipeline_from_main_menu(self):
        controller = RunController()

        answers = MenuAnswers("Video")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_visual_pipeline()

        self.assertEqual(
            "video",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "Video",
            printed
        )
        self.assertNotIn(
            "No disponible.",
            printed
        )

    def test_script_destination_video_is_visible_and_selectable(self):
        controller = RunController()

        answers = MenuAnswers("Video")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_script_destination()

        self.assertEqual(
            "video",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "DESTINO",
            printed
        )
        self.assertIn(
            "1. Imagen",
            printed
        )
        self.assertIn(
            "2. Video",
            printed
        )
        self.assertIn(
            "3. Dise",
            printed
        )
        self.assertNotIn(
            "No disponible.",
            printed
        )

    def test_script_destination_design_is_visible_and_selectable(self):
        controller = RunController()

        answers = MenuAnswers("Diseño")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_script_destination()

        self.assertEqual(
            "design",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "DESTINO",
            printed
        )
        self.assertIn(
            "1. Imagen",
            printed
        )
        self.assertIn(
            "2. Video",
            printed
        )
        self.assertIn(
            "3. Dise",
            printed
        )

    def test_design_target_image_is_visible_and_selectable(self):
        controller = RunController()

        answers = MenuAnswers("Imagen")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_design_target()

        self.assertEqual(
            "image",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "DISE",
            printed
        )
        self.assertNotIn("\\nDISE", printed)
        self.assertIn(
            "1. Imagen",
            printed
        )
        self.assertIn(
            "2. Video",
            printed
        )

    def test_design_target_video_is_visible_and_selectable(self):
        controller = RunController()

        answers = MenuAnswers("Video")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_design_target()

        self.assertEqual(
            "video",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "2. Video",
            printed
        )
        self.assertNotIn(
            "No disponible.",
            printed
        )

    def test_design_target_unavailable_returns_to_its_menu(self):
        controller = RunController()

        with patch.object(
            controller,
            "_select_from_list",
            side_effect=(
                {"name": "Imagen", "pipeline": "image", "available": False},
                {"name": "Video", "pipeline": "video"},
            ),
        ), patch.object(controller, "_print") as print_mock:
            selected = controller.select_design_target()

        self.assertEqual("video", selected)
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn("No disponible.", printed)
        self.assertEqual(2, printed.count("DISE"))

    def test_zero_from_menu_raises_controlled_cancellation(self):
        controller = RunController()

        with patch("builtins.input", return_value="0"):
            with self.assertRaises(OperationalError) as caught:
                controller.select_visual_pipeline()

        self.assertEqual("CANCELLATION", caught.exception.context.family)
        self.assertIs(ExitKind.CANCELLATION, caught.exception.context.exit_kind)

    def test_design_profile_selection_uses_target_component_identity(self):
        controller = RunController()
        cases = (
            (
                "design_image",
                ProfileComponent.IMAGEN,
                "vertical",
                ("Vertical 9:16",),
            ),
            (
                "design_image",
                ProfileComponent.IMAGEN,
                "horizontal",
                ("Horizontal 16:9",),
            ),
            (
                "design_video",
                ProfileComponent.VIDEO,
                "vertical",
                ("Vertical 9:16",),
            ),
            (
                "design_video",
                ProfileComponent.VIDEO,
                "horizontal",
                ("Horizontal 16:9",),
            ),
        )

        for scope, component, profile_format, selections in cases:
            answers = MenuAnswers(*selections)
            with self.subTest(scope=scope, profile_format=profile_format):
                with patch.object(
                    controller.subtitle_profile_resolver,
                    "discover_families",
                    side_effect=AssertionError(
                        "Diseño no debe descubrir subtítulos."
                    ),
                ), patch("builtins.input", side_effect=answers.input), patch(
                    "builtins.print", side_effect=answers.print
                ) as print_mock:
                    selected = controller.select_profile(
                        scope
                    )

                profile_key = OperationalProfileKey(
                    component,
                    profile_format,
                    f"{component.value}_{profile_format}",
                )
                printed = "\n".join(
                    str(call.args[0])
                    for call in print_mock.call_args_list
                    if call.args
                )
                self.assertEqual(
                    profile_key,
                    selected["profile_key"]
                )
                self.assertEqual(
                    controller.profile_resolver.resolve_operational(
                        profile_key
                    ),
                    selected["path"]
                )
                self.assertNotIn("subtitle_profile_key", selected)
                self.assertNotIn("SUBTÍTULOS", printed)
                self.assertNotIn("FAMILIA", printed)
                self.assertNotIn("PERFIL", printed)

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
            selected = controller.select_profile("script")

        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn("subtitle_profile_key", selected)
        self.assertIn("SUBTÍTULOS", printed)
        self.assertIn("FAMILIA", printed)
        self.assertIn("PERFIL", printed)

    def test_image_modes_exclude_legacy_script_mode(self):
        controller = RunController()

        answers = MenuAnswers("Proyecto completo")
        with patch(
            "builtins.input",
            side_effect=answers.input
        ), patch(
            "builtins.print",
            side_effect=answers.print
        ) as print_mock:
            selected = controller.select_pipeline_mode()

        self.assertEqual(
            "full",
            selected
        )
        printed = "\n".join(
            str(call.args[0])
            for call in print_mock.call_args_list
            if call.args
        )
        self.assertIn(
            "1. Proyecto completo",
            printed
        )
        self.assertIn(
            "2. Solo audio",
            printed
        )
        self.assertIn(
            "3. Audio + subtítulos",
            printed
        )
        self.assertIn(
            "4. Audio + subtítulos + storyboard",
            printed
        )
        self.assertNotIn(
            "Solo guion",
            printed
        )
        self.assertNotIn(
            "Proyecto completo sin subtítulos",
            printed,
        )

    def test_video_profile_selection_uses_main_visual_profiles(self):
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
            selected = controller.select_profile(
                "video"
            )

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
                "config/profiles/video/vertical/"
                "perfil_video_vertical.json"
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

    def test_script_modes_include_secondary_full_without_subtitles(self):
        controller = RunController()

        answers = MenuAnswers("Proyecto completo sin subtítulos")
        with patch(
            "builtins.input",
            side_effect=answers.input,
        ), patch(
            "builtins.print",
            side_effect=answers.print,
        ) as print_mock:
            selected = controller.select_pipeline_mode(
                include_full_without_subtitles=True,
            )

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

    def test_script_entry_selects_image_destination_and_reuses_image_flow(self):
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
            "select_script_destination",
            return_value="image"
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
            "image",
            request.route.visual_pipeline
        )
        self.assertEqual(
            "manual",
            request.route.script_source
        )
        self.assertEqual(
            "full",
            request.route.pipeline_mode
        )
        self.assertEqual(
            "script image project",
            request.project_name
        )
        mode_mock.assert_called_once_with(
            include_full_without_subtitles=True,
        )
        profile_mock.assert_called_once_with(
            "script"
        )
        project_mock.assert_called_once()
        self.assertIs(subtitle_key, request.subtitle_profile_key)
        voice_mock.assert_called_once()
        music_mock.assert_called_once()
        overlays_mock.assert_called_once()
        intro_outro_mock.assert_called_once()
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)

    def test_run_includes_visual_pipeline_without_changing_existing_options(self):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.IMAGEN,
            "horizontal",
            "imagen_horizontal",
        )
        subtitle_key = SubtitleProfileKey(
            ProfileComponent.IMAGEN,
            "horizontal",
            "dummy_subtitle_profile",
            "test_family",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="image"
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="full"
        ), patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/imagen/horizontal/estandar/"
                    "perfil_imagen_horizontal.json"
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
            "image",
            request.route.visual_pipeline
        )
        self.assertEqual(
            "generated",
            request.route.script_source
        )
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
        self.assertNotIn("design_target", vars(request.route))
        intro_outro_mock.assert_called_once()
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)

    def test_script_entry_selects_video_destination_and_reuses_video_flow(self):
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
            "select_script_destination",
            return_value="video"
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
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("script video project", False)) as project_mock:
            request = controller.run()

        self.assertEqual(
            "video",
            request.route.visual_pipeline
        )
        self.assertEqual(
            "manual",
            request.route.script_source
        )
        self.assertEqual(
            "full",
            request.route.pipeline_mode
        )
        self.assertIsInstance(request.route, StandardExecutionRequest)
        self.assertNotIn("design_target", vars(request.route))
        self.assertEqual(
            "script video project",
            request.project_name
        )
        mode_mock.assert_called_once_with(
            include_full_without_subtitles=True,
        )
        profile_mock.assert_called_once_with(
            "script"
        )
        project_mock.assert_called_once()
        self.assertIs(subtitle_key, request.subtitle_profile_key)
        voice_mock.assert_called_once()
        music_mock.assert_called_once()
        overlays_mock.assert_called_once()
        intro_outro_mock.assert_called_once()
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)

    def test_video_entry_reuses_complete_image_user_flow(
        self
    ):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.VIDEO,
            "vertical",
            "video_vertical",
        )
        subtitle_key = SubtitleProfileKey(
            ProfileComponent.VIDEO,
            "vertical",
            "dummy_subtitle_profile",
            "test_family",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="video"
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="full"
        ) as mode_mock, patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/video/vertical/"
                    "perfil_video_vertical.json"
                ),
                "profile_key": profile_key,
                "subtitle_profile_key": subtitle_key,
            }
        ) as profile_mock, patch.object(
            controller,
            "select_voice_config",
            return_value="femenina"
        ) as voice_mock, patch.object(
            controller,
            "select_music_category",
            return_value="random"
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
            "select_overlays_mode",
            return_value="on"
        ) as overlays_mock, patch.object(
            controller,
            "select_intro_outro",
            return_value=None
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("video runtime", False)):
            request = controller.run()

        mode_mock.assert_called_once()
        profile_mock.assert_called_once_with(
            "video"
        )
        self.assertIs(subtitle_key, request.subtitle_profile_key)
        voice_mock.assert_called_once()
        music_mock.assert_called_once()
        overlays_mock.assert_called_once()
        intro_outro_mock.assert_called_once()
        quality_mock.assert_called_once()
        self.assertEqual("rapida", request.route.image_quality)
        self.assertEqual(
            "video",
            request.route.visual_pipeline
        )
        self.assertEqual(
            "full",
            request.route.pipeline_mode
        )
        self.assertNotIn("subtitle_config", vars(request))
        self.assertNotIn("subtitle_config", vars(request.route))
        self.assertEqual(
            "femenina",
            request.route.voice_config_id
        )
        self.assertEqual(
            "random",
            request.route.music_category
        )
        self.assertEqual(
            "on",
            request.route.overlays_mode
        )

    def test_script_design_image_only_requests_design_image_inputs(self):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.IMAGEN,
            "vertical",
            "imagen_vertical",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="script"
        ), patch.object(
            controller,
            "select_script_destination",
            return_value="design"
        ), patch.object(
            controller,
            "select_design_target",
            return_value="image"
        ) as design_target_mock, patch.object(
            controller,
            "select_pipeline_mode"
        ) as mode_mock, patch.object(
            controller,
            "select_profile",
            return_value={
                "path": controller.profile_resolver.resolve_operational(
                    profile_key
                ),
                "profile_key": profile_key,
            }
        ) as profile_mock, patch.object(
            controller,
            "select_voice_config"
        ) as voice_mock, patch.object(
            controller,
            "select_music_category"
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
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("design image", False)) as project_mock:
            request = controller.run()

        design_target_mock.assert_called_once()
        mode_mock.assert_not_called()
        profile_mock.assert_called_once_with(
            "design_image"
        )
        voice_mock.assert_not_called()
        music_mock.assert_not_called()
        overlays_mock.assert_not_called()
        quality_mock.assert_called_once()
        intro_outro_mock.assert_not_called()
        project_mock.assert_called_once()
        self.assertEqual(
            DesignExecutionRequest(mode="design_image", image_quality="rapida"),
            request.route
        )
        self.assertNotIn("subtitle_config", vars(request))
        self.assertIsNone(request.subtitle_profile_key)
        self.assertEqual(
            {"mode", "image_quality"},
            set(vars(request.route))
        )
        self.assertIs(
            ProfileComponent.IMAGEN,
            request.operational_profile_key.component
        )
        self.assertEqual(
            "vertical",
            request.operational_profile_key.format
        )
        self.assertEqual(
            "imagen_vertical",
            request.operational_profile_key.profile_id
        )

    def test_script_design_video_only_requests_design_video_inputs(self):
        controller = RunController()
        profile_key = OperationalProfileKey(
            ProfileComponent.VIDEO,
            "vertical",
            "video_vertical",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="script"
        ), patch.object(
            controller,
            "select_script_destination",
            return_value="design"
        ), patch.object(
            controller,
            "select_design_target",
            return_value="video"
        ) as design_target_mock, patch.object(
            controller,
            "select_pipeline_mode"
        ) as mode_mock, patch.object(
            controller,
            "select_profile",
            return_value={
                "path": controller.profile_resolver.resolve_operational(
                    profile_key
                ),
                "profile_key": profile_key,
            }
        ) as profile_mock, patch.object(
            controller,
            "select_voice_config"
        ) as voice_mock, patch.object(
            controller,
            "select_music_category"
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
        ) as intro_outro_mock, patch.object(controller, "ask_project", return_value=("design video", False)) as project_mock:
            request = controller.run()

        design_target_mock.assert_called_once()
        mode_mock.assert_not_called()
        profile_mock.assert_called_once_with(
            "design_video"
        )
        voice_mock.assert_not_called()
        music_mock.assert_not_called()
        overlays_mock.assert_not_called()
        quality_mock.assert_called_once()
        intro_outro_mock.assert_not_called()
        project_mock.assert_called_once()
        self.assertEqual(
            DesignExecutionRequest(mode="design_video", image_quality="rapida"),
            request.route
        )
        self.assertNotIn("subtitle_config", vars(request))
        self.assertIsNone(request.subtitle_profile_key)
        self.assertEqual(
            {"mode", "image_quality"},
            set(vars(request.route))
        )
        self.assertIs(
            ProfileComponent.VIDEO,
            request.operational_profile_key.component
        )
        self.assertEqual(
            "vertical",
            request.operational_profile_key.format
        )
        self.assertEqual(
            "video_vertical",
            request.operational_profile_key.profile_id
        )

    def test_audio_mode_skips_subtitles_but_keeps_voice_and_music(self):
        controller = RunController()

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="image"
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="audio"
        ), patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/imagen/horizontal/estandar/"
                    "perfil_imagen_horizontal.json"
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
                    ProfileComponent.IMAGEN,
                    "horizontal",
                    "imagen_horizontal",
                )
                subtitle_key = SubtitleProfileKey(
                    ProfileComponent.IMAGEN,
                    "horizontal",
                    "dummy_subtitle_profile",
                    "test_family",
                )

                with patch.object(
                    controller,
                    "select_visual_pipeline",
                    return_value="image"
                ), patch.object(
                    controller,
                    "select_pipeline_mode",
                    return_value=pipeline_mode
                ), patch.object(
                    controller,
                    "select_profile",
                    return_value={
                        "path": (
                            "config/profiles/imagen/horizontal/estandar/"
                            "perfil_imagen_horizontal.json"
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
            ProfileComponent.IMAGEN,
            "horizontal",
            "imagen_horizontal",
        )

        with patch.object(
            controller,
            "select_visual_pipeline",
            return_value="image",
        ), patch.object(
            controller,
            "select_pipeline_mode",
            return_value="full_without_subtitles",
        ), patch.object(
            controller,
            "select_profile",
            return_value={
                "path": (
                    "config/profiles/imagen/horizontal/estandar/"
                    "perfil_imagen_horizontal.json"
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
                    return_value="image"
                ), patch.object(
                    controller,
                    "select_pipeline_mode",
                    return_value=pipeline_mode
                ), patch.object(
                    controller,
                    "select_profile",
                    return_value={
                        "path": (
                            "config/profiles/imagen/horizontal/estandar/"
                            "perfil_imagen_horizontal.json"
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
