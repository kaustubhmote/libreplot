# <img src="src/icons/libreplot.png" height="32" alt=""> LibrePlot

LibrePlot is a LibreOffice extension for creating figures and animations with Python from inside LibreOffice. It is heavily inspired by [TexMaths](https://github.com/sp1ritCS/TexMaths).

[![Watch the 24-second LibrePlot demo](docs/libreplot-demo-poster.png)](docs/libreplot-demo.mp4)

## Requirements

LibrePlot works with non-sandboxed LibreOffice installations, including AppImages and distribution packages, such as those installed with APT or DNF. It does not work with sandboxed Snap or Flatpak installations.

LibrePlot requires Python and the Python packages used by the submitted code. The default presets use Matplotlib. Animated GIF output also depends on the writer selected in the animation code.

> [!WARNING]
> LibrePlot executes arbitrary Python code with full system access. Use it with extreme caution, and run only code that you trust.

## What LibrePlot does

LibrePlot provides a code editor inside LibreOffice with presets for Matplotlib figures and animations. It supports PNG and SVG figures, as well as animated GIF output.

Each inserted graphic stores the Python source and output settings used to create it. When the graphic is selected again, LibrePlot restores those settings and reads the current size and position from the document. The graphic can then be edited and regenerated.

LibrePlot also provides:

- configurable Python and external-editor paths;
- editable figure, animation, and custom-code presets;
- code history for recently generated graphics;
- control over the output size, position, resolution, and save command;
- a LibreOffice toolbar in Writer and Impress;
- the `Ctrl+G` shortcut on Linux and Windows, or `Cmd+G` on macOS.

LibrePlot stores its configuration and temporary files in the LibreOffice user directory under `Libreplot/`.

See [the architecture overview](docs/architecture.md) for the extension internals. See [build instructions](build/README.md) to package an OXT, and [test instructions](tests/README.md) to run the test suite.
