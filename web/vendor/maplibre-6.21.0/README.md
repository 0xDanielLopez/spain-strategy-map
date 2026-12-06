# MapLibre GL JS 6.21.0 (vendored)

- Source: the npm package `maplibre-gl@6.21.0`, tarball `https://registry.npmjs.org/maplibre-gl/-/maplibre-gl-6.21.0.tgz`
  (sha512 integrity checked against the registry on 06-12-2026). Files copied: `dist/maplibre-gl.mjs`, `dist/maplibre-gl-worker.mjs`, `dist/maplibre-gl.css` and `LICENSE.txt` (the empty `maplibre-gl-shared.mjs` is not used).
- Licence: BSD 3-Clause, see `LICENSE.txt`.
- One edit: in `maplibre-gl.mjs` and `maplibre-gl-worker.mjs`, the object key `"<U+2014>":` of the vertical punctuation table is written
  as the escape `"\u2014":` (the same string for JavaScript), because this repo keeps that character out of every file.
- The folder name carries the version, so a new version is a new folder and no `?v=` is needed. The Pages workflow minifies
  only `web/*/*.js|css`, one level deep, so these files ship as they are.
