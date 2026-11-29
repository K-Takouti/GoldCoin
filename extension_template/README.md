# GoldCoin extensions

Extensions are Python distributions registered through the `goldcoin.extensions`
entry-point group. Installing a distribution registers it automatically; GoldCoin
loads installed entries at startup. There is no built-in extension list, config
switch, or separate registration command.

Gaussian Fit lives in `extensions/gaussian_fit/goldcoin_gaussian`. Its panel,
controller, numerical fitting, worker, result model, figure tool, renderer, and
icon belong to that package. The `extension_template` directory is a working
selection-summary extension you can copy and adapt.

## 1. Prepare the application environment

Use Python 3.13. Run these commands from the GoldCoin repository root:

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

On Windows, activate with `.venv\Scripts\activate` instead. If you already have
GoldCoin installed, activate its existing environment. Always install extensions
with the same Python interpreter that runs GoldCoin.

Gaussian Fit is now optional. To install it from this repository:

```sh
python -m pip install -e ./extensions/gaussian_fit
```

Installing only the GoldCoin Python package requires installing extensions
separately. The repository's `scripts/develop.py setup` command installs all three
bundled extensions, and the Windows build includes them. NumPy, SciPy, Qt, and
Matplotlib are also used by core simulations and plotting.

## 2. Create an extension

Copy `extension_template` to a new directory outside the GoldCoin package. Remove
any copied `build` and `*.egg-info` directories. Rename the `goldcoin_example`
package to a unique import name, and edit the copy's `pyproject.toml`:

- Set a unique distribution `name` and your extension's `version`.
- Declare supported Python and GoldCoin versions and additional dependencies.
- Set an entry in `[project.entry-points."goldcoin.extensions"]` pointing to your
  package's exported `extension` object, following the existing template.
- Update `[tool.setuptools.package-data]` to include icons and other assets under
  the renamed package.

The distribution name, import package name, and extension key serve different
purposes. The distribution name is used by pip; the import name appears before
`:extension`; the extension key identifies UI, actions, and saved project state.
Keep the key stable once users have saved projects with it. Use the same key for
the entry-point name for clarity. Keys must be nonempty and unique; `experimental`,
`literature`, and `lines` are reserved by the application.

## 3. Implement the panel and controller

Adapt `SummaryPanel` and `SummaryController` in the copied package:

1. Provide a `create_view` callable that returns a new `QWidget` without arguments.
2. Provide a `create_controller(context, panel)` callable that returns an
   `ExtensionController` subclass. Put extension-specific wiring in this controller.
3. Export an `ExtensionDefinition` instance with `key`, `title`, `icon`,
   `create_view`, and `create_controller` (see the template's `extension` object).

Import `ExtensionController` from `app.extensions.api` and `ExtensionDefinition`
from `app.extensions.registry`. A packaged icon can use
`Path(__file__).with_name("summary.svg")`. Paths and `QIcon` instances are themed
by the host, as are string names of existing core icons. Package asset paths must
be independent of the current working directory.

Use the supplied `ExtensionContext` to integrate:

- `context.open_panel()` opens your panel and expands the sidebar.
- `context.lines` accesses plotted lines and selection; `context.canvas` accesses
  the shared figure.
- `context.connect(signal, callback)` tracks connections, reports callback errors,
  and disconnects during cleanup. Use it for connections to shared objects.
- `context.register_action("summarize", "Selection summary…", callback)` adds a
  line context-menu action. The host prefixes the action key with your extension
  key. The callback receives selected line IDs.
- `context.register_tool(tool, conflicts_with=(), interaction=True)` registers a
  figure tool and tracks cleanup. Choose a globally unique `tool.name_tool`, such
  as `your_key.range`. Interactive tools automatically conflict with other
  interaction tools; declare additional conflicts when needed.
- `context.add_bundle(bundle)` tags each output line with your extension key and
  adds it to the shared figure. Keep result interpretation inside your extension.
- `context.config` provides the application's configuration store. Keep your own
  settings/defaults in the extension; the template persists settings/results as
  project state rather than adding fields to core configuration models.

The host owns panel/controller creation and registration. Do not add entries to
`MainView`, `MainController`, the registry source, or core configuration.

## 4. Support projects and cleanup

Override only the lifecycle methods your extension needs:

- `capture_state()` returns project-serializable settings/results: dictionaries,
  lists, scalars, and NumPy arrays are supported. Include a version if your state
  schema needs migration.
- `prepare_state(state, lines)` validates and prepares saved state without changing
  the running session. `lines` maps IDs to the project curves being loaded.
- `restore_state(prepared)` applies the prepared state.
- `clear_session()` clears results and transient interaction state.
- `busy` reports active work so project switching/closing can be deferred.
- `shutdown()` stops background work and releases resources you own.

Emit `state_changed` when extension settings or results change. The host uses the
initial captured state when loading a project without state for your extension.
It retains unavailable extensions' saved state so saving a project without an
extension does not discard its data. Saved curves remain usable; extension-specific
actions and tools return after reinstallation and restart.

The current project format is version 4. The application migrates versions 1–3
when loading, including the older top-level Gaussian state and numeric sidebar
sections. Migration removes saved parameter settings for retired experimental
models and obsolete Mie inputs; saved curves are retained.

## 5. Install and register

From the activated GoldCoin environment, install the copied directory:

```sh
python -m pip install -e /path/to/your-extension
```

Editable mode uses your source files directly. Restart GoldCoin after changing
registration metadata, and reinstall if you change `pyproject.toml`. Copying a
folder alone does **not** register an extension.

For distribution, build and install a wheel:

```sh
python -m pip wheel --no-deps /path/to/your-extension -w dist
python -m pip install /path/to/dist/your_extension-0.1.0-py3-none-any.whl
```

Pip installs declared runtime dependencies normally. Build tools may require
network access. No custom installer or additional plugin framework is needed.

To try the supplied template directly from the repository root:

```sh
python -m pip install -e ./extension_template
python -m app
```

**Manual steps:** copy/rename and implement your package, install it in the right
environment, and restart GoldCoin. Sidebar registration, action registration
through the context, and project lifecycle integration are automatic.

## 6. Use and remove an extension

Select the extension under **Extensions** in the sidebar. For the template,
select curves and click **Calculate**, or use **Selection summary…** from a line's
context menu. For Gaussian Fit, select source curves, choose a range, then create
or update fits. Its Results panel provides fit history, residual plots, and controls to update
selected fits.

Startup failures appear in the status bar and application log; other extensions
continue loading. To inspect the environment's registration metadata:

```sh
python -c 'from importlib.metadata import entry_points; print(list(entry_points(group="goldcoin.extensions")))'
```

Uninstall using the distribution name and restart GoldCoin:

```sh
python -m pip uninstall goldcoin-example
```

Use `goldcoin-gaussian` to remove Gaussian Fit. Core plotting and simulations work
without it. Discovery runs once at startup; installation/removal is not hot-reloaded.

## 7. Run the extension checks

From the repository root, with GoldCoin and all three bundled extensions installed:

```sh
python -m pip install setuptools wheel
QT_QPA_PLATFORM=offscreen python -m unittest tests.extensions.test_extensions tests.extensions.test_installation tests.analysis.test_gaussian tests.projects.test_projects tests.application.test_application tests.resources.test_icons
```

On Windows, set `QT_QPA_PLATFORM=offscreen` separately before running Python.
Installation tests build wheels locally without dependency downloads, check bundled
icons and metadata, load installed packages outside their source directories, and
verify editable registration and uninstall in a temporary environment. The other
checks cover discovery failures, lifecycle cleanup, project state, Gaussian Fit,
and core startup with Gaussian imports unavailable.
