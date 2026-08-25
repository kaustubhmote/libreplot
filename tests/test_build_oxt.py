from __future__ import annotations

import hashlib
import importlib.util
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEST_HARNESS = ROOT / "tests/support/Libreplot_TestHarness.xba"
SPEC = importlib.util.spec_from_file_location(
    "build_oxt", ROOT / "build/build_oxt.py"
)
assert SPEC and SPEC.loader
BUILD_OXT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD_OXT)


class BuildOxtTests(unittest.TestCase):
    def build(
        self,
        directory: Path,
        version: str = "9.8.7-test",
        *,
        test_harness: Path | None = None,
    ) -> Path:
        return BUILD_OXT.build(
            ROOT / "src",
            directory,
            version,
            copyright_year=2042,
            test_harness=test_harness,
        )

    def test_package_contains_library_metadata_and_shortcut(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = self.build(Path(temporary))
            with zipfile.ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertIn("Libreplot/script.xlb", names)
                self.assertIn("Libreplot/Libreplot_DialogHandler.xba", names)
                self.assertNotIn("Libreplot/Libreplot_TestHarness.xba", names)
                self.assertIn("Addons.xcu", names)
                self.assertIn("Accelerators.xcu", names)
                self.assertIn("META-INF/manifest.xml", names)
                self.assertFalse(any("graphify-out" in name for name in names))

                description = ET.fromstring(archive.read("description.xml"))
                version = description.find(
                    "{http://openoffice.org/extensions/description/2006}version"
                )
                self.assertIsNotNone(version)
                self.assertEqual(version.attrib["value"], "9.8.7-test")

                accelerators = archive.read("Accelerators.xcu").decode("utf-8")
                self.assertIn('oor:name="Accelerators"', accelerators)
                self.assertEqual(accelerators.count('oor:name="G_MOD1"'), 2)
                self.assertIn("Libreplot_DialogHandler.Main?language=Basic", accelerators)

                basic_module = archive.read(
                    "Libreplot/Libreplot_DialogHandler.xba"
                ).decode("utf-8")
                self.assertIn('BasicLibraries.LoadLibrary("Tools")', basic_module)
                self.assertNotIn("&quot;", basic_module)

                make_figure_module = archive.read(
                    "Libreplot/Libreplot_MakeFigure.xba"
                ).decode("utf-8")
                tools_module = archive.read(
                    "Libreplot/Libreplot_Tools.xba"
                ).decode("utf-8")
                self.assertIn("Function GetSelectedGraphic", tools_module)
                self.assertIn("Sub ReplaceGraphicContent", tools_module)
                self.assertIn(
                    'HasUnoInterfaces(oSelection, "com.sun.star.container.XIndexAccess")',
                    tools_module,
                )
                self.assertIn(
                    'If Not ThisComponent.supportsService("com.sun.star.text.TextDocument") Then',
                    tools_module,
                )
                self.assertIn("GetSelectedGraphic(oDocCtrl)", basic_module)
                self.assertIn("GetSelectedGraphic(oDocCtrl)", make_figure_module)
                self.assertIn(
                    "ReplaceGraphicContent(oGraphic, filepath)",
                    make_figure_module,
                )
                self.assertIn("oDocCtrl.select(oGraphic)", make_figure_module)
                self.assertIn(
                    'If IsWriter = False Or GraphicConfig.Item("edit_mode") = False Then',
                    make_figure_module,
                )
                self.assertIn(
                    "If IsWriter = False Then",
                    make_figure_module,
                )
                self.assertIn("Function RenderConfiguredFigure", make_figure_module)
                self.assertIn("Status = RenderConfiguredFigure()", make_figure_module)
                self.assertNotIn("sys.path = sys.path[:1]", make_figure_module)
                self.assertIn('PythonArguments = "-E -s "', make_figure_module)
                self.assertIn('"        import sys"', make_figure_module)
                self.assertNotIn(
                    "getSelection().getByIndex(0)",
                    basic_module + make_figure_module,
                )

                package_description = archive.read(
                    "pkg-desc/pkg-description.txt"
                ).decode("utf-8")
                registration_license = archive.read(
                    "registration/LICENSE.txt"
                ).decode("utf-8")
                self.assertIn("Copyright (c) Kaustubh R. Mote 2022-2042", package_description)
                self.assertIn("Copyright 2022-2042 Kaustubh R. Mote", registration_license)

    def test_test_build_contains_an_indexed_harness(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = self.build(Path(temporary), test_harness=TEST_HARNESS)
            with zipfile.ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertIn("Libreplot/Libreplot_TestHarness.xba", names)
                script_index = archive.read("Libreplot/script.xlb").decode("utf-8")
                self.assertIn('library:name="Libreplot_TestHarness"', script_index)
                harness = archive.read("Libreplot/Libreplot_TestHarness.xba").decode("utf-8")
                self.assertIn("Sub Run", harness)
                self.assertIn("CreatePathConfig()", harness)
                self.assertIn("TestWriterEditing()", harness)
                self.assertIn("TestImpressEditing()", harness)
                self.assertIn("RenderConfiguredFigure()", harness)
                self.assertIn("LIBREPLOT INITIAL", harness)
                self.assertIn("LIBREPLOT EDITED", harness)
                self.assertIn("EditGraphicConfig(oGraphic)", harness)
                self.assertIn("Sub ShowStage", harness)
                self.assertIn("KeepDocumentsOpen", harness)

    def test_missing_test_harness_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            missing = Path(temporary) / "missing.xba"
            with self.assertRaisesRegex(BUILD_OXT.BuildError, "test harness does not exist"):
                self.build(Path(temporary), test_harness=missing)

    def test_build_does_not_change_source_copyright(self) -> None:
        source = ROOT / "src/pkg-desc/pkg-description.txt"
        before = source.read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            self.build(Path(temporary))
        self.assertEqual(source.read_bytes(), before)

    def test_repeated_builds_are_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as first_directory:
            with tempfile.TemporaryDirectory() as second_directory:
                first = self.build(Path(first_directory))
                second = self.build(Path(second_directory))
                first_digest = hashlib.sha256(first.read_bytes()).digest()
                second_digest = hashlib.sha256(second.read_bytes()).digest()
                self.assertEqual(first_digest, second_digest)


if __name__ == "__main__":
    unittest.main()
