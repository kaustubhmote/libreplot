#!/usr/bin/env python3
"""Run LibrePlot's integration test with a LibreOffice AppImage."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BUILD_DIRECTORY = ROOT / "build"
sys.path.insert(0, str(BUILD_DIRECTORY))

import build_oxt


TEST_HARNESS = ROOT / "tests/support/Libreplot_TestHarness.xba"
MACRO_RUNNER = ROOT / "tests/support/run_basic_macro.py"
EXTENSION_IDENTIFIER = "vnd.basicaddonbuilder.libreplot"
MACRO_URL = (
    "vnd.sun.star.script:Libreplot.Libreplot_TestHarness.Run?language=Basic&location=application"
)
HEADLESS_OPTIONS = ("--headless", "--nologo", "--nodefault", "--norestore")
VISIBLE_OPTIONS = ("--nologo", "--nodefault", "--norestore")
RESULT_NAME = "headless-test-result.txt"
RESULT_KEYS = {
    "status",
    "base",
    "config",
    "tmp",
    "output",
    "initial_output",
    "python_script",
    "python_status",
    "writer_document",
    "impress_document",
    "writer",
    "impress",
    "stage",
}
DRAW_NAMESPACE = "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"
SVG_NAMESPACE = "urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"
XLINK_NAMESPACE = "http://www.w3.org/1999/xlink"


class IntegrationError(RuntimeError):
    """Report an AppImage integration-test failure."""


@dataclass(frozen=True)
class LibreOfficePrograms:
    """Paths to the LibreOffice executables extracted from an AppImage."""

    soffice: Path
    unopkg: Path
    python: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--appimage", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--keep-artifacts", action="store_true")
    parser.add_argument(
        "--plot-python",
        type=Path,
        default=Path(sys.executable),
        help="Matplotlib-capable Python executable launched by LibreOffice",
    )
    parser.add_argument(
        "--visible",
        action="store_true",
        help="show each Writer and Impress graphic stage for 2.5 seconds",
    )
    return parser.parse_args()


def profile_uri(profile: Path) -> str:
    """Return the bootstrap URI for a profile directory."""
    return profile.resolve().as_uri()


def file_url_path(value: str) -> Path:
    """Convert an absolute local file URL to a filesystem path."""
    parsed = urlparse(value)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        raise IntegrationError(f"expected a local file URL, got {value!r}")
    return Path(unquote(parsed.path)).resolve()


def is_within(path: Path, parent: Path) -> bool:
    """Return whether path is parent or is below parent."""
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def discover_programs(extraction_directory: Path) -> LibreOfficePrograms:
    """Find the paired soffice and unopkg programs in an AppImage extraction."""
    root = extraction_directory / "squashfs-root"
    soffice_paths = sorted(
        path for path in root.rglob("soffice") if path.is_file() and path.parent.name == "program"
    )
    if len(soffice_paths) != 1:
        found = ", ".join(str(path) for path in soffice_paths) or "none"
        raise IntegrationError(f"expected one program/soffice below {root}, found {found}")

    soffice = soffice_paths[0]
    unopkg = soffice.with_name("unopkg")
    if not unopkg.is_file():
        raise IntegrationError(f"missing program/unopkg next to {soffice}")
    python = soffice.with_name("python")
    if not python.is_file():
        raise IntegrationError(f"missing program/python next to {soffice}")
    return LibreOfficePrograms(soffice=soffice, unopkg=unopkg, python=python)


def write_log(log_path: Path, command: list[str], stdout: str, stderr: str) -> None:
    """Write the full output of one external command."""
    log_path.write_text(
        "$ " + " ".join(command) + "\n\n[stdout]\n" + stdout + "\n[stderr]\n" + stderr,
        encoding="utf-8",
    )


def run_command(
    command: list[str],
    *,
    cwd: Path,
    timeout: float,
    log_path: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a command, preserve its output, and turn failures into test errors."""
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            check=False,
            env=env,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout or ""
        stderr = error.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode(errors="replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")
        write_log(log_path, command, stdout, stderr)
        raise IntegrationError(
            f"{Path(command[0]).name} timed out after {timeout:g}s; see {log_path}"
        ) from error
    except OSError as error:
        write_log(log_path, command, "", str(error))
        raise IntegrationError(f"could not run {command[0]}: {error}; see {log_path}") from error

    write_log(log_path, command, completed.stdout, completed.stderr)
    if completed.returncode != 0:
        raise IntegrationError(
            f"{Path(command[0]).name} exited with status {completed.returncode}; see {log_path}"
        )
    return completed


def parse_result(result_path: Path) -> dict[str, str]:
    """Read the newline-separated key=value macro result."""
    if not result_path.is_file():
        raise IntegrationError(f"the test macro did not create {result_path}")

    result: dict[str, str] = {}
    for line in result_path.read_text(encoding="utf-8").splitlines():
        if "=" not in line:
            raise IntegrationError(f"malformed result line in {result_path}: {line!r}")
        key, value = line.split("=", 1)
        if not key or key in result:
            raise IntegrationError(f"invalid result key in {result_path}: {key!r}")
        result[key] = value
    missing = RESULT_KEYS - result.keys()
    if missing:
        raise IntegrationError(
            f"result file {result_path} is missing " + ", ".join(sorted(missing))
        )
    return result


def validate_result(result: dict[str, str], profile: Path) -> None:
    """Verify that the macro passed and stayed inside the disposable profile."""
    if result["status"] != "pass":
        detail = result.get("error", "no error detail")
        stage = result.get("stage", "unknown stage")
        raise IntegrationError(f"the test macro failed at {stage}: {detail}")
    for document_type in ("writer", "impress"):
        if result[document_type] != "pass":
            raise IntegrationError(
                f"the test macro did not complete the {document_type} edit test"
            )

    base = (profile / "user/Libreplot").resolve()
    for key in (
        "base",
        "config",
        "tmp",
        "output",
        "initial_output",
        "python_script",
        "python_status",
    ):
        path = file_url_path(result[key])
        if not is_within(path, base):
            raise IntegrationError(f"the macro reported {key} outside {base}: {path}")
    if file_url_path(result["config"]) != base / "config":
        raise IntegrationError("the macro reported an unexpected LibrePlot config directory")
    if file_url_path(result["tmp"]) != base / "tmp":
        raise IntegrationError("the macro reported an unexpected LibrePlot temporary directory")
    for key in (
        "output",
        "initial_output",
        "python_script",
        "python_status",
        "writer_document",
        "impress_document",
    ):
        path = file_url_path(result[key])
        if not is_within(path, base / "tmp"):
            raise IntegrationError(
                f"the macro reported {key} outside {base / 'tmp'}: {path}"
            )


def odf_length_in_100th_mm(value: str) -> float:
    """Convert an ODF length to hundredths of a millimeter."""
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(mm|cm|in|pt)", value)
    if not match:
        raise IntegrationError(f"unsupported ODF length: {value!r}")
    amount = float(match.group(1))
    factor = {"mm": 100.0, "cm": 1000.0, "in": 2540.0, "pt": 2540.0 / 72.0}
    return amount * factor[match.group(2)]


def validate_saved_graphic(
    document: Path,
    *,
    expected_mimetype: str,
    replacement_image: bytes,
    width: int,
    height: int,
    x: int | None = None,
    y: int | None = None,
) -> None:
    """Check the persisted LibrePlot graphic, geometry, and embedded image."""
    try:
        with zipfile.ZipFile(document) as archive:
            mimetype = archive.read("mimetype").decode("ascii")
            if mimetype != expected_mimetype:
                raise IntegrationError(
                    f"{document} has mimetype {mimetype!r}, expected {expected_mimetype!r}"
                )
            root = ET.fromstring(archive.read("content.xml"))
            frames = [
                frame
                for frame in root.iter(f"{{{DRAW_NAMESPACE}}}frame")
                if frame.findtext(f"{{{SVG_NAMESPACE}}}title") == "Libreplot Graphic"
            ]
            if len(frames) != 1:
                raise IntegrationError(
                    f"{document} contains {len(frames)} Libreplot Graphic frames, expected one"
                )
            frame = frames[0]
            expected_geometry = {"width": width, "height": height}
            if x is not None:
                expected_geometry["x"] = x
            if y is not None:
                expected_geometry["y"] = y
            for attribute, expected in expected_geometry.items():
                value = frame.get(f"{{{SVG_NAMESPACE}}}{attribute}")
                if value is None:
                    raise IntegrationError(f"{document} has no svg:{attribute} on its graphic")
                actual = odf_length_in_100th_mm(value)
                if abs(actual - expected) > 3:
                    raise IntegrationError(
                        f"{document} graphic {attribute} is {actual:g}, expected {expected}"
                    )
            images = list(frame.iter(f"{{{DRAW_NAMESPACE}}}image"))
            if len(images) != 1:
                raise IntegrationError(
                    f"{document} graphic contains {len(images)} embedded images, expected one"
                )
            href = images[0].get(f"{{{XLINK_NAMESPACE}}}href")
            if not href or archive.read(href) != replacement_image:
                raise IntegrationError(f"{document} does not embed the replacement test image")
    except (OSError, KeyError, ET.ParseError, zipfile.BadZipFile) as error:
        raise IntegrationError(f"could not validate saved document {document}: {error}") from error


def validate_saved_documents(result: dict[str, str]) -> None:
    """Validate the Writer and Impress documents saved by the Basic macro."""
    replacement_image = validate_generated_figures(result)
    validate_saved_graphic(
        file_url_path(result["writer_document"]),
        expected_mimetype="application/vnd.oasis.opendocument.text",
        replacement_image=replacement_image,
        width=4700,
        height=2300,
    )
    validate_saved_graphic(
        file_url_path(result["impress_document"]),
        expected_mimetype="application/vnd.oasis.opendocument.presentation",
        replacement_image=replacement_image,
        width=7600,
        height=3800,
        x=9800,
        y=5200,
    )


def command_with_profile(program: Path, profile: str, *arguments: str) -> list[str]:
    """Build a LibreOffice command that uses the supplied profile."""
    return [str(program), f"-env:UserInstallation={profile}", *arguments]


def soffice_options(visible: bool) -> tuple[str, ...]:
    """Return LibreOffice startup options for the requested test mode."""
    if visible:
        return VISIBLE_OPTIONS
    return HEADLESS_OPTIONS


def write_plot_config(profile: Path, plot_python: Path) -> Path:
    """Write test-only Python and Matplotlib settings below the profile."""
    config = profile / "user/Libreplot/config"
    mpl_config = config / "matplotlib-cache"
    config.mkdir(parents=True, exist_ok=True)
    mpl_config.mkdir()
    (config / "pyexec.txt").write_text(os.path.abspath(plot_python), encoding="utf-8")
    (config / "matplotlibrc.txt").write_text("backend: Agg\n", encoding="utf-8")
    return mpl_config


def validate_generated_png(path: Path, stage: str) -> bytes:
    """Validate one PNG created by the Matplotlib production path."""
    try:
        image = path.read_bytes()
    except OSError as error:
        raise IntegrationError(f"could not read generated Matplotlib figure {path}: {error}") from error
    if len(image) < 10_000:
        raise IntegrationError(f"generated Matplotlib figure {path} is unexpectedly small")
    if image[:8] != b"\x89PNG\r\n\x1a\n" or image[12:16] != b"IHDR":
        raise IntegrationError(f"generated Matplotlib figure {path} is not a PNG")
    width, height = struct.unpack(">II", image[16:24])
    if width < 400 or height < 200:
        raise IntegrationError(
            f"generated Matplotlib figure {path} is only {width} by {height} pixels"
        )
    if b"LibrePlotStage" not in image or stage.encode("ascii") not in image:
        raise IntegrationError(
            f"generated Matplotlib figure {path} lacks the {stage!r} marker"
        )
    return image


def validate_generated_figures(result: dict[str, str]) -> bytes:
    """Confirm that LibreOffice launched Matplotlib for both render stages."""
    initial = validate_generated_png(file_url_path(result["initial_output"]), "initial")
    edited = validate_generated_png(file_url_path(result["output"]), "edited")
    if initial == edited:
        raise IntegrationError("the initial and edited Matplotlib figures are identical")
    status_path = file_url_path(result["python_status"])
    try:
        status = status_path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise IntegrationError(f"could not read Matplotlib status file {status_path}: {error}") from error
    if status != "SUCCESS":
        raise IntegrationError(f"the final Matplotlib status is {status!r}, expected 'SUCCESS'")
    script_path = file_url_path(result["python_script"])
    try:
        script = script_path.read_text(encoding="utf-8")
    except OSError as error:
        raise IntegrationError(f"could not read generated Python script {script_path}: {error}") from error
    for marker in ("import matplotlib", "LIBREPLOT EDITED", "fig.savefig"):
        if marker not in script:
            raise IntegrationError(f"generated Python script does not contain {marker!r}")
    return edited


def free_local_port() -> int:
    """Reserve an ephemeral loopback port number for a short-lived listener."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            return int(listener.getsockname()[1])
    except OSError as error:
        raise IntegrationError(f"could not reserve a loopback port: {error}") from error


def stop_process(process: subprocess.Popen[str], log) -> None:
    """Stop a server process and add its exit status to the server log."""
    status = process.poll()
    if status is None:
        process.terminate()
        try:
            status = process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            status = process.wait(timeout=10)
    log.write(f"\n[exit status]\n{status}\n")


def invoke_macro(
    programs: LibreOfficePrograms,
    profile: str,
    *,
    cwd: Path,
    timeout: float,
    logs: Path,
    visible: bool,
    environment: dict[str, str],
) -> None:
    """Start LibreOffice, invoke the test macro, then stop it."""
    port = free_local_port()
    accept = (
        f"--accept=socket,host=127.0.0.1,port={port};urp;StarOffice.ComponentContext"
    )
    server_command = command_with_profile(
        programs.soffice, profile, *soffice_options(visible), accept
    )
    server_log_path = logs / "soffice-server.log"
    with server_log_path.open("w", encoding="utf-8") as server_log:
        server_log.write("$ " + " ".join(server_command) + "\n\n")
        try:
            process = subprocess.Popen(
                server_command,
                cwd=cwd,
                stdout=server_log,
                stderr=subprocess.STDOUT,
                env=environment,
                text=True,
            )
        except OSError as error:
            raise IntegrationError(
                f"could not start {programs.soffice}: {error}; see {server_log_path}"
            ) from error
        try:
            macro_command = [
                str(programs.python),
                str(MACRO_RUNNER),
                "--port",
                str(port),
                "--timeout",
                str(timeout),
                "--macro-url",
                MACRO_URL,
            ]
            if visible:
                macro_command.append("--visible")
            run_command(
                macro_command,
                cwd=cwd,
                timeout=timeout + 5,
                log_path=logs / "macro.log",
            )
        finally:
            stop_process(process, server_log)


def run_integration(
    appimage: Path,
    *,
    timeout: float,
    keep_artifacts: bool,
    visible: bool = False,
    plot_python: Path | None = None,
) -> Path:
    """Run the complete AppImage integration test and return its work directory."""
    appimage = appimage.resolve()
    if not appimage.is_file() or not appimage.stat().st_mode & 0o111:
        raise IntegrationError(f"AppImage is not an executable file: {appimage}")
    if timeout <= 0:
        raise IntegrationError("timeout must be greater than zero")
    plot_python = Path(os.path.abspath(plot_python or Path(sys.executable)))
    if not plot_python.is_file() or not plot_python.stat().st_mode & 0o111:
        raise IntegrationError(f"plot Python is not an executable file: {plot_python}")
    work = Path(tempfile.mkdtemp(prefix="libreplot-lo-"))
    try:
        extraction = work / "appimage"
        profile = work / "profile with spaces ' and ü"
        oxt_directory = work / "oxt"
        logs = work / "logs"
        extraction.mkdir()
        profile.mkdir()
        oxt_directory.mkdir()
        logs.mkdir()

        mpl_config = write_plot_config(profile, plot_python)
        environment = os.environ.copy()
        environment.update(
            {
                "MPLBACKEND": "Agg",
                "MPLCONFIGDIR": str(mpl_config),
                "PYTHONNOUSERSITE": "1",
            }
        )
        run_command(
            [str(plot_python), "-c", "import matplotlib; print(matplotlib.__version__)"],
            cwd=work,
            timeout=timeout,
            log_path=logs / "matplotlib-check.log",
            env=environment,
        )

        run_command(
            [str(appimage), "--appimage-extract"],
            cwd=extraction,
            timeout=timeout,
            log_path=logs / "appimage-extract.log",
        )
        programs = discover_programs(extraction)
        profile_value = profile_uri(profile)

        oxt = build_oxt.build(
            ROOT / "src",
            oxt_directory,
            requested_version=None,
            test_harness=TEST_HARNESS,
        )
        run_command(
            command_with_profile(
                programs.unopkg,
                profile_value,
                "add",
                "--force",
                "--suppress-license",
                str(oxt),
            ),
            cwd=work,
            timeout=timeout,
            log_path=logs / "unopkg-add.log",
        )
        installed = run_command(
            command_with_profile(programs.unopkg, profile_value, "list"),
            cwd=work,
            timeout=timeout,
            log_path=logs / "unopkg-list.log",
        )
        if EXTENSION_IDENTIFIER not in installed.stdout:
            raise IntegrationError(
                f"unopkg did not list {EXTENSION_IDENTIFIER}; see {logs / 'unopkg-list.log'}"
            )

        invoke_macro(
            programs,
            profile_value,
            cwd=work,
            timeout=timeout,
            logs=logs,
            visible=visible,
            environment=environment,
        )
        result_path = profile / "user/Libreplot/tmp" / RESULT_NAME
        result = parse_result(result_path)
        validate_result(result, profile)
        validate_saved_documents(result)
    except BaseException:
        if keep_artifacts:
            print(f"Integration-test artifacts retained after failure: {work}", file=sys.stderr)
        else:
            shutil.rmtree(work)
        raise
    else:
        if keep_artifacts:
            print(f"Integration-test artifacts: {work}")
            return work
        shutil.rmtree(work)
        return work


def main() -> int:
    args = parse_args()
    try:
        run_integration(
            args.appimage,
            timeout=args.timeout,
            keep_artifacts=args.keep_artifacts,
            visible=args.visible,
            plot_python=args.plot_python,
        )
    except IntegrationError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    mode = "Visible" if args.visible else "Headless"
    print(f"{mode} LibreOffice integration test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
