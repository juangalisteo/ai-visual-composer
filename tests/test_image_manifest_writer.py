import json
import tempfile
import unittest
from pathlib import Path

from app.modules.images.manifest_writer import ImageManifestWriter
from app.modules.video.media.media_loader import MediaLoader


class ImageManifestWriterTest(unittest.TestCase):
    def test_write_keeps_the_json_format(self):
        writer = ImageManifestWriter()
        entries = [
            {
                "scene": 1,
                "source": "own_photos",
                "photo": "mis_fotos/1.jpg",
                "image": "output/images/scene_001.png",
                "width": 640,
                "height": 360,
                "duration": 3,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "images_manifest.json"

            result = writer.write(manifest_path=manifest_path, entries=entries)

            self.assertEqual(manifest_path, result)
            self.assertEqual(
                json.dumps(entries, ensure_ascii=False, indent=4),
                manifest_path.read_text(encoding="utf-8"),
            )
            self.assertEqual(
                entries, json.loads(manifest_path.read_text(encoding="utf-8"))
            )

    def test_media_loader_consumes_manifest_without_changes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image_path = root / "images" / "scene_001.png"
            image_path.parent.mkdir()
            image_path.write_bytes(b"image")
            audio_path = root / "audio.mp3"
            subtitle_path = root / "subtitles.srt"
            manifest_path = root / "images_manifest.json"
            output_path = root / "video.mp4"

            audio_path.write_bytes(b"audio")
            subtitle_path.write_text(
                "1\n00:00:00,000 --> 00:00:01,000\nTexto", encoding="utf-8"
            )

            ImageManifestWriter().write(
                manifest_path=manifest_path,
                entries=[
                    {
                        "scene": 1,
                        "source": "own_photos",
                        "photo": "mis_fotos/1.jpg",
                        "image": str(image_path),
                        "width": 640,
                        "height": 360,
                        "duration": 3,
                    }
                ],
            )

            media = MediaLoader().load(
                audio_path=audio_path,
                subtitle_path=subtitle_path,
                images_manifest_path=manifest_path,
                output_path=output_path,
            )

        self.assertEqual((image_path,), media.image_paths)


if __name__ == "__main__":
    unittest.main()
