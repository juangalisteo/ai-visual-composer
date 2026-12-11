from app.controllers.interaction import labels
from app.controllers.interaction.back_navigation import (
    AnswerReplay,
    StepBack,
    load_menu_navigation,
)
from app.controllers.interaction.common_options import CommonOptions
from app.controllers.interaction.contracts import (
    StudioOperationalSelection,
    StudioProfileSelection,
    StudioSubtitleSelection,
)
from app.controllers.interaction.intro_outro_selection import (
    IntroOutroSelector,
)
from app.controllers.interaction.existing_project_selection import (
    ExistingProjectSelection,
)
from app.controllers.interaction.navigation import Navigation
from app.controllers.interaction.profile_selection import ProfileSelection
from app.controllers.interaction.resource_selection import ResourceSelection
from app.controllers.interaction.subtitle_selection import SubtitleSelection
from app.controllers.interaction.studio.export_selection import (
    StudioExportSelection,
)
from app.controllers.interaction.studio.input_selection import (
    StudioInputSelection,
)
from app.controllers.interaction.studio.intro_outro_selection import (
    StudioIntroOutroRouteSelection,
)
from app.controllers.interaction.studio.montage_selection import (
    StudioMontageSelection,
)
from app.controllers.interaction.studio.video_audio_srt_selection import (
    StudioVideoAudioSrtSelection,
)
from app.controllers.interaction.terminal import Terminal
from app.controllers.interaction.translator_selection import (
    TranslatorSelection,
)
from app.core.execution_request import (
    ApplicationExecutionRequest,
    DesignExecutionRequest,
    StandardExecutionRequest,
    StudioExecutionRequest,
    TranslatorExecutionRequest,
)
from app.shared.error_context import (
    ErrorContext,
    ErrorSeverity,
    ExitKind,
)
from app.managers.output_deletion import MENU_OVERWRITE, MENU_RENAME
from app.managers.output_manager import project_folder_in_output
from app.managers.project_manager import ProjectManager
from app.modules.audio.cloned_voices import ClonedVoiceChoice
from app.shared.format_catalog import FormatCatalog
from app.shared.operational_error import OperationalError
from app.shared.profile_identity import (
    ProfileComponent,
)
from app.shared.profile_resolver import ProfileResolver
from app.shared.subtitle_profile_resolver import (
    SubtitleProfileResolver,
)
from app.shared.media_probe import MediaProbe
from app.modules.video.intro_outro import IntroOutroCatalog
from app.modules.audio.music_selector import MusicSelector
from app.modules.studio import (
    StudioInputMode,
    StudioInputPreparationService,
    StudioSubtitleExportInputService,
    StudioSubtitleExportMode,
    StudioMontagePlanningService,
    StudioProfileLoader,
    StudioIntroOutroInputService,
    StudioVideoAudioSrtInputService,
)


class RunController:

    def __init__(
        self,
        profile_resolver=None,
        subtitle_profile_resolver=None,
        intro_outro_catalog=None,
        studio_music_selector=None,
        studio_input_preparation_service=None,
        studio_subtitle_export_input_service=None,
        studio_montage_planning_service=None,
        studio_intro_outro_input_service=None,
        studio_video_audio_srt_input_service=None,
        studio_profile_loader=None,
        media_probe=None,
        terminal=None,
        navigation=None,
        common_options=None,
        resource_selection=None,
        intro_outro_selection=None,
        studio_export_selection=None,
        studio_video_audio_srt_selection=None,
        studio_montage_selection=None,
        studio_intro_outro_route_selection=None,
        studio_input_selection=None,
        profile_selection=None,
        subtitle_selection=None,
        format_catalog=None,
        translator_selection=None,
        existing_project_selection=None,
        menu_navigation_loader=None,
    ):
        self.profile_resolver = (
            profile_resolver
            or ProfileResolver()
        )
        self.intro_outro_catalog = (
            intro_outro_catalog
            or IntroOutroCatalog()
        )
        self.subtitle_profile_resolver = (
            subtitle_profile_resolver
            or SubtitleProfileResolver()
        )
        self.studio_music_selector = (
            studio_music_selector
            or MusicSelector()
        )
        self.studio_input_preparation_service = (
            studio_input_preparation_service
            or StudioInputPreparationService()
        )
        self.studio_subtitle_export_input_service = (
            studio_subtitle_export_input_service
            or StudioSubtitleExportInputService()
        )
        self.studio_intro_outro_input_service = (
            studio_intro_outro_input_service
            or StudioIntroOutroInputService()
        )
        self.studio_video_audio_srt_input_service = studio_video_audio_srt_input_service or StudioVideoAudioSrtInputService()
        self.media_probe = media_probe or MediaProbe()
        self.studio_profile_loader = (
            studio_profile_loader
            or StudioProfileLoader()
        )
        self.studio_montage_planning_service = (
            studio_montage_planning_service
            or StudioMontagePlanningService(
                self.studio_input_preparation_service
            )
        )
        self.terminal = terminal or Terminal()
        self.navigation = navigation or Navigation(
            self.terminal,
            self._exit_application,
        )
        self.common_options = common_options or CommonOptions(
            self.terminal,
            self._exit_application,
        )
        self.resource_selection = resource_selection or ResourceSelection(
            self.terminal,
            self._exit_application,
            self.studio_music_selector,
        )
        self.intro_outro_selection = intro_outro_selection or IntroOutroSelector(
            self.terminal,
            self._exit_application,
            self.intro_outro_catalog,
            self.resource_selection,
        )
        self.studio_export_selection = studio_export_selection or StudioExportSelection(
            self.studio_subtitle_export_input_service,
            self.resource_selection,
        )
        self.studio_video_audio_srt_selection = (
            studio_video_audio_srt_selection or StudioVideoAudioSrtSelection(
                self.studio_video_audio_srt_input_service,
                self.resource_selection,
                self.media_probe,
                self.studio_music_selector,
            )
        )
        self.studio_montage_selection = studio_montage_selection or StudioMontageSelection(
            self.studio_montage_planning_service,
            self.terminal,
            self._exit_application,
        )
        self.studio_intro_outro_route_selection = (
            studio_intro_outro_route_selection
            or StudioIntroOutroRouteSelection(
                self.studio_intro_outro_input_service,
                self.resource_selection,
            )
        )
        self.studio_input_selection = studio_input_selection or StudioInputSelection(
            self.studio_input_preparation_service,
            self.resource_selection,
        )
        self.profile_selection = profile_selection or ProfileSelection(
            self.profile_resolver,
            self.studio_profile_loader,
            self.terminal,
            self._exit_application,
        )
        self.subtitle_selection = subtitle_selection or SubtitleSelection(
            self.subtitle_profile_resolver,
            self.terminal,
            self._exit_application,
        )
        self.format_catalog = format_catalog or FormatCatalog()
        self.translator_selection = translator_selection or TranslatorSelection(
            self.terminal,
            self._exit_application,
            self.resource_selection,
        )
        self.existing_project_selection = (
            existing_project_selection
            or ExistingProjectSelection(
                self.terminal,
                self._exit_application,
            )
        )
        self._menu_navigation_loader = (
            menu_navigation_loader or load_menu_navigation
        )
        self._menu_navigation = None
        self._answers = AnswerReplay()

    def run(self):
        """The request built from the menus.

        «Volver» (back_navigation) goes through the menus again from the main
        menu with the answers kept, but the last one, and shows its menu.
        """
        self._answers = AnswerReplay()
        while True:
            self._answers.start()
            try:
                return self._run_menus()
            except StepBack:
                self._answers.step_back()

    def _run_menus(self):
        visual_pipeline = self.select_visual_pipeline()
        script_source = "generated"
        design_target = ""

        if visual_pipeline == "script":
            script_source = "manual"
            visual_pipeline = self.select_script_destination()
            if visual_pipeline == "design":
                script_source = "manual_design"
                design_target = self.select_design_target()
                visual_pipeline = design_target

        if visual_pipeline == "studio":
            return self._run_studio()

        if visual_pipeline == "translator":
            return self._run_translator()

        if script_source == "manual_design":
            pipeline_mode = f"design_{design_target}"
        else:
            pipeline_mode = self.select_pipeline_mode(
                include_full_without_subtitles=(
                    script_source == "manual"
                )
            )

        produces_final_video = pipeline_mode in {
            "full",
            "full_without_subtitles",
        }

        profile_scope = self._profile_scope(
            script_source=script_source,
            visual_pipeline=visual_pipeline,
            design_target=design_target
        )
        if pipeline_mode in {
            "audio",
            "full_without_subtitles",
        }:
            profile = self.select_profile(
                profile_scope,
                select_subtitles=False,
            )
        else:
            profile = self.select_profile(profile_scope)
        profile_key = profile.get("profile_key")
        voice_config = None
        music_category = None
        overlays_mode = "off"
        intro_outro_selection = None
        image_quality = None
        protagonist = None
        new_protagonist = False
        own_photos = False

        if pipeline_mode not in {
            "design_image",
            "design_video"
        }:
            voice_config = self.select_voice_config()
            music_category = self.select_music_category()

        # IMÁGENES (FOTOS): a video of still images may use the owner's
        # photos instead of ComfyUI; the clips of VIDEO are not touched.
        if produces_final_video and visual_pipeline == "image":
            own_photos = self.select_image_source().own_photos

        # Every route that generates images with Flux asks it.
        if (produces_final_video or pipeline_mode in {
            "design_image",
            "design_video"
        }) and not own_photos:
            image_quality = self.select_image_quality()

        # Only a storyboard with its images can keep the same person.
        if produces_final_video and not own_photos:
            protagonist_option = self.select_protagonist()
            protagonist = protagonist_option.character_id
            new_protagonist = protagonist_option.new_per_video

        if produces_final_video:
            overlays_mode = self.select_overlays_mode()

        if produces_final_video:
            intro_outro_selection = (
                self.select_intro_outro(profile_key.format)
            )

        project_name, overwrite_project = self.ask_project()
        if pipeline_mode in {
            "design_image",
            "design_video"
        }:
            route = DesignExecutionRequest(
                mode=pipeline_mode,
                image_quality=image_quality,
            )
        else:
            route = StandardExecutionRequest(
                pipeline_mode=pipeline_mode,
                visual_pipeline=visual_pipeline,
                script_source=script_source,
                voice_config_id=(
                    None
                    if isinstance(voice_config, ClonedVoiceChoice)
                    else voice_config
                ),
                cloned_voice=(
                    voice_config.name
                    if isinstance(voice_config, ClonedVoiceChoice)
                    else None
                ),
                music_category=music_category,
                overlays_mode=overlays_mode,
                intro_outro_plan=intro_outro_selection,
                image_quality=image_quality,
                protagonist=protagonist,
                new_protagonist=new_protagonist,
                own_photos=own_photos,
            )
        return ApplicationExecutionRequest(
            project_name=project_name,
            overwrite_project=overwrite_project,
            operational_profile_key=profile_key,
            subtitle_profile_key=profile.get("subtitle_profile_key"),
            route=route,
        )

    def select_visual_pipeline(self):
        # The main menu is the only one without «Volver».
        return self.navigation.select_visual_pipeline(
            writer=self._print,
            selector=self._select_main_menu,
        )

    def select_script_destination(self):
        return self.navigation.select_script_destination(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_design_target(self):
        return self.navigation.select_design_target(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_pipeline_mode(
        self,
        include_full_without_subtitles=False,
    ):
        return self.navigation.select_pipeline_mode(
            include_full_without_subtitles=include_full_without_subtitles,
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_profile(
        self,
        visual_pipeline="image",
        select_subtitles=True,
    ):
        components = {
            "script": (ProfileComponent.GUION, True),
            "design_image": (ProfileComponent.IMAGEN, False),
            "design_video": (ProfileComponent.VIDEO, False),
            "image": (ProfileComponent.IMAGEN, True),
            "video": (ProfileComponent.VIDEO, True),
            "studio": (ProfileComponent.STUDIO, True),
        }
        if visual_pipeline in components:
            component, scope_selects_subtitles = components[visual_pipeline]
            return self._select_profile_identity(
                component,
                select_subtitles=(
                    scope_selects_subtitles
                    and select_subtitles
                ),
            )
        raise ValueError(
            "Ámbito de perfil no soportado: "
            f"{visual_pipeline}"
        )

    def _select_profile_identity(self, component, select_subtitles=True):
        selection = self.profile_selection.select_profile_identity(
            component,
            writer=self._print,
            selector=self._select_from_list,
            label=self._label,
            order=self._format_order,
        )
        if not select_subtitles:
            return selection
        profile_key = selection["profile_key"]
        selection["subtitle_profile_key"] = (
            self.subtitle_selection.select_profile_subtitle_profile(
                component,
                profile_key.format,
                writer=self._print,
                selector=self._select_from_list,
                family_label=self._family_label,
                presentation_families=self._presentation_families,
            )
        )
        return selection

    @staticmethod
    def _family_label(family):
        return labels.family_label(family)

    @staticmethod
    def _presentation_families(families):
        return labels.presentation_families(families)

    def select_studio_input_mode(self):
        return self.navigation.select_studio_input_mode(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_subtitle_export_mode(self):
        return self.navigation.select_studio_subtitle_export_mode(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_subtitle_export_plan(self, export_mode):
        return self.studio_export_selection.select_plan(
            export_mode,
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_video_audio_srt_inputs(self):
        return self.studio_video_audio_srt_selection.select_inputs(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_video_audio_srt_subtitle(self):
        return self.studio_video_audio_srt_selection.select_subtitle(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_video_audio_srt_plan(
        self,
        subtitles,
        video_path=None,
        audio_path=None,
        subtitle_path=None,
    ):
        return self.studio_video_audio_srt_selection.select_plan(
            subtitles,
            video_path=video_path,
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            select_inputs=self.select_studio_video_audio_srt_inputs,
            select_subtitle=self.select_studio_video_audio_srt_subtitle,
        )

    def select_studio_video_audio_srt_audio_tail(self, plan, profile):
        return self.studio_video_audio_srt_selection.select_audio_tail(
            plan,
            profile,
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_montage_plan(self, profile_key, profile):
        return self.studio_montage_selection.select_plan(
            profile_key,
            profile,
            select_order=self._select_studio_montage_order,
            select_transitions=self.select_studio_montage_transitions,
            writer=self._print,
        )

    def _select_studio_montage_order(self, candidates):
        return self._answers.answer(
            lambda: self.studio_montage_selection.select_order(
                candidates,
                writer=self._print,
            )
        )

    def select_studio_montage_transitions(self):
        return self.navigation.select_studio_montage_transitions(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_intro_outro_plan(self, profile_key):
        return self.studio_intro_outro_route_selection.select_plan(
            profile_key,
            require_assets=self._require_intro_outro_assets,
            select_asset=self._select_intro_outro_asset,
            writer=self._print,
            selector=self._select_from_list,
        )
    def select_studio_input_files(self, profile, input_mode):
        return self.studio_input_selection.select_files(
            profile,
            input_mode,
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_music(self):
        return self.resource_selection.select_studio_music(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_studio_intro_outro(self, profile_key):
        return self.intro_outro_selection.select_studio_intro_outro(
            profile_key,
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_intro_outro(self, profile_format):
        return self.intro_outro_selection.select_intro_outro(
            profile_format,
            writer=self._print,
            selector=self._select_from_list,
        )

    def _require_intro_outro_assets(self, profile_format, position):
        return self.intro_outro_selection.require_assets(profile_format, position)

    def _select_intro_outro_asset(self, assets, position):
        return self.intro_outro_selection.select_asset(
            assets,
            position,
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_voice_config(self):
        return self.common_options.select_voice_config(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_music_category(self):
        return self.common_options.select_music_category(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_image_source(self):
        return self.common_options.select_image_source(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_image_quality(self):
        return self.common_options.select_image_quality(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_protagonist(self):
        return self.common_options.select_protagonist(
            writer=self._print,
            selector=self._select_from_list,
        )

    def select_overlays_mode(self):
        return self.common_options.select_overlays_mode(
            writer=self._print,
            selector=self._select_from_list,
        )

    def ask_project_name(self):
        return self.common_options.ask_project_name(
            writer=self._print,
        )

    def ask_project(self):
        """Project name and whether its existing folder is overwritten.

        One step for «Volver»: going back past it asks the name again.

        A new name asks nothing more. A name whose folder already exists in
        output/ asks «1. Sobrescribir · 2. Poner otro nombre · 3. Eliminar
        output» (config/existing_project.json); the second asks the name
        again. After the third the menu comes back while the folder still
        exists (answer «No», a file open, or default_project, which is never
        deleted); once it is gone, the video goes on with this name.
        """
        return self._answers.answer(self._ask_project)

    def _ask_project(self):
        while True:
            project_name = self.ask_project_name()
            project = ProjectManager(project_name=project_name)
            if not project_folder_in_output(project.base_path):
                self._print("\nOpción no válida.")
                continue
            action = None
            while project.base_path.exists():
                action = self.ask_existing_project(project.project_name)
                if action == MENU_OVERWRITE:
                    return project_name, True
                if action == MENU_RENAME:
                    break
            if action != MENU_RENAME:
                return project_name, False

    def ask_existing_project(self, project_name):
        """The action of the menu of an existing project (its ``action``)."""
        return self.existing_project_selection.ask(
            project_name,
            writer=self._print,
        )

    def _select_from_list(
        self,
        items
    ):
        """The item chosen in a menu, which offers «Volver» as its last option."""
        return self._select(items, back=True)

    def _select_main_menu(self, items):
        """The item chosen in the main menu: it has no «Volver»."""
        return self._select(items, back=False)

    def _select(self, items, back):
        items = tuple(items)

        def ask():
            choices = len(items)
            if back:
                self._print(f"{choices + 1}. {self._back_label()}")
                choices += 1
            index = self.terminal.select_from_list(
                tuple(range(choices)),
                self._exit_application,
            )
            if index == len(items):
                raise StepBack()
            return index

        index = self._answers.answer(
            ask,
            valid=lambda kept: kept < len(items),
        )
        return items[index]

    def _back_label(self):
        if self._menu_navigation is None:
            self._menu_navigation = self._menu_navigation_loader()
        return self._menu_navigation.back_label

    def _label(
        self,
        value
    ):
        return self.format_catalog.label(value)

    def _format_order(
        self,
        profile_formats
    ):
        return self.format_catalog.ordered(profile_formats)

    def _profile_scope(
        self,
        script_source,
        visual_pipeline,
        design_target
    ):
        if script_source == "manual":
            return "script"

        if script_source == "manual_design":
            return f"design_{design_target}"

        return visual_pipeline

    def _run_studio(self):
        input_mode = self.select_studio_input_mode()
        if input_mode == StudioInputMode.VIDEO_AUDIO_SRT.value:
            profile_key, profile = self._select_studio_operational_profile()
            video_path, audio_path = self.select_studio_video_audio_srt_inputs()
            self._print("\nSUBTÍTULOS\n")
            self._print("1. Sí")
            self._print("2. No")
            enabled = self._select_from_list((True, False))
            subtitle_profile_key = None
            subtitle_path = None
            if enabled:
                subtitle_path = self.select_studio_video_audio_srt_subtitle()
                subtitle_profile_key = (
                    self._select_studio_video_audio_srt_subtitle_profile(
                        profile_key
                    )
                )
            plan = self.select_studio_video_audio_srt_plan(
                enabled,
                video_path=video_path,
                audio_path=audio_path,
                subtitle_path=subtitle_path,
            )
            plan = self.select_studio_video_audio_srt_audio_tail(plan, profile)
            project_name, overwrite_project = self.ask_project()
            return ApplicationExecutionRequest(
                project_name=project_name,
                overwrite_project=overwrite_project,
                operational_profile_key=profile_key,
                subtitle_profile_key=subtitle_profile_key,
                route=StudioExecutionRequest(
                    input_mode=input_mode,
                    plan=plan,
                ),
            )
        if input_mode == StudioInputMode.INTRO_OUTRO.value:
            profile_key, _ = self._select_studio_operational_profile()
            intro_outro_plan = self.select_studio_intro_outro_plan(profile_key)
            project_name, overwrite_project = self.ask_project()
            return ApplicationExecutionRequest(
                project_name=project_name,
                overwrite_project=overwrite_project,
                operational_profile_key=profile_key,
                subtitle_profile_key=None,
                route=StudioExecutionRequest(
                    input_mode=input_mode,
                    plan=intro_outro_plan,
                ),
            )
        if input_mode == StudioInputMode.MONTAJE_VIDEOS.value:
            profile_key, studio_profile = self._select_studio_operational_profile()
            montage_plan = self.select_studio_montage_plan(
                profile_key,
                studio_profile,
            )
            music_path = self.select_studio_music()
            intro_outro_selection = self.select_studio_intro_outro(profile_key)
            project_name, overwrite_project = self.ask_project()
            return ApplicationExecutionRequest(
                project_name=project_name,
                overwrite_project=overwrite_project,
                operational_profile_key=profile_key,
                subtitle_profile_key=None,
                route=StudioExecutionRequest(
                    input_mode=input_mode,
                    plan=montage_plan,
                    music_path=music_path,
                    intro_outro_plan=intro_outro_selection,
                ),
            )
        if input_mode == StudioInputMode.EXPORTAR_SRT.value:
            export_mode = self.select_studio_subtitle_export_mode()
            export_plan = self.select_studio_subtitle_export_plan(export_mode)
            profile_key = None
            subtitle_key = None
            if export_mode is StudioSubtitleExportMode.CONVERTIR:
                studio_selection = self._select_studio_profile_selection()
                profile_key = studio_selection.operational.operational_key
                subtitle_key = studio_selection.subtitle.subtitle_key
            project_name, overwrite_project = self.ask_project()
            return ApplicationExecutionRequest(
                project_name=project_name,
                overwrite_project=overwrite_project,
                operational_profile_key=profile_key,
                subtitle_profile_key=subtitle_key,
                route=StudioExecutionRequest(
                    input_mode=input_mode,
                    plan=export_plan,
                ),
            )
        studio_selection = self._select_studio_profile_selection(input_mode)
        profile_key = studio_selection.operational.operational_key
        studio_profile = studio_selection.operational.studio_profile
        subtitle_key = studio_selection.subtitle.subtitle_key
        prepared_input = self.select_studio_input_files(
            studio_profile,
            input_mode,
        )
        subtitle_original = studio_selection.subtitle.subtitle_original
        music_path = self.select_studio_music()
        intro_outro_selection = self.select_studio_intro_outro(profile_key)
        project_name, overwrite_project = self.ask_project()

        return ApplicationExecutionRequest(
            project_name=project_name,
            overwrite_project=overwrite_project,
            operational_profile_key=profile_key,
            subtitle_profile_key=subtitle_key,
            route=StudioExecutionRequest(
                input_mode=input_mode,
                video_path=prepared_input.video_path,
                subtitle_path=prepared_input.subtitle_path,
                music_path=music_path,
                subtitle_original=subtitle_original,
                intro_outro_plan=intro_outro_selection,
            ),
        )

    def _run_translator(self):
        """TRADUCTOR: project, format, the video of input/traductor/, subtitles
        (with «Sí», FAMILIA and PERFIL of STUDIO, TRS), VOZ."""
        project_name, overwrite_project = self.ask_project()
        translator_format = self.translator_selection.select_format(
            writer=self._print,
            selector=self._select_from_list,
        )
        video = self.translator_selection.select_video(
            translator_format,
            writer=self._print,
            selector=self._select_from_list,
        )
        subtitles = self.translator_selection.select_subtitles(
            writer=self._print,
            selector=self._select_from_list,
        )
        subtitle_profile_key = None
        if subtitles:
            subtitle_profile_key = self.translator_selection.select_subtitle_profile(
                translator_format,
                self.subtitle_selection,
                writer=self._print,
                selector=self._select_from_list,
                family_label=self._family_label,
                presentation_families=self._presentation_families,
            )
        # The same VOZ menu as GUION (CV1d): the cloned voices where
        # config/cloned_voices.json puts them, then the others by menu_order.
        voice_config = self.select_voice_config()
        cloned = isinstance(voice_config, ClonedVoiceChoice)
        return ApplicationExecutionRequest(
            project_name=project_name,
            overwrite_project=overwrite_project,
            operational_profile_key=None,
            subtitle_profile_key=subtitle_profile_key,
            route=TranslatorExecutionRequest(
                profile_format=translator_format.format_id,
                video=video,
                subtitles=subtitles,
                voice_config_id=None if cloned else voice_config,
                cloned_voice=voice_config.name if cloned else None,
            ),
        )

    def _select_studio_profile_selection(self, input_mode=None):
        profiles_by_format = self._studio_operational_profiles_by_format()
        profile_format = self._select_studio_operational_format(
            profiles_by_format,
        )
        profile_key, studio_profile = self._select_studio_operational_profile(
            profile_format=profile_format,
            profiles_by_format=profiles_by_format,
        )
        subtitle_key, subtitle_original = self._select_studio_subtitle_profile(
            input_mode,
            profile_format=profile_format,
        )
        return StudioProfileSelection(
            operational=StudioOperationalSelection(
                operational_key=profile_key,
                studio_profile=studio_profile,
            ),
            subtitle=StudioSubtitleSelection(
                subtitle_key=subtitle_key,
                subtitle_original=subtitle_original,
            ),
        )

    def _studio_operational_profiles_by_format(self):
        return self.profile_selection.studio_operational_profiles_by_format()

    def _select_studio_operational_format(self, profiles_by_format):
        return self.profile_selection.select_studio_operational_format(
            profiles_by_format,
            writer=self._print,
            selector=self._select_from_list,
            label=self._label,
            order=self._format_order,
        )

    def _select_studio_operational_profile(
        self,
        profile_format=None,
        profiles_by_format=None,
    ):
        return self.profile_selection.select_studio_operational_profile(
            profile_format=profile_format,
            profiles_by_format=profiles_by_format,
            profiles_by_format_provider=(
                self._studio_operational_profiles_by_format
            ),
            select_format=self._select_studio_operational_format,
            writer=self._print,
            selector=self._select_from_list,
        )

    def _select_studio_subtitle_profile(self, input_mode, profile_format=None):
        return self.subtitle_selection.select_studio_subtitle_profile(
            input_mode,
            profile_format=profile_format,
            writer=self._print,
            selector=self._select_from_list,
            label=self._label,
            family_label=self._family_label,
            presentation_families=self._presentation_families,
            order=self._format_order,
        )

    def _select_studio_video_audio_srt_subtitle_profile(self, profile_key):
        """Select a real subtitle profile within the chosen STUDIO format."""
        return self.subtitle_selection.select_studio_video_audio_srt_subtitle_profile(
            profile_key,
            writer=self._print,
            selector=self._select_from_list,
            family_label=self._family_label,
            presentation_families=self._presentation_families,
        )

    def _exit_application(self):
        raise OperationalError(
            ErrorContext(
                family="CANCELLATION",
                severity=ErrorSeverity.RECOVERABLE,
                user_message="La operación fue cancelada por el usuario.",
                exit_kind=ExitKind.CANCELLATION,
                operation="Selección de opciones",
            )
        )

    def _print(
        self,
        message
    ):
        # Going back answers the menus before by itself, without showing them.
        if self._answers.replaying:
            return
        self.terminal.write(message)
