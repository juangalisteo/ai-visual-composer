import json
import shutil
import tempfile
import unittest
from pathlib import Path

from app.shared.profile_identity import (
    OperationalProfileKey,
    ProfileComponent,
)
from app.shared.profile_resolver import ProfileResolver


class ProfileTreePhase2Test(unittest.TestCase):

    COMPONENT_PATHS = {
        "guion_vertical": Path(
            "config/profiles/guion/vertical/"
            "perfil_guion_vertical.json"
        ),
        "guion_horizontal": Path(
            "config/profiles/guion/horizontal/"
            "perfil_guion_horizontal.json"
        ),
        "studio_vertical": Path(
            "config/profiles/studio/vertical/"
            "perfil_studio_vertical.json"
        ),
        "studio_horizontal": Path(
            "config/profiles/studio/horizontal/"
            "perfil_studio_horizontal.json"
        ),
    }

    BASE_IDENTITIES = {
        "guion_vertical": ("guion", "vertical", "guion_vertical"),
        "guion_horizontal": ("guion", "horizontal", "guion_horizontal"),
        "studio_vertical": ("studio", "vertical", "studio_vertical"),
        "studio_horizontal": ("studio", "horizontal", "studio_horizontal"),
    }

    REMOVED_LEGACY_PATHS = (
        Path("config/profiles/guion/vertical.json"),
        Path("config/profiles/guion/horizontal.json"),
        Path("config/profiles/vertical/modo_conciencia.json"),
        Path("config/profiles/horizontal/modo_conciencia.json"),
        Path("config/profiles/diseno"),
    )

    def test_component_tree_contains_distinct_regular_files(self):
        paths = tuple(self.COMPONENT_PATHS.values())

        self.assertEqual(len(paths), len(set(paths)))
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
                self.assertFalse(path.is_symlink())

    def test_removed_legacy_profile_paths_do_not_exist(self):
        for path in self.REMOVED_LEGACY_PATHS:
            with self.subTest(path=path):
                self.assertFalse(path.exists())

    def test_base_profiles_declare_their_structural_identity(self):
        for profile_id, expected in self.BASE_IDENTITIES.items():
            with self.subTest(profile_id=profile_id):
                path = self.COMPONENT_PATHS[profile_id]
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(expected[0], data["component"])
                self.assertEqual(expected[1], data["format"])
                self.assertEqual(expected[2], data["profile_id"])

    def test_component_profiles_can_diverge_independently(self):
        guion_source = self.COMPONENT_PATHS["guion_vertical"]
        studio_source = self.COMPONENT_PATHS["studio_vertical"]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            guion_copy = root / "guion.json"
            studio_copy = root / "studio.json"
            shutil.copyfile(guion_source, guion_copy)
            shutil.copyfile(studio_source, studio_copy)
            original_studio = studio_copy.read_bytes()

            guion_copy.write_bytes(guion_copy.read_bytes() + b"\n")

            self.assertNotEqual(guion_copy.read_bytes(), studio_copy.read_bytes())
            self.assertEqual(original_studio, studio_copy.read_bytes())

    def test_format_profiles_can_diverge_independently(self):
        vertical_source = self.COMPONENT_PATHS["guion_vertical"]
        horizontal_source = self.COMPONENT_PATHS["guion_horizontal"]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vertical_copy = root / "vertical.json"
            horizontal_copy = root / "horizontal.json"
            shutil.copyfile(vertical_source, vertical_copy)
            shutil.copyfile(horizontal_source, horizontal_copy)
            original_horizontal = horizontal_copy.read_bytes()

            vertical_copy.write_bytes(vertical_copy.read_bytes() + b"\n")

            self.assertNotEqual(
                vertical_copy.read_bytes(),
                horizontal_copy.read_bytes(),
            )
            self.assertEqual(original_horizontal, horizontal_copy.read_bytes())

    def test_profile_resolver_uses_component_scoped_paths(self):
        resolver = ProfileResolver()

        for component in ProfileComponent:
            for profile_format in ("horizontal", "vertical"):
                profile_key = OperationalProfileKey(
                    component,
                    profile_format,
                    f"{component.value}_{profile_format}",
                )
                with self.subTest(profile_id=profile_key.profile_id):
                    self.assertEqual(
                        self.COMPONENT_PATHS[profile_key.profile_id],
                        resolver.resolve_operational(profile_key),
                    )

    def test_unimplemented_video_srt_profile_family_does_not_exist(self):
        self.assertFalse(Path("config/profiles/video_srt").exists())


if __name__ == "__main__":
    unittest.main()
