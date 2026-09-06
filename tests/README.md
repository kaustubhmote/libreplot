# Test LibrePlot

The unit tests cover OXT packaging and the headless integration-test runner. They do not start LibreOffice.

## Run unit tests

From the repository root, run:

```sh
make test
```

`test_build_oxt.py` checks the package contents, version replacement, copyright range, `Ctrl+G` registration, readable Basic source, and reproducible output. `test_run_lo_integration.py` checks the integration runner without an AppImage.

## Run headless integration tests

Use a local LibreOffice AppImage to test an OXT in LibreOffice itself:

```sh
make integration-test LO_APPIMAGE=/absolute/path/to/LibreOffice.AppImage
```

The target extracts the AppImage into a temporary directory. It creates a new LibreOffice profile, installs a test-only OXT as a user extension without showing its license prompt, and runs a non-interactive Basic macro. LibreOffice launches a disposable Python environment containing Matplotlib through LibrePlot's production rendering code. LibrePlot writes its configuration, generated Python script, PNG files, and documents below the temporary profile's `user/Libreplot/` directory.

The target does not read or write `~/.config/libreoffice`. It does not use `unopkg --shared`, so it does not modify the AppImage installation.

To test every AppImage in `build/appimages/`, run:

```sh
make integration-test-all
```

Set `LO_TEST_TIMEOUT` to change the per-command limit in seconds. Set `KEEP_LO_TEST_ARTIFACTS=1` to retain the temporary extraction, profile, OXT, generated figures, saved documents, and command logs after a run. By default, the runner removes its unique temporary directory after successful, failed, timed-out, and interrupted runs.

The Make target uses `uv run --with matplotlib` by default. This installs Matplotlib only in uv's disposable environment. To use another Matplotlib-capable interpreter, set `LO_TEST_PYTHON=/absolute/path/to/python`.

LibrePlot starts that interpreter with Python's `-E` and `-s` options. These options ignore LibreOffice's inherited Python environment and the user's site-packages directory before Python initializes. The test passes the selected interpreter directly, without a test-only wrapper.

## Inspect a visible test run

To watch the graphic changes, run the test from an interactive desktop terminal with `LO_TEST_VISIBLE=1`:

```sh
LO_TEST_VISIBLE=1 \
make integration-test LO_APPIMAGE=build/appimages/LibreOffice-26.2-x86_64.AppImage
```

The default remains headless. Visible mode shows four stages for 2.5 seconds each: Writer's initial plot, Writer's edited and resized plot, Impress's initial plot, and Impress's edited, resized, and repositioned plot. Between the initial and edited stages, the test saves, closes, and reopens each document. The test closes LibreOffice automatically after the last stage. It does not show a dialog or wait for terminal input.

LibreOffice generates both fixtures by launching Python through LibrePlot. The initial Matplotlib figure has a thick red line and the title `LIBREPLOT INITIAL`. The edited figure has a thick blue line and the title `LIBREPLOT EDITED`. Resize handles remain visible during each pause. Writer keeps one graphic and resizes it to 4700 by 2300 hundredths of a millimeter. Impress keeps one graphic, resizes it to 7600 by 3800, and moves it to 9800 by 5200.

Both applications call LibrePlot's production script generator, external Python launcher, status reader, and `GetImage()` routine. After reopening each document, the test restores the plot configuration from the selected graphic's metadata before rendering the edit. The runner verifies the generated Python script, distinct Matplotlib PNG markers, saved-document XML, geometry, and exact embedded PNG bytes.

The test does not automate the LibrePlot dialog or toolbar because the normal entry point opens a modal dialog. Use one visible manual smoke test to confirm that the toolbar button and `Ctrl+G` open the dialog.

The renderer unit tests execute the packaged Python runner with disposable scripts.
They cover syntax errors after a successful run, missing output, tracebacks,
nonzero exits, and timeouts. The LibreOffice harness also checks that syntax
errors, missing output, invalid images, and missing interpreters leave an
existing Writer figure unchanged.

Impress editing also checks that the figure's name and rotation survive an edit,
that unreadable replacements leave the original shape intact, and that one undo
and redo restore the original and edited metadata.

The integration profile path contains spaces, an apostrophe, and a Unicode
character. Both render stages therefore exercise URL decoding, Python string
escaping, and process argument quoting. Basic assertions also cover native paths
and Windows-style backslashes in generated Python literals.

Metadata checks cover source containing `§`, quotes, backslashes, and Unicode
through a document save/reopen cycle. They also cover legacy descriptions,
invalid lengths, unsupported versions, and truncated metadata without changing
the active configuration.

The harness loads the actual editor controls without opening a modal dialog.
It rejects invalid DPI, dimensions, and formats, then renders a 2-by-1-inch PNG
at 200 DPI and checks that it contains 400-by-200 pixels. Impress also exercises
Reset Position and undoes that change before saving the final fixture.
