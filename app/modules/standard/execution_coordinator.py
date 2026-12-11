"""Coordination for the standard GUION, IMAGEN and VIDEO execution route."""

import time
from pathlib import Path

from app.core.pipeline_telemetry import (
    PipelineTelemetry,
    PipelineTelemetryArtifacts,
)
from app.core.script_length import script_duration_margin
from app.managers.pipeline_summary import PipelineSummary
from app.modules.audio.audio_mixer import AudioMixer
from app.modules.audio.music_selector import MusicSelector
from app.modules.audio.tts_contracts import TtsVoiceConfigurationError
from app.modules.audio.voice_builder import VoiceBuilder
from app.modules.images.image_builder import ImageBuilder
from app.modules.images.image_quality import add_image_quality_detail
from app.modules.images.image_source import load_image_source
from app.modules.images.own_photos import (
    PhotosReady,
    PhotosRequest,
    build_own_photos_images,
    check_photos,
    read_scenes,
    write_scenes_file,
)
from app.modules.images.new_protagonist import (
    NewProtagonistWriter,
    save_card,
)
from app.modules.images.protagonist import (
    MENU_CHARACTERS,
    MENU_NEW_PER_VIDEO,
    MENU_NONE,
    load_protagonist,
)
from app.modules.images.run_seeds import resolve_run_seeds
from app.modules.script import (
    ScriptAdjustment,
    ScriptOperation,
)
from app.modules.standard.script_duration_fit import ScriptDurationFit
from app.modules.storyboard.storyboard_builder import StoryboardBuilder
from app.modules.subtitles.io.subtitle_builder import SubtitleBuilder
from app.modules.subtitles.pipeline.srt_optimizer import SrtOptimizer
from app.modules.video.video_builder import VideoBuilder
from app.modules.video_component.clip_batch import (
    build_public_video,
    generate_video_clips,
)
from app.shared.config_contract import (
    require_bool,
    require_int,
    require_mapping,
    require_text,
)
from app.shared.format_catalog import FormatCatalog
from app.shared.media_probe import MediaProbe
from app.shared.operational_error import (
    create_missing_asset_error,
    create_operational_error,
)
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.progress_logger import ProgressLogger
from app.shared.subtitle_profile_identity import require_subtitle_profile_key
from app.shared.time_formatter import TimeFormatter


# Stages of the standard route, in execution order.
_STAGES = (
    "script",
    "voice_and_audio",
    "subtitles",
    "storyboard",
    "images",
    "video",
)

# Last stage each pipeline mode runs; the stages after it are not attempted.
_LAST_STAGE_BY_PIPELINE_MODE = {
    "audio": "voice_and_audio",
    "subtitles": "subtitles",
    "storyboard": "storyboard",
    "full": "video",
    "full_without_subtitles": "video",
}


class StandardExecutionCoordinator:
    """Coordinate the standard route through existing capabilities."""

    def __init__(
        self,
        pipeline_telemetry=None,
        own_photos_menus=None,
    ):
        self._pipeline_telemetry = (
            pipeline_telemetry
            or PipelineTelemetry()
        )
        # IMÁGENES «Mis fotos» (FOTOS): the menu that waits for the photos
        # (``wait(request, check)``); app/core/start.py gives the terminal's.
        self._own_photos_menus = own_photos_menus

    def run(
        self,
        route,
        subtitle_profile_key,
        operational_profile_key,
        config_manager,
        project,
        pipeline_start,
    ):
        """Run one typed standard route up to the last stage of its mode."""
        pipeline_mode = route.pipeline_mode
        visual_pipeline = route.visual_pipeline
        script_source = route.script_source
        music_category = route.music_category
        voice_config_id = route.voice_config_id
        overlays_mode = route.overlays_mode
        intro_outro_selection = route.intro_outro_plan
        stages = _stages_for(
            pipeline_mode
        )
        # IMÁGENES «Mis fotos» (FOTOS): its settings, checked before anything
        # is generated. With «Generar con IA» nothing changes.
        own_photos = None
        if route.own_photos:
            own_photos = load_image_source().own_photos
        # PROTAGONISTA, checked before anything is generated. With «Escena
        # según el guion» the builders are created with the arguments of
        # always. «Personaje aleatorio» (PRV) checks Kontext now and invents
        # the character once the script is ready.
        protagonist = (
            None
            if route.protagonist is None
            else load_protagonist().choose(route.protagonist)
        )
        new_protagonist_catalog = None
        if route.new_protagonist:
            new_protagonist_catalog = load_protagonist()
            new_protagonist_catalog.require_kontext()
        protagonist_options = (
            {}
            if protagonist is None
            else {"protagonist": protagonist}
        )
        # VOZ, checked before anything is generated: a cloned voice (CV1a)
        # stops here if its recording is missing, unreadable or too short.
        if route.cloned_voice is not None:
            _check_voice(config_manager)

        project.setup()

        ai_config = config_manager.get_ai_config()
        profile = config_manager.get_profile_config()

        builders = _required_builders(
            profile
        )
        own_photos_size = None
        own_photos_shape = None
        if own_photos is not None:
            own_photos_size = _final_image_size(profile)
            own_photos_shape = _photo_shape(own_photos, profile)
        render_subtitles = pipeline_mode != "full_without_subtitles"
        subtitle_profile = None

        if (
            render_subtitles
            and
            pipeline_mode in {
                "full",
                "subtitles",
                "storyboard",
            }
            and builders.get(
                "subtitles",
                False
            )
        ):
                subtitle_profile = config_manager.get_subtitle_profile_by_key(
                    require_subtitle_profile_key(
                        subtitle_profile_key
                    )
                )

        input_script_path = Path(
            "input/guion.txt"
        )

        input_topic_path = Path(
            "input/tema.txt"
        )

        output_script_path = (
            project.script_path()
        )
        storyboard_path = None
        images_manifest_path = None

        summary = PipelineSummary(
            project.project_name,
            include_visual_metrics=(
                pipeline_mode in {
                    "storyboard",
                    "full",
                    "full_without_subtitles",
                }
                and builders.get(
                    "storyboard",
                    False
                )
            ),
            include_media_duration=builders.get(
                "voice",
                False
            ),
            # A video made of I2V clips has scenes, not still images.
            still_images=visual_pipeline != "video",
        )
        telemetry_artifacts = _pipeline_telemetry_artifacts(
            project
        )
        if not render_subtitles:
            summary.add_detail(
                "Modo",
                "Proyecto completo sin subtítulos",
            )

        stage_times = {}

        # PRV: the seeds of the images, the portrait and the WAN clips, drawn
        # once for the whole run (or the fixed ones of the profile).
        # «Mis fotos» generates nothing: no seed.
        run_seeds = None
        if route.new_protagonist or (
            "images" in stages
            and builders.get(
                "images",
                False
            )
            and own_photos is None
        ):
            run_seeds = _draw_seeds(
                profile,
                summary,
            )

        voice_pacing = (
            _generated_script_pacing(config_manager)
            if script_source == "generated" and builders["script"]
            else None
        )
        script_options = {
            "builders": builders,
            "ai_config": ai_config,
            "profile": profile,
            "input_script_path": input_script_path,
            "input_topic_path": input_topic_path,
            "output_script_path": output_script_path,
            "source_mode": script_source,
            "voice_pacing": voice_pacing,
        }
        prepared_script, script_elapsed = self._pipeline_telemetry.measure_stage(
            ScriptOperation().execute,
            **script_options,
        )

        stage_times["Guion"] = (
            script_elapsed
        )
        script_text = prepared_script.text

        if new_protagonist_catalog is not None:
            protagonist, protagonist_elapsed = (
                self._pipeline_telemetry.measure_stage(
                    _invent_protagonist,
                    catalog=new_protagonist_catalog,
                    ai_config=ai_config,
                    script_text=script_text,
                    seed=run_seeds.image_base,
                    images_dir=project.images_dir(),
                )
            )
            protagonist_options = {"protagonist": protagonist}
            stage_times["Protagonista"] = (
                protagonist_elapsed
            )

        final_result = (
            output_script_path
        )
        voice_pauses = ()
        whisper_subtitle_path = None

        if (
            "voice_and_audio" in stages
            and builders.get(
                "voice",
                False
            )
        ):
            if voice_config_id is None and route.cloned_voice is None:
                raise ValueError(
                    "Generar la voz requiere voice_config_id o cloned_voice."
                )
            voice_builder = VoiceBuilder(config_manager=config_manager)
            voice_path, voice_elapsed = self._pipeline_telemetry.measure_stage(
                voice_builder.build,
                script_text,
                output_path=project.audio_path(),
            )

            stage_times["Voz"] = (
                voice_elapsed
            )
            voice_name = getattr(voice_builder, "last_voice_name", None)
            if voice_name is not None:
                summary.add_detail("Voz", voice_name)
            voice_pauses = _voice_pauses(
                voice_builder
            )

            if voice_pacing is not None:
                fit = self._fit_script_duration(
                    voice_builder=voice_builder,
                    script_options=script_options,
                    script_text=script_text,
                    target_seconds=require_int(
                        profile,
                        "duration",
                        "duration"
                    ),
                    voice_path=voice_path,
                    voice_pauses=voice_pauses,
                    stage_times=stage_times,
                    warnings=summary.warnings,
                    adjustment_allowed=not _length_already_corrected(
                        prepared_script
                    ),
                )
                script_text = fit.script_text
                voice_pauses = fit.voice_pauses

            final_result = voice_path

            audio_start = time.perf_counter()

            if music_category:
                try:
                    music_path = MusicSelector().select(
                        music_category
                    )
                except (FileNotFoundError, NotADirectoryError) as error:
                    raise create_missing_asset_error(
                        error, operation="Seleccionar música"
                    ) from error
            else:
                music_path = None

            final_audio_path = AudioMixer().build(
                voice_path=voice_path,
                music_path=music_path,
                output_path=project.final_audio_path(),
                project=project,
            )

            stage_times["Audio"] = (
                time.perf_counter()
                - audio_start
            )

            final_result = final_audio_path

        if (
            "subtitles" in stages
            and render_subtitles
            and builders.get(
            "subtitles",
            False
            )
        ):
            subtitles_start = (
                time.perf_counter()
            )

            subtitle_path = SubtitleBuilder().build(
                audio_path=project.audio_path(),
                output_path=project.subtitle_path(),
                voice_pauses=voice_pauses,
            )
            whisper_subtitle_path = subtitle_path

            optimizer_options = {
                "subtitle_profile": subtitle_profile,
                "render_fps": _required_render_fps(profile),
                "project": project,
            }
            optimized_subtitle_path = (
                SrtOptimizer(**optimizer_options).optimize(
                    canonical_content=script_text,
                )
            )

            stage_times["Subtítulos"] = (
                time.perf_counter()
                - subtitles_start
            )

            final_result = (
                optimized_subtitle_path
                or subtitle_path
            )

        if (
            "storyboard" in stages
            and builders.get(
                "storyboard",
                False
            )
        ):
            storyboard_builder = StoryboardBuilder(
                config_manager=config_manager,
                project=project,
                **protagonist_options,
            )
            storyboard_options = {
                "subtitle_path": whisper_subtitle_path,
                "voice_pauses": voice_pauses,
            }
            # «Mis fotos»: the scenes and their times, without asking Ollama
            # what each one shows.
            if own_photos is not None:
                storyboard_options["describe_scenes"] = False
            storyboard_path, storyboard_elapsed = (
                self._pipeline_telemetry.measure_stage(
                    storyboard_builder.build,
                    **storyboard_options,
                )
            )

            stage_times["Storyboard"] = (
                storyboard_elapsed
            )

            final_result = storyboard_path

        if (
            "images" in stages
            and builders.get(
                "images",
                False
            )
        ):
            image_quality = route.image_quality
            new_protagonist = route.new_protagonist
            decision = None
            if own_photos is not None:
                decision = self._wait_for_photos(
                    settings=own_photos,
                    shape=own_photos_shape,
                    project=project,
                    storyboard_path=(
                        storyboard_path
                        or project.storyboard_path()
                    ),
                    summary=summary,
                )

            if isinstance(decision, PhotosReady):
                width, height = own_photos_size
                images_manifest_path, images_elapsed = (
                    self._pipeline_telemetry.measure_stage(
                        build_own_photos_images,
                        photos=decision.photos,
                        scenes=read_scenes(
                            storyboard_path
                            or project.storyboard_path()
                        ),
                        project=project,
                        width=width,
                        height=height,
                        settings=own_photos,
                    )
                )
                summary.set_image_count_text(
                    own_photos.texts["summary_images"]
                )
            else:
                if decision is not None:
                    # «Volver» and «Generar con IA» in the waiting menu: the
                    # images are generated as if chosen at the start.
                    image_quality = decision.image_quality
                    new_protagonist = decision.protagonist.new_per_video
                    run_seeds = _draw_seeds(
                        profile,
                        summary,
                    )
                    protagonist = self._late_protagonist(
                        option=decision.protagonist,
                        ai_config=ai_config,
                        script_text=script_text,
                        seed=run_seeds.image_base,
                        project=project,
                        stage_times=stage_times,
                    )
                    protagonist_options = (
                        {}
                        if protagonist is None
                        else {"protagonist": protagonist}
                    )
                    storyboard_path, storyboard_elapsed = (
                        self._pipeline_telemetry.measure_stage(
                            StoryboardBuilder(
                                config_manager=config_manager,
                                project=project,
                                **protagonist_options,
                            ).build,
                            subtitle_path=whisper_subtitle_path,
                            voice_pauses=voice_pauses,
                        )
                    )
                    stage_times["Storyboard"] = (
                        stage_times.get("Storyboard", 0.0)
                        + storyboard_elapsed
                    )

                image_builder = ImageBuilder(
                    profile=profile,
                    project=project,
                    image_quality=image_quality,
                    seeds=run_seeds,
                    **protagonist_options,
                )
                images_manifest_path, images_elapsed = (
                    self._pipeline_telemetry.measure_stage(
                        image_builder.build
                    )
                )
                add_image_quality_detail(summary, image_builder)
                summary.add_detail(
                    "Protagonista",
                    _protagonist_detail(new_protagonist, protagonist),
                )

            stage_times["Imágenes"] = (
                images_elapsed
            )

            final_result = (
                images_manifest_path
            )

        if "video" in stages:
            video_builder_options = {
                "subtitle_profile": subtitle_profile,
                "overlays_mode": overlays_mode,
            }
            if not render_subtitles:
                video_builder_options["render_subtitles"] = False
            if intro_outro_selection is not None:
                video_builder_options[
                    "intro_outro_selection"
                ] = intro_outro_selection

            if visual_pipeline == "video":
                profile_key = operational_profile_key
                if (
                    isinstance(
                        profile_key,
                        OperationalProfileKey
                    )
                    and profile_key.component is ProfileComponent.GUION
                ):
                    profile_key = _resolve_single_video_operational_key(
                        config_manager.profile_resolver,
                        profile_key.format,
                    )
                video_clips_manifest_path, video_i2v_elapsed = (
                    self._pipeline_telemetry.measure_stage(
                        generate_video_clips,
                        storyboard_path=(
                            storyboard_path
                            or project.storyboard_path()
                        ),
                        images_manifest_path=(
                            images_manifest_path
                            or project.images_manifest_path()
                        ),
                        project=project,
                        profile_key=profile_key,
                        seeds=run_seeds,
                    )
                )

                stage_times["Clips de vídeo"] = (
                    video_i2v_elapsed
                )

                final_result = (
                    video_clips_manifest_path
                )

                video_path, video_elapsed = (
                    self._pipeline_telemetry.measure_stage(
                        build_public_video,
                        video_builder=VideoBuilder(
                            **video_builder_options,
                            config_manager=config_manager,
                            project=project,
                        ),
                        video_clips_manifest_path=(
                            video_clips_manifest_path
                        )
                    )
                )

                stage_times["Vídeo final"] = (
                    video_elapsed
                )

                final_result = video_path

            if (
                visual_pipeline != "video"
                and builders.get(
                    "video",
                    False
                )
            ):
                video_path, video_elapsed = (
                    self._pipeline_telemetry.measure_stage(
                        VideoBuilder(
                            **video_builder_options,
                            config_manager=config_manager,
                            project=project,
                        ).build
                    )
                )

                stage_times["Vídeo final"] = (
                    video_elapsed
                )

                final_result = video_path

        self._pipeline_telemetry.complete(
            summary=summary,
            stage_times=stage_times,
            pipeline_start=pipeline_start,
            artifacts=telemetry_artifacts,
        )

        return final_result

    def _wait_for_photos(
        self,
        *,
        settings,
        shape,
        project,
        storyboard_path,
        summary,
    ):
        """The waiting menu of «Mis fotos»: ``PhotosReady`` or ``GenerateInstead``.

        It writes the folder of the photos with its scenes file and waits for
        the owner. The wait is not a stage of the video: the summary gives it
        as a detail (the total time includes it).
        """
        scenes = read_scenes(
            storyboard_path
        )
        folder = (
            project.base_path
            / settings.folder
        )
        write_scenes_file(
            folder,
            scenes,
            settings,
        )
        if self._own_photos_menus is None:
            raise RuntimeError(
                "«Mis fotos» necesita el menú que espera las fotos."
            )
        wait_start = time.perf_counter()
        decision = self._own_photos_menus.wait(
            PhotosRequest(
                folder=folder.resolve(),
                count=len(scenes),
                shape=shape,
                scenes_file=settings.scenes_file,
            ),
            check=lambda: check_photos(
                folder,
                len(scenes),
                settings,
            ),
        )
        summary.add_detail(
            settings.text("wait_time"),
            TimeFormatter.format(
                time.perf_counter()
                - wait_start
            ),
        )
        return decision

    def _late_protagonist(
        self,
        *,
        option,
        ai_config,
        script_text,
        seed,
        project,
        stage_times,
    ):
        """PROTAGONISTA chosen after «Volver» in the waiting menu (or None)."""
        if option.new_per_video:
            catalog = load_protagonist()
            catalog.require_kontext()
            protagonist, elapsed = self._pipeline_telemetry.measure_stage(
                _invent_protagonist,
                catalog=catalog,
                ai_config=ai_config,
                script_text=script_text,
                seed=seed,
                images_dir=project.images_dir(),
            )
            stage_times["Protagonista"] = elapsed
            return protagonist
        if option.character_id is None:
            return None
        return load_protagonist().choose(option.character_id)

    def _fit_script_duration(
        self,
        *,
        voice_builder,
        script_options,
        script_text,
        target_seconds,
        voice_path,
        voice_pauses,
        stage_times,
        warnings,
        adjustment_allowed,
    ):
        """Measure a topic script's voice and ask once for an adjusted script."""

        def adjust_script(*, previous_script, measured_seconds, output_path):
            adjusted, elapsed = self._pipeline_telemetry.measure_stage(
                ScriptOperation().execute,
                **{
                    **script_options,
                    "output_script_path": output_path,
                    "adjustment": ScriptAdjustment(
                        previous_script=previous_script,
                        measured_seconds=measured_seconds,
                    ),
                },
            )
            stage_times["Guion"] += elapsed
            return adjusted.text

        def synthesize_voice(text, output_path):
            path, elapsed = self._pipeline_telemetry.measure_stage(
                voice_builder.build,
                text,
                output_path=output_path,
            )
            stage_times["Voz"] += elapsed
            return path, _voice_pauses(voice_builder)

        return ScriptDurationFit(
            measure_seconds=MediaProbe.get_duration,
            adjust_script=adjust_script,
            synthesize_voice=synthesize_voice,
            margin=script_duration_margin(script_options["ai_config"]),
            warnings=warnings,
        ).fit(
            script_text=script_text,
            target_seconds=target_seconds,
            script_path=script_options["output_script_path"],
            voice_path=voice_path,
            voice_pauses=voice_pauses,
            adjustment_allowed=adjustment_allowed,
        )


def _protagonist_detail(new_protagonist, protagonist):
    """PROTAGONISTA in the summary: the menu option, and who for a person.

    «Escena según el guion»; «Personaje aleatorio · <who Ollama invented>»;
    «Mis personajes · <the saved character>». Texts: config/protagonist.json.
    """
    catalog = load_protagonist()
    if protagonist is None:
        return catalog.label(MENU_NONE)
    kind = MENU_NEW_PER_VIDEO if new_protagonist else MENU_CHARACTERS
    return f"{catalog.label(kind)} · {protagonist.character.display_name}"


def _draw_seeds(profile, summary):
    """The seeds of the run (PRV), in the record and in the summary."""
    run_seeds = resolve_run_seeds(
        profile
    )
    ProgressLogger.info(
        f"Semilla del vídeo: {run_seeds.describe()}"
    )
    summary.add_detail(
        "Semilla",
        run_seeds.describe(),
    )
    return run_seeds


def _final_image_size(profile):
    """Width and height of the images of the video (``video_style``)."""
    video_style = require_mapping(
        profile,
        "video_style",
        "video_style"
    )
    return (
        require_int(video_style, "width", "video_style.width"),
        require_int(video_style, "height", "video_style.height"),
    )


def _photo_shape(settings, profile):
    """Words of «Mete N fotos …» for the orientation of the profile's format."""
    profile_format = require_text(
        profile,
        "format",
        "format"
    ).lower()
    orientation = FormatCatalog().orientation(profile_format)
    if orientation is None:
        raise create_operational_error(
            family="CONFIG",
            user_message=(
                f"El formato «{profile_format}» no declara su orientación "
                "(«orientation») en config/formats.json: sin ella no se sabe "
                "cómo tienen que ser las fotos."
            ),
            recommended_action=(
                "Declare en el formato «orientation»: «portrait» o «landscape»."
            ),
            operation="Preparar mis fotos",
            resource="config/formats.json",
        )
    return settings.photo_shape(orientation)


def _invent_protagonist(*, catalog, ai_config, script_text, seed, images_dir):
    """«Personaje aleatorio»: the character Ollama invents, saved."""
    start = time.perf_counter()
    ProgressLogger.start(
        "INVENTANDO EL PERSONAJE"
    )
    character = NewProtagonistWriter(
        ai_config,
        catalog,
    ).write(
        script_text,
        seed=seed,
    )
    choice = catalog.choose_new(
        character
    )
    card_path = save_card(
        character,
        images_dir,
    )
    ProgressLogger.info(
        f"{catalog.label(MENU_NEW_PER_VIDEO)}: {character.display_name}"
    )
    ProgressLogger.detail(
        f"Ficha: {character.description}"
    )
    ProgressLogger.detail(
        f"Ficha guardada: {card_path}"
    )
    ProgressLogger.finish(
        "Finalizado",
        time.perf_counter() - start,
    )
    return choice


def _length_already_corrected(prepared_script):
    """True when Ollama already fixed the script's length before the voice."""
    metadata = getattr(prepared_script, "metadata", None)
    return bool(getattr(metadata, "length_corrected", False))


def _voice_pauses(voice_builder):
    """Silences the backend wrote into the last voice, as (start, end) seconds."""
    return tuple(
        (pause.start_seconds, pause.end_seconds)
        for pause in getattr(voice_builder, "last_pauses", ())
    )


def _stages_for(pipeline_mode):
    """Return the stages one pipeline mode runs, in execution order."""
    last_stage = _LAST_STAGE_BY_PIPELINE_MODE[pipeline_mode]
    return _STAGES[:_STAGES.index(last_stage) + 1]


def _resolve_single_video_operational_key(profile_resolver, profile_format):
    """Resolve the only applicable VIDEO operational identity for I2V."""
    candidates = []
    candidates.extend(
        descriptor.key
        for descriptor in profile_resolver.discover_operational_profiles(
            ProfileComponent.VIDEO,
            profile_format,
        )
    )
    if not candidates:
        raise FileNotFoundError(
            "No existe un perfil operacional VIDEO para el formato: "
            f"{profile_format}."
        )
    if len(candidates) > 1:
        raise ValueError(
            "La identidad operacional VIDEO es ambigua para el formato: "
            f"{profile_format}."
        )
    return candidates[0]


def _check_voice(config_manager):
    """Load the chosen voice now (a cloned voice checks its recording)."""
    try:
        config_manager.get_tts_voice_configuration()
    except TtsVoiceConfigurationError as error:
        raise create_operational_error(
            family="CONFIG",
            user_message=f"La configuración de la voz no es válida: {error}",
            recommended_action=(
                "Corrige el documento de la voz o elige otra voz en el menú VOZ."
            ),
            operation="Preparar la voz",
        ) from error


def _generated_script_pacing(config_manager):
    """Reading rate of the selected voice, required to size a topic script."""
    try:
        configuration = config_manager.get_tts_voice_configuration()
    except TtsVoiceConfigurationError as error:
        raise create_operational_error(
            family="CONFIG",
            user_message=f"La configuración de la voz no es válida: {error}",
            recommended_action=(
                "Corrige el documento de la voz en config/voice_configs/."
            ),
            operation="Preparar el guion",
        ) from error
    if configuration.pacing is None:
        raise create_operational_error(
            family="CONFIG",
            user_message=(
                f"La voz «{configuration.display_name}» no declara su ritmo "
                "(«pacing»), que hace falta para calcular la extensión de un "
                "guion generado por tema."
            ),
            recommended_action=(
                "Añade a su documento en config/voice_configs/ el bloque "
                "«pacing» con «letters_per_second» y «words_per_second» "
                "medidos con esa voz."
            ),
            operation="Preparar el guion",
            technical_metadata={
                "voice_id": configuration.voice.voice_id,
            },
        )
    return configuration.pacing


def _required_builders(profile):
    builders = require_mapping(
        profile,
        "builders",
        "builders"
    )
    required_names = (
        "script",
        "voice",
        "subtitles",
        "storyboard",
        "images",
        "video",
    )
    return {
        name: require_bool(
            builders,
            name,
            f"builders.{name}"
        )
        for name in required_names
    }


def _required_render_fps(profile):
    video_style = require_mapping(
        profile,
        "video_style",
        "video_style"
    )
    fps = require_int(
        video_style,
        "fps",
        "video_style.fps"
    )
    if fps <= 0:
        raise ValueError(
            "La configuración video_style.fps debe ser "
            "superior a cero."
        )
    return fps


def _pipeline_telemetry_artifacts(
    project,
):
    return PipelineTelemetryArtifacts(
        storyboard_path=project.storyboard_path(),
        images_manifest_path=project.images_manifest_path(),
        final_audio_path=project.final_audio_path(),
        audio_path=project.audio_path(),
    )
