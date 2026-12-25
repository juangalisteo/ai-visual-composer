import unittest

from app.core.prompt_engine import PromptEngine
from app.modules.storyboard.storyboard_composer import StoryboardComposer
from app.modules.storyboard.storyboard_validator import StoryboardValidator


class StoryboardVisualTruthSourceTest(unittest.TestCase):

    def test_storyboard_prompt_requests_visual_truth_2_contract(self):
        prompt = PromptEngine().build_storyboard_prompt(
            scenes=[
                {
                    "scene": 1,
                    "text": "Una persona entrega una llave antigua.",
                }
            ],
            profile={
                "tone": "modo_conciencia",
                "format": "vertical",
            },
        )

        self.assertIn(
            "Visual Truth 2.0",
            prompt,
        )
        self.assertIn(
            '"visible_subject"',
            prompt,
        )
        self.assertIn(
            '"filmable_interpretation"',
            prompt,
        )
        self.assertNotIn(
            "visual_idea",
            prompt,
        )

    def test_validator_accepts_visual_truth_without_obsolete_field(self):
        validated = StoryboardValidator().validate(
            visual_scenes=[
                {
                    "scene": "1",
                    "visible_subject": "persona adulta con abrigo oscuro",
                    "visible_action": "entrega una llave antigua",
                    "visible_environment": "habitacion silenciosa",
                    "time_context": "noche",
                    "key_objects": [
                        "llave antigua",
                        "",
                        None,
                    ],
                    "spatial_relationships": (
                        "la llave queda entre ambas manos",
                    ),
                    "continuity_links": [
                        "misma llave de la escena anterior",
                    ],
                    "abstract_source": "confianza transferida",
                    "filmable_interpretation": (
                        "una llave antigua cambia de manos en silencio"
                    ),
                    "visual_constraints": "sin texto legible",
                    "visual_truth_status": " structured ",
                }
            ],
            expected_scene_count=1,
        )

        self.assertNotIn(
            "visual_idea",
            validated[0],
        )
        self.assertEqual(
            (
                "llave antigua",
            ),
            validated[0]["key_objects"],
        )
        self.assertEqual(
            (
                "sin texto legible",
            ),
            validated[0]["visual_constraints"],
        )
        self.assertEqual(
            "structured",
            validated[0]["visual_truth_status"],
        )

    def test_validator_rejects_scenes_without_visual_truth(self):
        with self.assertRaisesRegex(
            ValueError,
            "visible_subject",
        ):
            StoryboardValidator().validate(
                visual_scenes=[
                    {
                        "scene": 1,
                    }
                ],
                expected_scene_count=1,
            )

    def test_composer_preserves_visual_truth_without_legacy_field(self):
        scenes = StoryboardComposer().compose(
            base_scenes=[
                {
                    "scene": 1,
                    "text": "Una persona entrega una llave.",
                }
            ],
            visual_scenes=[
                {
                    "scene": 1,
                    "visible_subject": "persona adulta",
                    "visible_action": "entrega una llave antigua",
                    "visible_environment": "biblioteca privada",
                    "time_context": "amanecer",
                    "key_objects": (
                        "llave antigua",
                    ),
                    "spatial_relationships": (
                        "las manos se encuentran sobre la mesa",
                    ),
                    "continuity_links": (
                        "misma persona",
                    ),
                    "abstract_source": "umbral de responsabilidad",
                    "filmable_interpretation": (
                        "una llave antigua se entrega con solemnidad"
                    ),
                    "visual_constraints": (
                        "sin texto legible",
                    ),
                    "visual_truth_status": "structured",
                }
            ],
            scene_durations=[3.25],
        )

        self.assertEqual(
            "persona adulta",
            scenes[0]["visible_subject"],
        )
        self.assertEqual(
            "biblioteca privada",
            scenes[0]["visible_environment"],
        )
        self.assertEqual(
            (
                "llave antigua",
            ),
            scenes[0]["key_objects"],
        )
        self.assertNotIn(
            "visual_idea",
            scenes[0],
        )


if __name__ == "__main__":
    unittest.main()
