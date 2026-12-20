"""Regenerate the public Studio sample from the original NOAA ALL file."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from sonar_integrity.survey import reconstruct

source = Path(sys.argv[1])
digest = hashlib.sha256(source.read_bytes()).hexdigest()
if digest != "7f9bee31d7ebb703a0d3d65564ad06ba4244378ee15d370f8eeb186013600ccd":
    raise ValueError("Expected the NOAA FA2806 sample")
with tempfile.TemporaryDirectory() as tmp:
    meta, layers = reconstruct(source, Path(tmp) / "survey", 2, "mean")
    payload = dict(meta, sha256=digest, depth_m=layers["mean"])
    target = Path(__file__).resolve().parents[1] / "demo" / "survey.json"
    target.write_text(json.dumps(payload, allow_nan=False, separators=(",", ":")), encoding="utf8")
