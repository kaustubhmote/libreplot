# Changelog

Record user-visible and maintenance changes here when they are committed.

## 0.8-dev

### Added

- Add a short LibrePlot demo video and clickable poster to the README.

### Fixed

- Restore the Custom preset in the LibrePlot dialog.
- Make Reset work in the main dialog and the configuration editor.
- Preserve a graphic's creation timestamp when it is regenerated.
- Apply the saved Matplotlib configuration when generating a figure.
- Store LibrePlot code metadata on figures inserted in Writer.
- Regenerate Writer figures in place to preserve their text anchor and size.

## 0.7

### Added

- Add the LibrePlot toolbar to Writer and Impress.
- Bind `Ctrl+G` to the LibrePlot dialog in Writer and Impress.
- Add a root `Makefile` and a Python builder that creates deterministic `.oxt`
  packages in `dist/`.
- Add tests for the package contents, metadata, shortcut registration,
  reproducible builds, and generated copyright dates.

### Changed

- Replace the former extension build scripts with the Python builder.
- Update copyright text in generated extension files through the current build
  year. The source files remain unchanged.
- Set the license copyright range to `2022-2026`.
