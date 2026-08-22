# LibrePlot

LibrePlot is a LibreOffice extension for creating figures and animations with Python from inside Libreoffice. Here is a what it should look like:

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

## Requirements

LibrePlot requires LibreOffice, Python, and the Python packages used by the submitted code. The default presets use Matplotlib. Animated GIF output also depends on the writer selected in the animation code.

LibrePlot stores its configuration and temporary files in the LibreOffice user directory under `Libreplot/`.

See [the architecture overview](docs/architecture.md) for the extension internals. Build and test instructions are kept with the scripts in [build_tools](build_tools/README.md).
