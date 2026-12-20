# ROS 2 imaging sonar audit

Use a trusted rosbag2 directory containing metadata.yaml, a standalone .db3 file or a ROS 2 .mcap file. Run from an environment with the project installed. No ROS daemon or GPU is required.

```sh
python -m pip install .
sonar-audit ros2 dive.mcap --topic /sonar/polar --order near --origin-m 0.12 --resolution-m 0.01 --repair --out review
```

Replace the example geometry with the sensor settings. Substitute dive.db3 or the bag directory for dive.mcap. Use the directory for split recordings. Keep output outside it. Inspect review/index.html, pings.csv and audit.json. Use --bearings centers.csv for a measured or nominal beam table with header `beam,center_deg`, one zero-based index per column. Keep the table's calibration provenance.

## Before trusting the result

- Select exactly one CDR sensor_msgs/msg/Image topic containing polar mono8 or 8UC1 samples. Rows are range bins, columns are beams. Row padding is removed. Never pass a Cartesian fan display, a camera stream or a colorized screenshot. The reader cannot tell which mono8 images represent sonar. Custom vendor messages, arbitrary MCAP encodings and compressed images are outside this contract.
- Use --order far if the first stored row is farthest. The closest row is at origin-m. Each normalized row j lies at origin-m + j × resolution-m. Verify against device metadata. Split on scale, gain, mode or calibration changes before import. Changing frame IDs or dimensions cause rejection. Silent scale changes at fixed dimensions cannot be detected from Image.
- time_ns is header.stamp. receipt_ns is the storage timestamp (MCAP log time). Their difference includes clock offsets. It does not establish acquisition latency. Reader indices replace unavailable hardware ping IDs. No packet loss inference from IDs is possible. Time ordering follows the reader. Regressions in original storage order can be hidden by timestamp sorting.
- --repair creates a separate segmented view only. No interpolation or sensor-specific correction. Directory fingerprints hash sorted relative POSIX file names in UTF-8, each followed by a zero byte and the raw SHA-256 digest of that file. Use a dedicated input directory with all storage files inside it. Audit reports may contain private topic names and timestamps.

## Reproduce the transport checks

Install with `python -m pip install ".[audit,dev]"`. See [data layout](transfer.md) and the [Oculus download instructions](../README.md). The validation script uses small recordings and holds one constant-geometry run in memory.

```sh
python tools/check_ros2.py ../sonar-data path/to/aris_frame_meta.csv
python -m pip install mcap-ros2-support==0.7.0
python tools/check_mcap.py ../sonar-data/line.bag
```

| Source | Images per format | Fixed geometry runs |
|---|---:|---:|
| Oculus line | 243 | 1 |
| Oculus L-shape | 344 | 1 |
| Oculus circle | 906 | 1 |
| SOVIS Parquet | 496 | 4 |
| ARIS PGM 622–681 | 60 | 12 |

The first check converts real polar images with rosbags 0.11.11 into DB3 and MCAP. It adds row padding and a distractor topic. Each format matched all 2,049 images and the corresponding Image-only audit, including timestamps. The reference uses sequential indices, no bearings, gain or mode, and log time equal to header time. It intentionally omits fields unavailable in Image. No comparison spans run boundaries.

The second check uses an independent MCAP writer on the same 243 line images. Every pixel and both timestamps matched, including an injected log offset of 1,234,567 ns. This tests serialization and time handling. Neither check uses a native field-recorded ROS 2 bag or validates navigation accuracy.
