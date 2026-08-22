# Build and test LibrePlot

The build reads the complete extension from `src/`. It does not need LibreOffice or an existing OXT file.

## Build an OXT

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository root:

```sh
make test
make oxt
```

The default build reads the version from `src/description.xml` and writes the OXT to `dist/`. To set a version without changing `description.xml`, run:

```sh
make oxt VERSION=0.8-test
```

This command writes `dist/Libreplot-0.8-test.oxt`.

## What the build checks

`build_oxt.py` parses every XML-based source file. It also checks the extension manifest and the Basic module and dialog indexes. The builder updates the packaged copyright range to end with the build year without changing `src/`.

The build writes the files in a fixed order with fixed ZIP metadata. Identical source, version, and year inputs produce identical OXT files. If `SOURCE_DATE_EPOCH` is set, its year controls the copyright range.

`test_build_oxt.py` checks the package contents, version replacement, copyright range, `Ctrl+G` registration, readable Basic source, and reproducible output.

## Edit Basic source

Edit the `.xba` files under `src/Libreplot/` directly. Normal double quotes and apostrophes are valid in XML element text:

```basic
MsgBox "LibrePlot"
' A Basic comment
```

Keep the required XML escapes for ampersands and angle brackets: `&amp;`, `&lt;`, and `&gt;`.
