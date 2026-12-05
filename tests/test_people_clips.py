"""Scenes with people in Video (J2): larger WAN size and the still-zoom plan B."""

import json
from pathlib import Path
import subprocess
from unittest.mock import Mock, patch

from PIL import Image
import pytest

from app.modules.images.run_seeds import RunSeeds
from app.modules.video_component import clip_batch
from app.modules.video_component.people_clips import (
    OUT_OF_MEMORY_CATEGORY,
    PeopleClips,
    PeopleClipSettings,
    StillZoomSettings,
    load_people_clip_settings,
)
from app.shared.operational_error import create_operational_error
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent
from app.shared.profile_resolver import ProfileResolver


SETTINGS = PeopleClipSettings(
    width=64,
    height=112,
    fallback=StillZoomSettings(internal_scale=2, zoom_amount=0.08, fps=10),
)
CUES = ("woman", "people")


def _profile(people=None):
    video_component = {
        "generation": {"width": 32, "height": 56},
        "frames": 9,
        "fps": 6,
        "seed_mode": "fixed",
        "seed": 3,
        "sampling": {"steps": 2, "cfg": 5.0, "sampler": "uni_pc", "scheduler": "simple"},
    }
    if people is not None:
        video_component["people"] = people
    return {"format": "vertical", "video_component": video_component}


def _people_block():
    return {
        "generation": {"width": 64, "height": 112},
        "out_of_memory_fallback": {"internal_scale": 2, "zoom_amount": 0.08, "fps": 10},
    }


def _wan_error(category):
    return create_operational_error(
        family="EXTERNAL_SERVICE",
        user_message="ComfyUI no pudo generar el clip de video solicitado.",
        recommended_action="dummy",
        operation="Generar video I2V con ComfyUI",
        technical_metadata={"category": category},
    )


# --- settings ------------------------------------------------------------------


def test_the_vertical_wan_profile_declares_the_people_size_and_plan_b():
    profile = ProfileResolver().load_video_component(
        OperationalProfileKey(ProfileComponent.VIDEO, "vertical", "video_vertical")
    )

    settings = load_people_clip_settings(profile)

    assert (settings.width, settings.height) == (576, 1024)
    assert settings.fallback == StillZoomSettings(internal_scale=4, zoom_amount=0.08, fps=30)


def test_without_a_people_block_nothing_changes():
    assert load_people_clip_settings(_profile()) is None


@pytest.mark.parametrize(
    ("people", "label"),
    [
        ("dummy", "people"),
        ({"out_of_memory_fallback": {}}, "people.generation"),
        ({"generation": {"width": 1, "height": 1}}, "people.out_of_memory_fallback"),
        ({**_people_block(), "generation": {"width": 0, "height": 1}}, "people.generation.width"),
        (
            {**_people_block(), "out_of_memory_fallback": {"internal_scale": 2, "fps": 10}},
            "people.out_of_memory_fallback.zoom_amount",
        ),
    ],
)
def test_a_wrong_people_block_names_the_wrong_key(people, label):
    with pytest.raises(ValueError, match=f"Parámetro de vídeo inválido: {label}\\."):
        load_people_clip_settings(_profile(people))


# --- who is in the scene -----------------------------------------------------


def test_a_scene_has_people_when_marked_or_when_it_names_a_person():
    people = PeopleClips(SETTINGS, cues=CUES)

    assert people.shows_people({"uses_protagonist": True, "visible_subject": "a lake"})
    assert people.shows_people({"visible_subject": "A Woman walking"})
    assert people.shows_people({"filmable_interpretation": "crowded, people everywhere."})
    assert not people.shows_people({"visible_subject": "a lake", "uses_protagonist": False})
    assert not people.shows_people({"visible_subject": "womanless street"})


def test_the_repository_cues_come_from_the_image_rules():
    people = PeopleClips(SETTINGS)

    assert "woman" in people.cues and "people" in people.cues


def test_the_people_size_replaces_only_the_generation_size():
    overrides = {"generation_width": 32, "generation_height": 56, "frames": 9}

    sized = PeopleClips(SETTINGS, cues=CUES).apply_size(overrides)

    assert sized == {"generation_width": 64, "generation_height": 112, "frames": 9}
    assert overrides["generation_width"] == 32


def test_only_an_out_of_memory_wan_error_is_plan_b():
    assert PeopleClips.is_out_of_memory(_wan_error(OUT_OF_MEMORY_CATEGORY))
    assert not PeopleClips.is_out_of_memory(_wan_error("EXECUTION_ERROR"))
    assert not PeopleClips.is_out_of_memory(RuntimeError(OUT_OF_MEMORY_CATEGORY))


# --- plan B --------------------------------------------------------------------


def test_plan_b_renders_the_image_with_a_soft_zoom_as_long_as_the_wan_clip(tmp_path):
    image = tmp_path / "scene_001.png"
    Image.new("RGB", (32, 56), (90, 120, 150)).save(image)
    output = tmp_path / "clips" / "scene_001.mp4"
    overrides = {"frames": 9, "fps": 6, "profile_name": "dummy_profile"}

    result = PeopleClips(SETTINGS, cues=CUES).still_zoom_clip(
        source_image=image,
        output_path=output,
        image_size=(32, 56),
        overrides=overrides,
    )

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
            "-show_entries", "stream=width,height,nb_read_frames,r_frame_rate",
            "-of", "json", str(output),
        ],
        capture_output=True, text=True, check=True,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"]) == (32, 56)
    assert stream["r_frame_rate"] == "10/1"
    assert int(stream["nb_read_frames"]) == 15
    assert result.output_clip == output
    assert (result.frames, result.fps, result.duration_seconds) == (15, 10.0, 1.5)
    assert (result.backend, result.model, result.motion_level) == ("ffmpeg", "zoompan", "still")
    assert len(result.fingerprint) == 64


def test_plan_b_zoom_starts_at_one_and_uses_the_declared_amount_and_scale(tmp_path):
    output = tmp_path / "scene_002.mp4"
    runner = Mock()
    runner.run.side_effect = lambda command: output.write_bytes(b"clip")

    PeopleClips(SETTINGS, cues=CUES, runner=runner).still_zoom_clip(
        source_image=tmp_path / "scene_002.png",
        output_path=output,
        image_size=(32, 56),
        overrides={"frames": 12, "fps": 6, "profile_name": "dummy_profile"},
    )

    command = runner.run.call_args.args[0]
    video_filter = command[command.index("-vf") + 1]
    assert command[:3] == ["ffmpeg", "-y", "-v"]
    assert "scale=64:112" in video_filter
    assert "z='1+0.0+0.08*(" in video_filter
    assert video_filter.endswith("scale=32:56:flags=lanczos")
    assert command[command.index("-frames:v") + 1] == "20"


# --- clip batch ------------------------------------------------------------------


class _Result:
    def __init__(self, output_clip):
        self.output_clip = output_clip


class _Builder:
    def __init__(self, error_for=()):
        self.error_for = error_for
        self.sizes = {}
        self.seeds = {}

    def generate_clip(self, source_path=None, output_dir=None, output_name="clip.mp4",
                      storyboard_scene=None, **overrides):
        number = storyboard_scene.scene_number
        self.sizes[number] = (overrides["generation_width"], overrides["generation_height"])
        self.seeds[number] = overrides["seed"]
        if number in self.error_for:
            raise self.error_for[number]
        output_clip = Path(output_dir) / output_name
        output_clip.write_bytes(b"clip")
        return _Result(output_clip)


class _Project:
    def __init__(self, base_path):
        self.base_path = base_path


def _run_batch(tmp_path, builder, people_clips, profile, seeds=None):
    scenes, images = [], []
    subjects = {1: "a woman by the window", 2: "a foggy city", 3: "a lake"}
    for number, subject in subjects.items():
        image = tmp_path / f"scene_{number:03d}.png"
        image.write_bytes(b"png")
        scenes.append({
            "scene": number, "text": "texto", "visible_subject": subject,
            "visible_action": "dummy", "visible_environment": "dummy",
            "filmable_interpretation": "dummy image",
            "uses_protagonist": number == 3,
        })
        images.append({"scene": number, "image": str(image), "width": 32, "height": 56})
    storyboard = tmp_path / "storyboard.json"
    storyboard.write_text(json.dumps(scenes), encoding="utf-8")
    manifest = tmp_path / "images_manifest.json"
    manifest.write_text(json.dumps(images), encoding="utf-8")
    entries = []

    def record(result, storyboard_scene, image_entry):
        entries.append((storyboard_scene.scene_number, result))
        return {}

    with patch.object(clip_batch, "load_video_component_parameters", return_value=profile), \
            patch.object(clip_batch, "_build_video_clip_manifest_entry", side_effect=record):
        clip_batch.generate_video_clips(
            storyboard_path=storyboard,
            images_manifest_path=manifest,
            project=_Project(tmp_path / "project"),
            video_builder=builder,
            profile_key="unused",
            people_clips=people_clips,
            seeds=seeds,
        )
    return entries


def test_with_a_drawn_run_seed_the_clip_of_scene_n_takes_seed_plus_n(tmp_path):
    builder = _Builder()

    _run_batch(
        tmp_path,
        builder,
        None,
        _profile(),
        seeds=RunSeeds(mode="random", image_base=100, retry_base=100),
    )

    assert builder.seeds == {1: 101, 2: 102, 3: 103}


@pytest.mark.parametrize("seeds", [None, RunSeeds(mode="fixed", image_base=100)])
def test_without_a_drawn_seed_wan_keeps_the_seed_of_its_profile(tmp_path, seeds):
    builder = _Builder()

    _run_batch(tmp_path, builder, None, _profile(), seeds=seeds)

    assert builder.seeds == {1: 3, 2: 3, 3: 3}


def test_scenes_with_people_use_the_people_size_and_the_rest_the_usual_one(tmp_path):
    builder = _Builder()

    _run_batch(tmp_path, builder, PeopleClips(SETTINGS, cues=CUES), _profile(_people_block()))

    assert builder.sizes == {1: (64, 112), 2: (32, 56), 3: (64, 112)}


def test_a_profile_without_people_keeps_every_scene_at_the_usual_size(tmp_path):
    builder = _Builder()

    _run_batch(tmp_path, builder, None, _profile())

    assert builder.sizes == {1: (32, 56), 2: (32, 56), 3: (32, 56)}


def test_out_of_memory_in_a_scene_with_people_goes_to_plan_b(tmp_path, capsys):
    builder = _Builder(error_for={3: _wan_error(OUT_OF_MEMORY_CATEGORY)})
    people = PeopleClips(SETTINGS, cues=CUES)
    people.still_zoom_clip = Mock(return_value="plan b result")

    entries = _run_batch(tmp_path, builder, people, _profile(_people_block()))

    assert entries[2] == (3, "plan b result")
    kwargs = people.still_zoom_clip.call_args.kwargs
    assert kwargs["image_size"] == (32, 56)
    assert kwargs["output_path"] == tmp_path / "project" / "video_clips" / "scene_003.mp4"
    assert (kwargs["overrides"]["generation_width"], kwargs["overrides"]["frames"]) == (64, 9)
    assert "WAN se quedó sin memoria a 64x112" in capsys.readouterr().out


def test_other_wan_errors_and_scenes_without_people_still_stop_the_run(tmp_path):
    people = PeopleClips(SETTINGS, cues=CUES)
    people.still_zoom_clip = Mock()

    with pytest.raises(Exception, match="ComfyUI no pudo generar"):
        _run_batch(
            tmp_path,
            _Builder(error_for={1: _wan_error("EXECUTION_ERROR")}),
            people,
            _profile(_people_block()),
        )
    with pytest.raises(Exception, match="ComfyUI no pudo generar"):
        _run_batch(
            tmp_path,
            _Builder(error_for={2: _wan_error(OUT_OF_MEMORY_CATEGORY)}),
            people,
            _profile(_people_block()),
        )
    people.still_zoom_clip.assert_not_called()
