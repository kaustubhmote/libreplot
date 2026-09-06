from __future__ import annotations

import importlib.util
import io
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_lo_integration", ROOT / "tests/run_lo_integration.py"
)
assert SPEC and SPEC.loader
RUNNER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = RUNNER
SPEC.loader.exec_module(RUNNER)


def passing_result(profile: Path) -> dict[str, str]:
    base = profile / "user/Libreplot"
    temporary = base / "tmp"
    return {
        "status": "pass",
        "base": base.as_uri() + "/",
        "config": (base / "config").as_uri() + "/",
        "tmp": temporary.as_uri() + "/",
        "output": (temporary / "output.png").as_uri(),
        "initial_output": (temporary / "initial-output.png").as_uri(),
        "python_script": (temporary / "libreplot_tempfile.py").as_uri(),
        "python_status": (temporary / "libreplot_error.log").as_uri(),
        "writer_document": (temporary / "writer-test.odt").as_uri(),
        "impress_document": (temporary / "impress-test.odp").as_uri(),
        "writer": "pass",
        "impress": "pass",
        "stage": "impress:store-final",
    }


def write_result(path: Path, result: dict[str, str]) -> None:
    path.write_text(
        "".join(f"{key}={value}\n" for key, value in result.items()),
        encoding="utf-8",
    )


def fake_matplotlib_png(stage: str, fill: bytes) -> bytes:
    header = struct.pack(">IIBBBBB", 640, 360, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(header))
        + b"IHDR"
        + header
        + b"\0\0\0\0"
        + b"LibrePlotStage\0"
        + stage.encode("ascii")
        + fill * 11_000
    )


class LibreOfficeIntegrationTests(unittest.TestCase):
    def test_profile_uri_encodes_spaces(self) -> None:
        with tempfile.TemporaryDirectory(prefix="LibrePlot profile ") as temporary:
            self.assertIn("%20", RUNNER.profile_uri(Path(temporary)))

    def test_soffice_options_select_the_requested_mode(self) -> None:
        self.assertEqual(RUNNER.soffice_options(False), RUNNER.HEADLESS_OPTIONS)
        self.assertEqual(RUNNER.soffice_options(True), RUNNER.VISIBLE_OPTIONS)

    def test_discover_programs_finds_a_paired_installation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            program = Path(temporary) / "squashfs-root/opt/libreoffice/program"
            program.mkdir(parents=True)
            for name in ("soffice", "unopkg", "python"):
                (program / name).touch()

            programs = RUNNER.discover_programs(Path(temporary))

            self.assertEqual(programs.soffice, program / "soffice")
            self.assertEqual(programs.unopkg, program / "unopkg")
            self.assertEqual(programs.python, program / "python")

    def test_discover_programs_rejects_zero_soffice_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(RUNNER.IntegrationError, "found none"):
                RUNNER.discover_programs(Path(temporary))

    def test_discover_programs_rejects_multiple_soffice_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "squashfs-root"
            for name in ("one", "two"):
                program = root / name / "program"
                program.mkdir(parents=True)
                (program / "soffice").touch()

            with self.assertRaisesRegex(RUNNER.IntegrationError, "expected one"):
                RUNNER.discover_programs(Path(temporary))

    def test_discover_programs_requires_unopkg(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            program = Path(temporary) / "squashfs-root/program"
            program.mkdir(parents=True)
            (program / "soffice").touch()

            with self.assertRaisesRegex(RUNNER.IntegrationError, "program/unopkg"):
                RUNNER.discover_programs(Path(temporary))

    def test_discover_programs_requires_the_bundled_python(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            program = Path(temporary) / "squashfs-root/program"
            program.mkdir(parents=True)
            (program / "soffice").touch()
            (program / "unopkg").touch()

            with self.assertRaisesRegex(RUNNER.IntegrationError, "program/python"):
                RUNNER.discover_programs(Path(temporary))

    def test_parse_and_validate_result_accepts_the_test_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            base = profile / "user/Libreplot"
            (base / "tmp").mkdir(parents=True)
            (base / "config").mkdir()
            result_path = base / "tmp/headless-test-result.txt"
            write_result(result_path, passing_result(profile))

            result = RUNNER.parse_result(result_path)
            RUNNER.validate_result(result, profile)

    def test_parse_result_rejects_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(RUNNER.IntegrationError, "did not create"):
                RUNNER.parse_result(Path(temporary) / "missing.txt")

    def test_parse_result_rejects_missing_required_values(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result_path = Path(temporary) / "result.txt"
            result_path.write_text("status=pass\n", encoding="utf-8")

            with self.assertRaisesRegex(RUNNER.IntegrationError, "missing"):
                RUNNER.parse_result(result_path)

    def test_parse_result_rejects_malformed_and_duplicate_lines(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result_path = Path(temporary) / "result.txt"
            result_path.write_text("malformed\n", encoding="utf-8")
            with self.assertRaisesRegex(RUNNER.IntegrationError, "malformed"):
                RUNNER.parse_result(result_path)

            result_path.write_text("status=pass\nstatus=pass\n", encoding="utf-8")
            with self.assertRaisesRegex(RUNNER.IntegrationError, "invalid result key"):
                RUNNER.parse_result(result_path)

    def test_validate_result_rejects_failed_macro(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            result = passing_result(profile)
            result.update({"status": "fail", "error": "render failed"})

            with self.assertRaisesRegex(RUNNER.IntegrationError, "render failed"):
                RUNNER.validate_result(result, profile)

    def test_validate_result_rejects_a_path_outside_the_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            result = passing_result(profile)
            result["output"] = Path("/tmp/output.png").as_uri()

            with self.assertRaisesRegex(RUNNER.IntegrationError, "outside"):
                RUNNER.validate_result(result, profile)

    def test_validate_result_rejects_nonlocal_urls(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            result = passing_result(profile)
            result["output"] = "https://example.invalid/output.png"

            with self.assertRaisesRegex(RUNNER.IntegrationError, "local file URL"):
                RUNNER.validate_result(result, profile)

    def test_validate_result_requires_writer_and_impress_tests(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            result = passing_result(profile)
            result["impress"] = "not-run"

            with self.assertRaisesRegex(RUNNER.IntegrationError, "impress"):
                RUNNER.validate_result(result, profile)

    def test_write_plot_config_stays_below_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            plot_python = Path(sys.executable)

            mpl_config = RUNNER.write_plot_config(profile, plot_python)

            config = profile / "user/Libreplot/config"
            self.assertEqual(
                (config / "pyexec.txt").read_text(), str(Path(plot_python).absolute())
            )
            self.assertEqual((config / "matplotlibrc.txt").read_text(), "backend: Agg\n")
            self.assertEqual(mpl_config, config / "matplotlib-cache")

    def test_validate_generated_figures_checks_real_render_markers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            profile = Path(temporary) / "profile"
            result = passing_result(profile)
            tmp = profile / "user/Libreplot/tmp"
            tmp.mkdir(parents=True)
            (tmp / "initial-output.png").write_bytes(fake_matplotlib_png("initial", b"a"))
            edited = fake_matplotlib_png("edited", b"b")
            (tmp / "output.png").write_bytes(edited)
            (tmp / "libreplot_error.log").write_text("SUCCESS\n", encoding="utf-8")
            (tmp / "libreplot_tempfile.py").write_text(
                "import matplotlib\n# LIBREPLOT EDITED\nfig.savefig('x')\n",
                encoding="utf-8",
            )

            self.assertEqual(RUNNER.validate_generated_figures(result), edited)

    def test_validate_saved_graphic_checks_geometry_and_replacement(self) -> None:
        content = f'''<?xml version="1.0" encoding="UTF-8"?>
<office:document-content
    xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
    xmlns:draw="{RUNNER.DRAW_NAMESPACE}"
    xmlns:svg="{RUNNER.SVG_NAMESPACE}"
    xmlns:xlink="{RUNNER.XLINK_NAMESPACE}">
  <office:body><office:text>
    <draw:frame draw:name="Custom figure name" svg:x="3.8583in" svg:y="2.0472in" svg:width="2.9921in" svg:height="1.4961in">
      <svg:title>Libreplot Graphic</svg:title>
      <draw:image xlink:href="Pictures/replacement.png"/>
    </draw:frame>
  </office:text></office:body>
</office:document-content>'''
        replacement = b"replacement PNG bytes"
        with tempfile.TemporaryDirectory() as temporary:
            document = Path(temporary) / "test.odp"
            with zipfile.ZipFile(document, "w") as archive:
                archive.writestr("mimetype", "application/vnd.oasis.opendocument.presentation")
                archive.writestr("content.xml", content)
                archive.writestr("Pictures/replacement.png", replacement)

            RUNNER.validate_saved_graphic(
                document,
                expected_mimetype="application/vnd.oasis.opendocument.presentation",
                replacement_image=replacement,
                width=7600,
                height=3800,
                x=9800,
                y=5200,
            )

    def test_run_command_reports_timeout_and_writes_log(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "timeout.log"
            expired = subprocess.TimeoutExpired(
                ["slow-command"], 1, output="partial output", stderr="partial error"
            )
            with (
                mock.patch.object(RUNNER.subprocess, "run", side_effect=expired),
                self.assertRaisesRegex(RUNNER.IntegrationError, "timed out after 1s"),
            ):
                RUNNER.run_command(
                    ["slow-command"], cwd=Path(temporary), timeout=1, log_path=log
                )
            self.assertIn("partial output", log.read_text())
            self.assertIn("partial error", log.read_text())

    def test_run_command_reports_nonzero_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "failure.log"
            completed = subprocess.CompletedProcess(
                ["bad-command"], 7, stdout="out", stderr="err"
            )
            with (
                mock.patch.object(RUNNER.subprocess, "run", return_value=completed),
                self.assertRaisesRegex(RUNNER.IntegrationError, "status 7"),
            ):
                RUNNER.run_command(
                    ["bad-command"], cwd=Path(temporary), timeout=1, log_path=log
                )
            self.assertIn("[stderr]\nerr", log.read_text())

    def test_run_command_reports_os_error_and_writes_log(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "os-error.log"
            with (
                mock.patch.object(
                    RUNNER.subprocess, "run", side_effect=OSError("not executable")
                ),
                self.assertRaisesRegex(RUNNER.IntegrationError, "could not run"),
            ):
                RUNNER.run_command(
                    ["missing-command"], cwd=Path(temporary), timeout=1, log_path=log
                )
            self.assertIn("not executable", log.read_text())

    def test_missing_appimage_is_rejected_before_work_directory_creation(self) -> None:
        with mock.patch.object(RUNNER.tempfile, "mkdtemp") as mkdtemp:
            with self.assertRaisesRegex(RUNNER.IntegrationError, "AppImage"):
                RUNNER.run_integration(
                    Path("/missing/LibreOffice.AppImage"), timeout=1, keep_artifacts=False
                )
            mkdtemp.assert_not_called()

    def test_nonexecutable_appimage_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            appimage = Path(temporary) / "LibreOffice.AppImage"
            appimage.touch(mode=0o600)

            with self.assertRaisesRegex(RUNNER.IntegrationError, "not an executable"):
                RUNNER.run_integration(appimage, timeout=1, keep_artifacts=False)

    def test_failed_run_removes_only_its_work_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            appimage = root / "LibreOffice.AppImage"
            appimage.touch(mode=0o700)
            work = root / "integration-work"
            work.mkdir()
            sibling = root / "other-libreoffice-profile"
            sibling.mkdir()
            (sibling / "sentinel").write_text("untouched", encoding="utf-8")

            with (
                mock.patch.object(RUNNER.tempfile, "mkdtemp", return_value=str(work)),
                mock.patch.object(
                    RUNNER,
                    "run_command",
                    side_effect=RUNNER.IntegrationError("intentional failure"),
                ),
                self.assertRaisesRegex(RUNNER.IntegrationError, "intentional failure"),
            ):
                RUNNER.run_integration(appimage, timeout=1, keep_artifacts=False)

            self.assertFalse(work.exists())
            self.assertEqual((sibling / "sentinel").read_text(), "untouched")

    def test_interrupted_run_removes_its_work_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            appimage = root / "LibreOffice.AppImage"
            appimage.touch(mode=0o700)
            work = root / "integration-work"
            work.mkdir()

            with (
                mock.patch.object(RUNNER.tempfile, "mkdtemp", return_value=str(work)),
                mock.patch.object(RUNNER, "run_command", side_effect=KeyboardInterrupt),
                self.assertRaises(KeyboardInterrupt),
            ):
                RUNNER.run_integration(appimage, timeout=1, keep_artifacts=False)

            self.assertFalse(work.exists())

    def test_keep_artifacts_preserves_failed_work_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            appimage = root / "LibreOffice.AppImage"
            appimage.touch(mode=0o700)
            work = root / "integration-work"
            work.mkdir()

            with (
                mock.patch.object(RUNNER.tempfile, "mkdtemp", return_value=str(work)),
                mock.patch.object(
                    RUNNER,
                    "run_command",
                    side_effect=RUNNER.IntegrationError("intentional failure"),
                ),
                mock.patch("sys.stderr", new_callable=io.StringIO) as stderr,
                self.assertRaises(RUNNER.IntegrationError),
            ):
                RUNNER.run_integration(appimage, timeout=1, keep_artifacts=True)

            self.assertTrue(work.exists())
            self.assertIn(str(work), stderr.getvalue())

    def test_stop_process_terminates_only_the_supplied_handle(self) -> None:
        process = mock.Mock()
        process.poll.return_value = None
        process.wait.return_value = 0
        log = io.StringIO()

        RUNNER.stop_process(process, log)

        process.terminate.assert_called_once_with()
        process.kill.assert_not_called()
        self.assertIn("[exit status]\n0", log.getvalue())


if __name__ == "__main__":
    unittest.main()
