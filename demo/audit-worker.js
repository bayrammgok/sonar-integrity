"use strict";
importScripts("runtime.js");
onmessage = async ({ data: { file, order, threshold, compare } }) => {
  try {
    const kind = file ? file.name.split(".").pop().toLowerCase() : "demo";
    if (
      !["npz", "h5", "hdf5", "parquet", "demo"].includes(kind) ||
      file?.size > 128 * 1024 ** 2
    )
      throw Error("Choose NPZ, HDF5 or SOVIS Parquet up to 128 MiB.");
    const packages =
      kind === "parquet"
        ? ["pyarrow", "pillow"]
        : kind.startsWith("h")
          ? ["h5py"]
          : [];
    const bytes = file ? new Uint8Array(await file.arrayBuffer()) : null;
    postMessage(
      await compute(
        packages,
        {
          kind,
          threshold,
          compare,
          order,
          fingerprint: file ? await sha(bytes) : "",
        },
        file ? "input." + kind : null,
        bytes,
        "analyze",
      ),
    );
  } catch (e) {
    fail(e);
  }
};
