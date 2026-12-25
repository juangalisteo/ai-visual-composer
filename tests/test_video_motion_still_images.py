"""Zoom and pan (``video_style.motion``) of the images of the montage."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.modules.video.config.loaders.motion_loader import MotionConfigLoader
from app.modules.video.motion.motion_builder import MotionBuilder
from app.modules.video.video_component_factory import VideoComponentFactory
from app.modules.video.video_config import VideoConfigLoader
from app.shared.profile_identity import OperationalProfileKey, ProfileComponent
from app.shared.profile_resolver import ProfileResolver


FORMATS = ("vertical", "horizontal")
def _profile(component, profile_format):
    return ProfileResolver().load_operational(
        OperationalProfileKey(
            component,
            profile_format,
            f"{component.value}_{profile_format}",
        )
    )


def _load(profile):
    return VideoConfigLoader(
        subtitle_profile=None,
        config_manager=SimpleNamespace(
            get_profile_config=lambda: deepcopy(profile),
        ),
    ).load(render_subtitles=False)


@pytest.mark.parametrize("profile_format", FORMATS)
def test_the_montage_requires_motion(profile_format):
    profile = _profile(ProfileComponent.GUION, profile_format)

    del profile["video_style"]["motion"]

    with pytest.raises(ValueError, match="video_style.motion"):
        _load(profile)


@pytest.mark.parametrize("profile_format", FORMATS)
def test_the_profiles_keep_their_motion(profile_format):
    profile = _profile(ProfileComponent.GUION, profile_format)

    config = _load(profile)

    assert config.motion == MotionConfigLoader().load(profile)
    assert config.motion.enabled is True


def test_with_motion_settings_the_motion_builder_uses_them():
    motion = MotionConfigLoader().load(
        _profile(ProfileComponent.GUION, "vertical")
    )

    components = VideoComponentFactory().create(
        SimpleNamespace(
            motion=motion,
            overlays=SimpleNamespace(),
            visual_effects=SimpleNamespace(),
        )
    )

    assert isinstance(components.motion_builder, MotionBuilder)
    assert components.motion_builder.config is motion
