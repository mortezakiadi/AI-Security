# Icons

These icons are from Tabler Icons 3.65.0, from the npm package `@tabler/icons`, under the MIT licence (see `LICENSE`).
Only the files used by the pages are copied, and they are unmodified.

How they were fetched: `npm pack @tabler/icons@3.65.0` in a temporary folder, then the needed files were copied from `package/icons/outline/`, and `package/LICENSE` was copied to `LICENSE`.

`scripts/build_pages.py` inlines each icon into the pages as SVG. While inlining it removes the `class` attribute and adds `aria-hidden="true"` so screen readers skip the picture. The files in this folder stay as they came from the package.
