# GoldCoin

GoldCoin is a Python/Qt desktop application for optical spectroscopy. It imports
experimental spectra, simulates spectra from optical constants, exports figures,
and saves work in self-contained `.goldcoin` projects. The included extensions
provide Gaussian fitting, linear baseline correction, and Fourier amplitude spectra.

The current version is `0.1.0a1`, an alpha release candidate. The Windows installer
targets Windows 11 x64. Verify each release on its target desktop before publishing.

## Install on Windows

Download the Windows `setup.exe` attached to the version you want on the
[releases page](https://github.com/K-Takouti/GoldCoin/releases). Run it and launch
GoldCoin from the Start menu. The installer includes Python, runtime dependencies,
and the three analysis extensions. It installs for the current Windows user.

For an update, save your work, close GoldCoin, and run the new installer.
Uninstall through Windows Settings. Preferences and recovery files remain in the
per-user GoldCoin directories.

## Install a Python release

The `goldcoin-<version>-release.zip` archive contains the application wheel, three
extension wheels, source archives, dependency requirements, and notices. This route
requires CPython 3.13, a graphical desktop, and Qt's native platform libraries.
Builds use Python 3.13.15. Dependency availability varies by operating system and
architecture; verify desktop support on each intended platform.

Extract the archive and install all four wheels. For `0.1.0a1` on Linux or macOS,
run from the extracted directory:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-runtime.txt
.venv/bin/python -m pip install --no-deps goldcoin-0.1.0a1-py3-none-any.whl goldcoin_gaussian-0.1.0-py3-none-any.whl goldcoin_baseline-0.1.0-py3-none-any.whl goldcoin_fourier-0.1.0-py3-none-any.whl
.venv/bin/python -m pip check
.venv/bin/python -m app
```

For a Python installation on Windows, use `py -3.13` to create the environment and
`.venv\Scripts\python.exe` for its Python commands.

To upgrade a Python installation, install the new archive in a fresh environment
and verify your saved projects. Keep projects and exports outside the environment.
To uninstall, remove that environment and extracted archive.

## Use GoldCoin

Import a whitespace-delimited text file with exactly two numeric columns,
wavelength in nm and decadic absorbance, through **File → Import Data**. Include
at least two finite rows with strictly increasing or decreasing wavelengths.
Choose and enable an Experimental model, set its inputs, and press **Plot**.

The Literature panel offers Au, Ag, Ag (CRC), Ni, Co and Fe. Choose a material and
model, then set the inputs and plot. Select curves to use the analysis extensions.
Save editable work through **File → Save Project** and export images through
**File → Export Figure**. **Help → User Guide** explains the models and tools.

Settings, logs, and recovery copies use Qt's per-user GoldCoin directories. On
Linux, the defaults are `~/.config/GoldCoin/config.toml` and
`~/.local/share/GoldCoin/` for logs and recovery copies; XDG overrides are respected.
Autosave is disabled by default and can be enabled in Preferences. Save projects
explicitly and keep copies of important work before upgrading.

**Help → Check for updates…** checks GitHub releases when requested. Alpha and beta
installations include prereleases in the check; stable installations check stable
releases. Use the release-page button to download an update and run its installer.

**Help → Report a problem…** lets you review diagnostic information and either save
a ZIP or send it to the configured reporting service. Review the displayed report
contents before sending.

## Develop from source

Clone the repository and run from its root on Linux or macOS:

```sh
python3.13 scripts/develop.py setup
python3.13 scripts/develop.py run
```

On Windows, use PowerShell:

```powershell
py -3.13 scripts\develop.py setup
py -3.13 scripts\develop.py run
```

Setup creates `.dev/tools` for the pinned uv tool and `.dev/venv` for the locked
runtime dependencies. It installs GoldCoin and all three bundled extensions in
editable mode. Setup needs network access for packages that are not cached.

Restart the application after editing source files. Rerun setup after changing
package metadata or dependencies. Developer mode keeps preferences in
`app/.dev/config`, logs and recovery files in `app/.dev/data`, and caches in
`app/.dev/cache`.

To install the example extension, append `--extension extension_template` to the
setup command. Repeat `--extension PATH` for additional extensions. Setup installs
these without extra dependencies, so install any compatible additional dependencies
in `.dev/venv` first. See the [extension guide](extension_template/README.md).

## Build the Windows installer

Use Windows with 64-bit Python 3.13 and Inno Setup 6 installed. In PowerShell at
the source root, install the pinned build tool once:

```powershell
py -3.13 -m pip install uv==0.13.5
```

For subsequent updates from a Git checkout:

```powershell
.\scripts\update_windows.cmd
```

This pulls the current branch with `git pull --ff-only`, saves a previous build in
a timestamped folder, and builds a new installer. It stops if the pull fails.
Inno Setup is located through PATH, its standard folders, or Windows installation
records. An explicit compiler path can be supplied with `--iscc`.

To build the current source without pulling, including from a source archive:

```powershell
py -3.13 scripts\build_windows.py --archive-existing
```

Outputs are written under `dist/windows/<version>/`. The `GoldCoin` folder contains
the runnable application, and `GoldCoin-<version>-windows-x64-setup.exe` installs it.
`SHA256SUMS` contains the installer checksum. Previous build folders can be deleted
when no longer needed.

For a signed release, use `--bundle-only`, sign `GoldCoin/GoldCoin.exe`, then use
`--installer-only`. After signing the resulting installer, regenerate its checksum.

## Build Python releases

After developer setup, run from the source root on Linux or macOS:

```sh
.dev/tools/bin/python scripts/build_release.py
```

On Windows, use `.dev\tools\Scripts\python.exe scripts\build_release.py`.
The script checks the lock, exports hash-pinned runtime requirements, and builds
wheels and source archives for GoldCoin and the bundled extensions. It writes
`dist/goldcoin-<version>-release.zip`. Move the previous version's output directory
and ZIP aside before rebuilding that same version.

## Check a release

The repository includes a smoke-check script and a unittest suite. Run the smoke
check in the environment being verified. For the developer environment on Linux
or macOS:

```sh
QT_QPA_PLATFORM=offscreen .dev/venv/bin/python scripts/smoke_release.py --dev
```

Add `--extension selection_summary` if the example extension is installed, or use
`--extension KEY` for each additional extension. For an installed Python release,
use its interpreter and the absolute path to the smoke script, omitting `--dev`.

For the full suite, install the packaging tools needed by its installation checks
into the development environment, then run:

```sh
.dev/tools/bin/python -m uv pip install --python .dev/venv/bin/python pip==26.2.1 setuptools==84.0.0 wheel==0.48.0
QT_QPA_PLATFORM=offscreen .dev/venv/bin/python -m unittest discover -s tests
```

Offscreen checks cover application behavior without a display. Also verify native
launch, a simulation and analysis workflow, saved projects, and installation and
uninstallation on each supported desktop. Record results for the exact release
commit and artifacts being published.

Before building a new version, update the application version in `pyproject.toml`,
the compatible GoldCoin dependency pins in the extensions and template, and the
lock file. Publish the tested commit with a matching version tag and attach the
installer and checksums to its GitHub Release. Mark alpha versions as prereleases.

## License and attribution

GoldCoin's original code is licensed under GPL-3.0-only. See [LICENSE](LICENSE),
[AUTHORS.md](AUTHORS.md), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for
authorship, dependency notices, and the documented sources of bundled data and artwork.
