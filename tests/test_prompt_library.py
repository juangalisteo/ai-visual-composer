import tempfile
import unittest
from pathlib import Path

from app.shared.operational_error import OperationalError
from app.shared.prompt_library import PromptLibrary, require_prompt_text


class PromptLibraryTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name) / "test_prompts"
        self.root.mkdir()
        self.library = PromptLibrary(self.root)

    def tearDown(self):
        self._temp.cleanup()

    def _write(self, relative_path, content):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
        return path

    def assertConfigError(self, context, *fragments):
        error = context.exception
        self.assertIsInstance(error, OperationalError)
        self.assertEqual("CONFIG", error.context.family)
        for fragment in fragments:
            self.assertIn(fragment, error.context.user_message)
        return error

    def test_text_is_stripped_and_read_as_utf8(self):
        self._write("test_family/test_text.txt", "\n  Línea con tilde.\r\nOtra.\n\n")

        self.assertEqual(
            "Línea con tilde.\nOtra.",
            self.library.text("test_family/test_text.txt"),
        )

    def test_missing_file_is_a_config_error_with_the_relative_path(self):
        library = PromptLibrary()

        with self.assertRaises(OperationalError) as context:
            library.text("test_family/missing.txt")

        error = self.assertConfigError(
            context,
            "Falta el archivo de prompt",
            "«prompts/test_family/missing.txt»",
        )
        self.assertEqual(
            "prompts/test_family/missing.txt",
            error.context.resource,
        )

    def test_empty_file_is_a_config_error(self):
        self._write("test_family/empty.txt", " \n\n")

        with self.assertRaises(OperationalError) as context:
            self.library.text("test_family/empty.txt")

        self.assertConfigError(context, "está vacío", "empty.txt")

    def test_render_fills_every_marker_once_and_does_not_reread_values(self):
        self._write(
            "templates/test_template.txt",
            'A: {primero}\nB: {segundo} y otra vez {primero}.\n{\n  "json": 1\n}',
        )

        rendered = self.library.render(
            "templates/test_template.txt",
            primero="{segundo}",
            segundo=7,
        )

        self.assertEqual(
            'A: {segundo}\nB: 7 y otra vez {segundo}.\n{\n  "json": 1\n}',
            rendered,
        )

    def test_missing_marker_is_a_config_error(self):
        self._write("templates/test_template.txt", "Solo {primero}.")

        with self.assertRaises(OperationalError) as context:
            self.library.render(
                "templates/test_template.txt",
                primero="x",
                segundo="y",
            )

        error = self.assertConfigError(
            context,
            "le falta el marcador {segundo}",
            "test_template.txt",
        )
        self.assertIn("{segundo}", error.context.recommended_action)

    def test_unknown_marker_is_a_config_error(self):
        self._write("templates/test_template.txt", "{primero} y {otro}.")

        with self.assertRaises(OperationalError) as context:
            self.library.render("templates/test_template.txt", primero="x")

        error = self.assertConfigError(
            context,
            "marcador desconocido: {otro}",
        )
        self.assertIn("{primero}", error.context.recommended_action)

    def test_mapping_reads_a_json_object(self):
        self._write("test_family/data.json", '{"clave": "valor"}')

        self.assertEqual(
            {"clave": "valor"},
            self.library.mapping("test_family/data.json"),
        )

    def test_invalid_json_and_non_objects_are_config_errors(self):
        self._write("test_family/broken.json", '{"clave": ')
        self._write("test_family/list.json", '["valor"]')

        with self.assertRaises(OperationalError) as context:
            self.library.mapping("test_family/broken.json")
        self.assertConfigError(context, "no es un JSON válido", "broken.json")

        with self.assertRaises(OperationalError) as context:
            self.library.mapping("test_family/list.json")
        self.assertConfigError(context, "debe ser un objeto JSON")

    def test_a_required_text_names_the_missing_key(self):
        document = {"texto": " ", "bien": "uno"}

        with self.assertRaises(OperationalError) as context:
            require_prompt_text(document, "texto", self.library, "test.json")
        self.assertConfigError(context, "no declara el texto «texto»")

        self.assertEqual(
            "uno",
            require_prompt_text(document, "bien", self.library, "test.json"),
        )

    def test_display_keeps_the_relative_root(self):
        self.assertEqual(
            "prompts/test_family/test_text.txt",
            PromptLibrary().display("test_family/test_text.txt"),
        )


if __name__ == "__main__":
    unittest.main()
