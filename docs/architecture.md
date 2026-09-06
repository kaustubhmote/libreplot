# How LibrePlot is put together

LibrePlot is a LibreOffice Basic library packaged as an OXT file. The OXT is a ZIP archive with extension metadata at its root. LibreOffice installs the `Libreplot/` directory as an application-level Basic library.

## Macro flow

The toolbar and `Ctrl+G` dispatch the script URL for `Libreplot.Libreplot_DialogHandler.Main`. `Main` creates the configuration dictionaries and opens `Libreplot_GUI`.

`Libreplot_DialogHandler.xba` owns the main dialog. It reads the selected LibreOffice object, populates the controls, and sends button events to the figure-generation code.

`Libreplot_ConfigHandler.xba` owns the runtime configuration. It stores paths, the Python executable, default snippets, figure properties, and command history.

`Libreplot_MakeFigure.xba` turns the dialog state into a temporary Python script. It runs the selected Python executable, waits for the output file, and inserts or replaces the resulting graphic in Writer or Impress.

`Libreplot_Tools.xba` contains shared file, path, date, process, and LibreOffice object helpers.

The `.xdl` files describe the dialogs. `script.xlb` lists the Basic modules, and `dialog.xlb` lists the dialogs. A new module or dialog needs both its source file and a matching entry in the relevant `.xlb` file.

## Package registration

`description.xml` gives LibreOffice the extension identifier, version, display name, icon, license, and update URL. The identifier remains `vnd.basicaddonbuilder.libreplot` so packages built here upgrade the releases produced by BasicAddonBuilder.

`META-INF/manifest.xml` declares the Basic library and each LibreOffice configuration fragment. The build fails when a packaged `.xcu` file has no manifest entry.

`Addons.xcu` registers the toolbar command and icon for Writer and Impress. The two files under `Office/UI/` give that toolbar a stable name in each application.

`Accelerators.xcu` writes `G_MOD1` into the Writer and Impress accelerator tables. `MOD1` means Ctrl on Linux and Windows, and Command on macOS. The command points to the same `Main` macro as the toolbar.

## Build flow

`build/build_oxt.py` reads every file under `src/`, changes the version only in memory, parses all XML-based files, checks the manifest and Basic module index, and writes a sorted ZIP archive. It gives every ZIP member a fixed timestamp and permission mode, so the same source and version produce the same SHA-256 digest.

Each render uses a unique directory below the profile's `Libreplot/tmp/` folder.
The packaged `python/render.py` runner starts the generated script in a child
process, captures its output, and reports errors even when the script cannot
compile. It requires a nonempty output file and limits the child process to
120 seconds. LibreOffice checks that the file is a readable graphic before
inserting it. The script, status, and process log remain in the render directory
for troubleshooting.

Graphic descriptions start with `LibrePlot:1` and a newline, followed by seven
length-prefixed strings: source, format, DPI, interpreter, save command, creation
time, and modification time. Each field is its decimal length, a colon, and the
exact string. Lengths use LibreOffice Basic's `Len` units. Fields can contain
colons, newlines, and `§` without escaping. The reader validates all lengths,
the version, output format, and positive DPI before updating the configuration.
Existing seven-field `§` descriptions remain readable and migrate on regeneration.
