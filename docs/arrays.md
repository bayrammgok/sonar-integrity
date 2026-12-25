# Audit a recording from your lab

From the checkout, run `python -m pip install ".[audit]"` in a fresh Python 3.11 or 3.12 environment. For NPZ alone, `python -m pip install "."` suffices. Use trusted local files. This adapter requires the schema below, not a vendor-specific HDF5 layout.

## Try the interface

Run this Python example from a writable directory. The input is synthetic. The missing time interval is intentional.

```python
import numpy as np

images = np.zeros((5, 128, 32), dtype=np.uint8)
images[:, 48:53, :] = 160
data = dict(
    images=images,
    time_ns=np.array([0, 1, 2, 7, 8], dtype=np.int64) * 100000000,
    ping_id=np.arange(5),
    resolution_m=0.02,
    origin_m=0.0,
)
np.savez("survey.npz", **data)
```

```sh
sonar-audit arrays survey.npz --order near --repair --out review
```

Open review/index.html. Check review/pings.csv for the break before ping 3. Use a fresh output path each time. Repair only assigns segments. It does not fill the gap. See [output policy](repair.md).

For HDF5, store the same keys as root datasets in a new file:

```python
import h5py

with h5py.File("survey.h5", "x") as f:
    for key, value in data.items():
        f[key] = value
```

Run the same command with survey.h5 and a different output path. HDF5 reads one image at a time. Metadata and report rows still grow with recording length. NPZ materializes the image stack. For in-memory use, pass `iter_arrays(data, order="near")` from `sonar_integrity.arrays` to `sonar_integrity.inspection.inspect`.

## Export contract

- images: uint8 [ping, range bin, beam]. Use original polar samples. Do not rescale each frame or export a rendered fan. Use --order far if the first row is farthest. Beam columns always retain their order.
- time_ns and ping_id: integer vectors of length N in recording order. Preserve gaps and resets. Use one timestamp domain. Never manufacture sensor IDs or acquisition times from a row index in a field study.
- resolution_m and origin_m: scalars or length N. Range at normalized row j is origin_m + j * resolution_m. Verify the device's bin convention.
- Optional bearings_deg: strictly monotone beam centers [beam] or [ping, beam]. Optional gain, integer mode and integer receipt_ns: length N. Only compare receipt and acquisition times when clocks are aligned.
- Keep dimensions fixed per file. Use separate exports for dimension changes. Store only numeric datasets. No external links, virtual datasets or pickled arrays.

## Evidence and independent trial

Run `python tools/check_arrays.py ../sonar-data/line.bag ../sonar-data/L-shape.bag ../sonar-data/circle.bag` after downloading the [three recordings](../README.md). This small-recording check materializes the input in memory. Across 243 + 344 + 906 pings, both exports reproduced the native detector audit and segment boundaries exactly. This excludes auxiliary ROS streams and fingerprint-specific repairs. The two exports share the same source decoder. This checks transfer fidelity, not independent sensor accuracy.

For an independent trial, choose a short recording with an event known from a separate log and a quiet control. Record the event times and clock basis before opening the report. Count missed events and false alerts in both intervals. Compare time spent against manual inspection. Record the sensor model, decoder version, parameters, setup time, first obstacle and whether a finding changed an analysis decision. Include negative results. Share only aggregate feedback or a synthetic reproducer with permission. Keep raw reports, positions, identifiers and timestamps private.
