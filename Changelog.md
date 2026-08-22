# Changelog

Record user-visible and maintenance changes here when they are committed. Keep
new entries under `Unreleased`, then move them into a versioned section when a
release is made.

## Unreleased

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
