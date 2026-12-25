# Third-party components

- Three.js browser build, MIT. Distributed locally with [license](src/sonar_integrity/Three-LICENSE.txt). [Project](https://github.com/mrdoob/three.js).
- NOAA OCS Hydrography [BathyCube](https://github.com/noaa-ocs-hydrography/bathycube/tree/917dcac9668377b58dde6a1fdab4d875cd5804af), MIT. The Python cube.py module is included as _cube.py with its two unused Numba imports removed, and with one assertion and two bare except clauses written out. For the method comparison, tools/cube_fast.py loads it without log messages; the results are the same. See [license](src/sonar_integrity/BathyCube-LICENSE.txt).

- The web workspace uses the [GeographicLib JavaScript geodesic library](https://github.com/geographiclib/geographiclib-js), MIT. Its license accompanies the browser code in `demo/GeographicLib-LICENSE.txt`.

No endorsement by data providers is implied. External datasets remain subject to their own terms.

## Nautilus example

`demo/example.all.gz` and `demo/hero.json` are derived from one raw line of E/V Nautilus cruise NA080, NOAA Office of Ocean Exploration and Research, reduced to positions and depths.

## Greenland example

`demo/greenland.json` is a 3 m grid derived from one raw line of Inall et al. (2026), [doi:10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4](https://doi.org/10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4), NERC EDS UK Polar Data Centre. Contains data supplied by the Natural Environment Research Council under the [Open Government Licence v3.0](http://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
