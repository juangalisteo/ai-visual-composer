"""Snapshots of the assembled prompts: the exact text sent to Ollama.

Each case assembles one prompt with the code and the files of ``prompts/``
and compares it with ``tests/fixtures/prompt_snapshots/<case>.txt``.

The snapshots of I4 (PARTE B) were written by the code of ``main`` 4c8238d,
when these texts still lived in Python: moving them to ``prompts/`` had to
leave every prompt byte for byte the same. A prompt changed on purpose
changes its snapshot; rewrite them with
``AIVC_UPDATE_PROMPT_SNAPSHOTS=1 python -m pytest tests/test_prompt_snapshots.py``
and review the diff.

``assemble_prompt_snapshots`` only uses calls that already existed before I4,
so the same function also wrote the snapshots from the old code.
"""

import os
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_DIR = REPOSITORY_ROOT / "tests" / "fixtures" / "prompt_snapshots"
UPDATE_ENVIRONMENT = "AIVC_UPDATE_PROMPT_SNAPSHOTS"

TONES = ("modo_conciencia", "test_tone")
FORMATS = ("vertical", "horizontal")
TEST_TONE_TEXT = (
    "Tono de prueba: sereno, directo y sin adornos.\n\nCada frase aporta una sola idea."
)

STORYBOARD_SCENES = (
    "La neuroplasticidad es la capacidad del cerebro para reorganizarse. "
    "Permite nuevas conexiones neuronales.",
    "Este fenómeno demuestra que el cerebro no es estático.",
    "Su comprensión revoluciona la forma en que entendemos el potencial humano.",
    "El cerebro no tiene límites fijos; su capacidad de transformación "
    "es uno de los mayores logros de la naturaleza.",
)


@contextmanager
def _working_directory(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


@contextmanager
def snapshot_project(code_root=REPOSITORY_ROOT):
    """A temporary project root: the real prompts/ and formats plus a test tone."""
    code_root = Path(code_root)
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        shutil.copytree(code_root / "prompts", root / "prompts")
        (root / "config").mkdir()
        shutil.copy2(
            code_root / "config" / "formats.json",
            root / "config" / "formats.json",
        )
        (root / "prompts" / "tones" / "test_tone.txt").write_bytes(
            TEST_TONE_TEXT.encode("utf-8")
        )
        with _working_directory(root):
            yield root


def _storyboard_prompts():
    from app.core.prompt_engine import PromptEngine

    snapshots = {}
    for tone in TONES:
        for profile_format in FORMATS:
            for count in (1, len(STORYBOARD_SCENES)):
                scenes = [
                    {"scene": index, "text": text}
                    for index, text in enumerate(
                        STORYBOARD_SCENES[:count],
                        start=1,
                    )
                ]
                snapshots[f"storyboard__{tone}__{profile_format}__{count}_scenes"] = (
                    PromptEngine().build_storyboard_prompt(
                        scenes=scenes,
                        profile={"tone": tone, "format": profile_format},
                    )
                )
    return snapshots


def assemble_prompt_snapshots(code_root=REPOSITORY_ROOT):
    """Every prompt case, assembled inside a temporary project root."""
    with snapshot_project(code_root):
        snapshots = {}
        for assemble in (
            _storyboard_prompts,
        ):
            snapshots.update(assemble())
        return snapshots


def write_prompt_snapshots(snapshots, directory=SNAPSHOT_DIR):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for stale in directory.glob("*.txt"):
        stale.unlink()
    for name, text in snapshots.items():
        (directory / f"{name}.txt").write_bytes(text.encode("utf-8"))


class PromptSnapshotTest(unittest.TestCase):
    def test_assembled_prompts_match_their_snapshots(self):
        snapshots = assemble_prompt_snapshots()
        if os.environ.get(UPDATE_ENVIRONMENT) == "1":
            write_prompt_snapshots(snapshots)

        expected_names = sorted(path.stem for path in SNAPSHOT_DIR.glob("*.txt"))
        self.assertEqual(expected_names, sorted(snapshots))
        for name, text in snapshots.items():
            with self.subTest(case=name):
                expected = (SNAPSHOT_DIR / f"{name}.txt").read_text(encoding="utf-8")
                self.assertEqual(expected, text)

    def test_cases_cover_every_stage_tone_and_format(self):
        names = assemble_prompt_snapshots().keys()
        for stage in (
            "storyboard__",
        ):
            with self.subTest(stage=stage):
                self.assertTrue(any(name.startswith(stage) for name in names))
        for tone in TONES:
            self.assertTrue(any(f"__{tone}__" in name for name in names))
        for profile_format in FORMATS:
            self.assertTrue(any(f"__{profile_format}__" in name for name in names))


if __name__ == "__main__":
    unittest.main()
