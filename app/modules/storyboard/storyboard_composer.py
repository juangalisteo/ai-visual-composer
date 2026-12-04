class StoryboardComposer:

    def compose(
        self,
        base_scenes,
        visual_scenes,
        scene_durations
    ):
        """Join each base scene with its Visual Truth and its duration.

        ``scene_durations`` holds one duration in seconds per base scene,
        in the same order.
        """
        if len(scene_durations) != len(base_scenes):
            raise ValueError(
                "Cada escena necesita su duración."
            )

        visual_truth_by_scene = {
            item["scene"]: item
            for item in visual_scenes
        }

        final_scenes = []

        for base_scene, scene_duration in zip(
            base_scenes,
            scene_durations
        ):
            scene_number = (
                base_scene["scene"]
            )

            if scene_number not in visual_truth_by_scene:
                raise ValueError(
                    f"Falta Visual Truth "
                    f"de la escena {scene_number}."
                )

            visual_truth = visual_truth_by_scene[
                scene_number
            ]

            final_scene = {
                "scene": scene_number,
                "text": base_scene["text"],
                "duration": round(
                    scene_duration,
                    3
                ),
                "visible_subject": visual_truth["visible_subject"],
                "visible_action": visual_truth["visible_action"],
                "visible_environment": (
                    visual_truth["visible_environment"]
                ),
                "time_context": visual_truth["time_context"],
                "key_objects": visual_truth["key_objects"],
                "spatial_relationships": (
                    visual_truth["spatial_relationships"]
                ),
                "continuity_links": visual_truth["continuity_links"],
                "abstract_source": visual_truth["abstract_source"],
                "filmable_interpretation": (
                    visual_truth["filmable_interpretation"]
                ),
                "visual_constraints": visual_truth["visual_constraints"],
                "visual_truth_status": visual_truth["visual_truth_status"]
            }
            # PROTAGONISTA: Sí (J2).
            if "uses_protagonist" in visual_truth:
                final_scene["uses_protagonist"] = (
                    visual_truth["uses_protagonist"]
                )
            final_scenes.append(final_scene)

        return final_scenes
