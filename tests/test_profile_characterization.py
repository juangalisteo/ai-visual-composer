import json
import unittest
from pathlib import Path

from app.modules.video.video_config import VideoConfigLoader
from app.shared.config_manager import ConfigManager
from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.profile_resolver import ProfileResolver
from app.shared.subtitle_profile_identity import SubtitleProfileKey
from app.shared.subtitle_profile_resolver import SubtitleProfileResolver


OPERATIONAL_PROFILE_IDS = {
    (ProfileComponent.GUION, "vertical"): "guion_vertical",
    (ProfileComponent.GUION, "horizontal"): "guion_horizontal",
}

OFFICIAL_SUBTITLE_PROFILES = {
    (ProfileComponent.GUION, "vertical"): (
        "estandar",
        "subtitulo_guion_vertical_palabra_por_palabra",
    ),
    (ProfileComponent.GUION, "horizontal"): ("aivc", "aivc_modo_estandar"),
}


def _profile_key(component, profile_format):
    return OperationalProfileKey(
        component,
        profile_format,
        OPERATIONAL_PROFILE_IDS[(component, profile_format)],
    )


def _official_subtitle_key(profile_key):
    family, profile_id = OFFICIAL_SUBTITLE_PROFILES[
        (profile_key.component, profile_key.format)
    ]
    return SubtitleProfileKey(
        profile_key.component,
        profile_key.format,
        profile_id,
        family,
    )


def _operational_key(profile_key):
    return OperationalProfileKey(
        profile_key.component,
        profile_key.format,
        profile_key.profile_id,
    )


class ProfileCharacterizationTest(unittest.TestCase):
    RUNTIME_COMPONENTS = (
        ProfileComponent.GUION,
    )

    FORMAT_EXPECTATIONS = {
        "vertical": {
            "format": "vertical",
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "subtitle_config": "word_by_word",
            "subtitle_font": "unisans",
            "subtitle_size": 14,
            "subtitle_margin": 55,
            "subtitle_offset": -0.06,
        },
        "horizontal": {
            "format": "horizontal",
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "subtitle_config": "single_line",
            "subtitle_font": "poppins semibold",
            "subtitle_size": 28,
            "subtitle_margin": 19,
            "subtitle_offset": 0.0,
        },
    }

    def setUp(self):
        self.resolver = ProfileResolver()
        self.subtitle_resolver = SubtitleProfileResolver()

    def test_guion_profiles_keep_effective_behavior(self):
        for component in self.RUNTIME_COMPONENTS:
            for profile_format, expected in self.FORMAT_EXPECTATIONS.items():
                with self.subTest(
                    component=component.value, profile_format=profile_format
                ):
                    profile_key = _profile_key(component, profile_format)
                    profile = self.resolver.load_operational(
                        _operational_key(profile_key)
                    )
                    video_style = profile["video_style"]
                    subtitle_profile = self._config_manager(
                        profile_key
                    ).get_subtitle_profile_by_key(_official_subtitle_key(profile_key))
                    subtitles = subtitle_profile.render_style

                    self.assertEqual(profile_format, profile["format"])
                    self.assertEqual(expected["format"], profile["format"])
                    self.assertNotIn("resolution", profile)
                    self.assertEqual(expected["width"], video_style["width"])
                    self.assertEqual(expected["height"], video_style["height"])
                    self.assertEqual(expected["fps"], video_style["fps"])
                    self.assertNotIn("subtitle_config", profile)
                    self.assertNotIn("subtitles", video_style)
                    self.assertEqual(expected["subtitle_font"], subtitles["font"])
                    self.assertEqual(expected["subtitle_size"], subtitles["font_size"])
                    self.assertEqual(expected["subtitle_margin"], subtitles["margin_v"])
                    self.assertEqual(expected["subtitle_offset"], subtitles["offset"])
                    # The scene duration belongs to the format
                    # (config/formats.json), not to the profile.
                    self.assertNotIn("storyboard", video_style)
                    self.assertEqual("scene", video_style["overlays"]["repeat_mode"])
                    self.assertEqual("slow", profile["video"]["preset"])
                    self.assertEqual(16, profile["video"]["crf"])

    def test_official_subtitle_configuration_is_unified_and_equivalent(self):
        for profile_format, expected in self.FORMAT_EXPECTATIONS.items():
            with self.subTest(profile_format=profile_format):
                profile_key = _profile_key(ProfileComponent.GUION, profile_format)
                subtitle_profile = self._config_manager(
                    profile_key
                ).get_subtitle_profile_by_key(_official_subtitle_key(profile_key))

                self.assertEqual(
                    expected["subtitle_config"], subtitle_profile.cue_policy["mode"]
                )
                self.assertEqual(
                    expected["subtitle_config"], subtitle_profile.cue_policy["mode"]
                )

    def test_runtime_objects_are_consistent_with_structured_identity(self):
        for profile_format, expected in self.FORMAT_EXPECTATIONS.items():
            with self.subTest(profile_format=profile_format):
                profile_key = _profile_key(ProfileComponent.GUION, profile_format)

                config = self._config_manager(profile_key)
                identity_profile = config.get_profile_config()
                subtitle_profile = config.get_subtitle_profile_by_key(
                    _official_subtitle_key(profile_key)
                )
                identity_video = VideoConfigLoader(
                    subtitle_profile=subtitle_profile,
                    config_manager=config,
                ).load()

                self.assertEqual(
                    self.resolver.load_operational(_operational_key(profile_key)),
                    identity_profile,
                )
                self.assertEqual(expected["width"], identity_video.width)
                self.assertEqual(expected["height"], identity_video.height)

    def _config_manager(self, profile_key):
        return ConfigManager(operational_profile_key=_operational_key(profile_key))

    def _load(self, path):
        return json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
