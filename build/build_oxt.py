#!/usr/bin/env python3
"""Build a validated, reproducible LibrePlot OXT archive."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "src"
DEFAULT_OUTPUT_DIR = ROOT / "dist"
XML_SUFFIXES = {".xml", ".xcu", ".xcs", ".xdl", ".xlb", ".xba"}
IGNORED_DIRECTORIES = {"__pycache__", "graphify-out"}
MANIFEST_NS = "http://openoffice.org/2001/manifest"
DESCRIPTION_NS = "http://openoffice.org/extensions/description/2006"
COPYRIGHT_FILES = (
    "pkg-desc/pkg-description.txt",
    "registration/LICENSE.txt",
)
VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
VERSION_ELEMENT_PATTERN = re.compile(
    rb'(<version\s+value=")[^"]+("\s*/>)'
)
COPYRIGHT_YEAR_PATTERN = re.compile(
    r"(?i)(copyright[^\r\n]*?)(?P<start>(?:19|20)\d{2})"
    r"(?:-(?:19|20)\d{2})?"
)
BASIC_LIBRARY_NS = "http://openoffice.org/2000/library"
TEST_HARNESS_NAME = "Libreplot_TestHarness"
TEST_HARNESS_PATH = f"Libreplot/{TEST_HARNESS_NAME}.xba"


class BuildError(RuntimeError):
    """Report invalid extension source without a Python traceback."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build LibrePlot directly from src/ without LibreOffice."
    )
    parser.add_argument(
        "--version",
        help="package version; defaults to the value in src/description.xml",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="directory for Libreplot-VERSION.oxt (default: dist)",
    )
    return parser.parse_args()


def source_files(source: Path) -> list[Path]:
    if not source.is_dir():
        raise BuildError(f"source directory does not exist: {source}")

    files = []
    for path in source.rglob("*"):
        relative = path.relative_to(source)
        if not path.is_file():
            continue
        if any(
            part.startswith(".") or part in IGNORED_DIRECTORIES
            for part in relative.parts
        ):
            continue
        if path.name.endswith(("~", ".swp", ".tmp")):
            continue
        files.append(path)
    return sorted(files, key=lambda path: path.relative_to(source).as_posix())


def description_version(description: bytes) -> str:
    try:
        root = ET.fromstring(description)
    except ET.ParseError as error:
        raise BuildError(f"invalid XML in description.xml: {error}") from error

    element = root.find(f"{{{DESCRIPTION_NS}}}version")
    if element is None or not element.get("value"):
        raise BuildError("description.xml has no extension version")
    return element.attrib["value"]


def set_description_version(description: bytes, version: str) -> bytes:
    updated, replacements = VERSION_ELEMENT_PATTERN.subn(
        rb"\g<1>" + version.encode("utf-8") + rb"\g<2>",
        description,
    )
    if replacements != 1:
        raise BuildError("description.xml must contain one self-closing <version> element")
    return updated


def validate_version(version: str) -> None:
    if not VERSION_PATTERN.fullmatch(version):
        raise BuildError(
            "version must start with a letter or digit and contain only "
            "letters, digits, '.', '_', '+', or '-'"
        )


def build_year() -> int:
    value = os.environ.get("SOURCE_DATE_EPOCH")
    if value is None:
        return time.gmtime().tm_year
    try:
        epoch = int(value)
    except ValueError as error:
        raise BuildError("SOURCE_DATE_EPOCH must be an integer") from error
    return time.gmtime(epoch).tm_year


def update_copyright_year(data: bytes, year: int, name: str) -> bytes:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise BuildError(f"copyright file is not UTF-8: {name}") from error

    def replace(match: re.Match[str]) -> str:
        start = int(match.group("start"))
        if year < start:
            raise BuildError(
                f"build year {year} predates copyright year {start} in {name}"
            )
        years = str(start) if year == start else f"{start}-{year}"
        return match.group(1) + years

    updated, replacements = COPYRIGHT_YEAR_PATTERN.subn(replace, text, count=1)
    if replacements != 1:
        raise BuildError(f"no copyright year found in {name}")
    return updated.encode("utf-8")


def update_copyright_files(files: dict[str, bytes], year: int) -> None:
    for name in COPYRIGHT_FILES:
        if name not in files:
            raise BuildError(f"missing copyright file: {name}")
        files[name] = update_copyright_year(files[name], year, name)


def add_test_harness(files: dict[str, bytes], test_harness: Path) -> None:
    """Add a Basic test module to an in-memory OXT build."""
    if not test_harness.is_file():
        raise BuildError(f"test harness does not exist: {test_harness}")
    if TEST_HARNESS_PATH in files:
        raise BuildError(f"test harness already exists in package: {TEST_HARNESS_PATH}")

    index_path = "Libreplot/script.xlb"
    if index_path not in files:
        raise BuildError(f"missing {index_path}")
    try:
        index = ET.fromstring(files[index_path])
    except ET.ParseError as error:
        raise BuildError(f"invalid XML in {index_path}: {error}") from error

    name_attribute = f"{{{BASIC_LIBRARY_NS}}}name"
    indexed_names = {
        element.attrib.get(name_attribute)
        for element in index.findall(f"{{{BASIC_LIBRARY_NS}}}element")
    }
    if TEST_HARNESS_NAME in indexed_names:
        raise BuildError(f"{index_path} already indexes {TEST_HARNESS_NAME}")

    closing_tag = b"</library:library>"
    before, separator, after = files[index_path].rpartition(closing_tag)
    if not separator:
        raise BuildError(f"{index_path} has no closing library tag")
    files[index_path] = (
        before
        + b' <library:element library:name="Libreplot_TestHarness"/>\n'
        + separator
        + after
    )
    files[TEST_HARNESS_PATH] = test_harness.read_bytes()


def validate_xml(files: dict[str, bytes]) -> None:
    for name, data in files.items():
        if PurePosixPath(name).suffix.lower() not in XML_SUFFIXES:
            continue
        try:
            ET.fromstring(data)
        except ET.ParseError as error:
            raise BuildError(f"invalid XML in {name}: {error}") from error


def validate_manifest(files: dict[str, bytes]) -> None:
    manifest_name = "META-INF/manifest.xml"
    if manifest_name not in files:
        raise BuildError(f"missing {manifest_name}")

    root = ET.fromstring(files[manifest_name])
    full_path = f"{{{MANIFEST_NS}}}full-path"
    media_type = f"{{{MANIFEST_NS}}}media-type"
    entries = {
        element.attrib[full_path]: element.attrib.get(media_type, "")
        for element in root.findall(f"{{{MANIFEST_NS}}}file-entry")
    }

    for name in entries:
        if name.endswith("/"):
            if not any(path.startswith(name) for path in files):
                raise BuildError(f"manifest directory has no packaged files: {name}")
        elif name not in files:
            raise BuildError(f"manifest entry does not exist in the package: {name}")

    configuration_type = "application/vnd.sun.star.configuration-data"
    configuration_files = {
        name for name in files if PurePosixPath(name).suffix.lower() == ".xcu"
    }
    registered_configuration = {
        name for name, kind in entries.items() if kind == configuration_type
    }
    missing = sorted(configuration_files - registered_configuration)
    if missing:
        raise BuildError(
            "configuration files missing from META-INF/manifest.xml: "
            + ", ".join(missing)
        )


def validate_library_index(
    files: dict[str, bytes], index_path: str, member_suffix: str
) -> None:
    if index_path not in files:
        raise BuildError(f"missing {index_path}")

    root = ET.fromstring(files[index_path])
    name_attribute = f"{{{BASIC_LIBRARY_NS}}}name"
    indexed_members = set()
    for element in root.findall(f"{{{BASIC_LIBRARY_NS}}}element"):
        member_name = element.attrib[name_attribute]
        member_path = f"Libreplot/{member_name}{member_suffix}"
        indexed_members.add(member_path)
        if member_path not in files:
            raise BuildError(f"{index_path} references missing file: {member_path}")

    actual_members = {
        name
        for name in files
        if name.startswith("Libreplot/") and name.endswith(member_suffix)
    }
    unlisted = sorted(actual_members - indexed_members)
    if unlisted:
        raise BuildError(f"files missing from {index_path}: " + ", ".join(unlisted))


def validate_basic_library(files: dict[str, bytes]) -> None:
    validate_library_index(files, "Libreplot/script.xlb", ".xba")
    validate_library_index(files, "Libreplot/dialog.xlb", ".xdl")


def package_timestamp() -> tuple[int, int, int, int, int, int]:
    value = os.environ.get("SOURCE_DATE_EPOCH")
    if value is None:
        return (1980, 1, 1, 0, 0, 0)
    try:
        epoch = int(value)
    except ValueError as error:
        raise BuildError("SOURCE_DATE_EPOCH must be an integer") from error
    return time.gmtime(max(epoch, 315532800))[:6]


def write_archive(output: Path, files: dict[str, bytes]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    timestamp = package_timestamp()

    try:
        with zipfile.ZipFile(
            temporary,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
        ) as archive:
            for name in sorted(files):
                info = zipfile.ZipInfo(name, date_time=timestamp)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, files[name])
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def build(
    source: Path,
    output_dir: Path,
    requested_version: str | None,
    *,
    copyright_year: int | None = None,
    test_harness: Path | None = None,
) -> Path:
    paths = source_files(source)
    files = {
        path.relative_to(source).as_posix(): path.read_bytes()
        for path in paths
    }
    if "description.xml" not in files:
        raise BuildError("missing description.xml")

    if test_harness is not None:
        add_test_harness(files, test_harness)

    version = requested_version or description_version(files["description.xml"])
    validate_version(version)
    files["description.xml"] = set_description_version(files["description.xml"], version)
    update_copyright_files(
        files, copyright_year if copyright_year is not None else build_year()
    )

    validate_xml(files)
    validate_manifest(files)
    validate_basic_library(files)

    output = output_dir.resolve() / f"Libreplot-{version}.oxt"
    write_archive(output, files)
    return output


def main() -> int:
    args = parse_args()
    try:
        output = build(args.source.resolve(), args.output_dir, args.version)
    except BuildError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"Built {output}")
    print(f"SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
