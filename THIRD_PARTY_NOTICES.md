# Third-party notices

## Runtime components

The table summarizes the licenses listed by GoldCoin's runtime dependencies and
the bootloader used in frozen builds. Dependency versions are recorded in
`uv.lock` and in the source release's `requirements-runtime.txt`.

| Component | Upstream license summary |
| --- | --- |
| Python | PSF license and historical licenses in Python's LICENSE.txt |
| PyQt6 | GPL-3.0-only |
| Qt6 (PyQt6-Qt6 wheels) | LGPLv3 and additional Qt distribution notices |
| PyQt6-sip | BSD-2-Clause |
| Matplotlib | Matplotlib license and additional DejaVu and STIX font licenses |
| NumPy | BSD-3-Clause and bundled component licenses |
| SciPy | BSD-3-Clause and bundled component licenses |
| miepython | MIT |
| numba | BSD and bundled third-party notices |
| llvmlite / LLVM | BSD-2-Clause and Apache-2.0 WITH LLVM-exception |
| contourpy | BSD-3-Clause |
| cycler | BSD-3-Clause |
| fonttools | MIT and LICENSE.external |
| kiwisolver | BSD-3-Clause |
| packaging | Apache-2.0 OR BSD-2-Clause |
| Pillow | MIT-CMU and bundled component notices |
| pyparsing | MIT |
| python-dateutil | Apache-2.0 OR BSD-3-Clause |
| six | MIT |
| tzdata | Apache-2.0 and included timezone-data notices |
| sentry-sdk | MIT |
| urllib3 | MIT |
| certifi | MPL-2.0 |
| tomli-w | MIT |
| PyInstaller bootloader (frozen builds) | GPLv2-or-later with the upstream distribution exception (see COPYING.txt) |

Python packages include their license files in their distribution metadata.
In one-folder builds, look under `_internal` for package metadata,
`licenses/python/LICENSE.txt` for Python's license, and `mpl-data/fonts` within
Matplotlib's resources for font notices.

Upstream references include [Python](https://docs.python.org/3.13/license.html),
[PyQt](https://riverbankcomputing.com/software/pyqt/intro),
[Qt](https://www.qt.io/licensing/open-source-lgpl-obligations), and
[PyInstaller](https://pyinstaller.org/en/stable/license.html).

## Literature data

The opening rows of five optical tables in `app/simulations/lit/lit_data` match
entries in “Optical Properties of Selected Elements” by J. H. Weaver and
H. P. R. Frederikse, in David R. Lide (ed.), *CRC Handbook of Chemistry and
Physics*, 90th ed., CD-ROM version, CRC Press/Taylor and Francis, Boca Raton,
2010. Page numbers below count from the first page of the CD-ROM PDF.

| Application table | Matching entry | PDF page |
| --- | --- | --- |
| Au.dat | Gold, electropolished Au (110) | 2093 |
| Ag_crc.dat | Silver | 2107 |
| Ni.dat | Nickel | 2099 |
| Co_s.dat | Cobalt, single crystal, electric field parallel to the c axis | 2091 |
| Fe.dat | Iron | 2096 |

The source of the separate silver table `Ag.dat` is undocumented.

## Other resources

- Experimental spectra are stored in `app/simulations/exp/exp_data`.
- SVG artwork is included in `app/resources`, the built-in extensions, and the extension template.
