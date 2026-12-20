"""Cross-check sonar-only ICP yaw increments against integrated gyro on common support."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from fusion import gyro
from navigation import clouds, icp, reference, rot

from sonar_integrity.clocks import compare, map_ns, read_bag
from sonar_integrity.motion import integrate, project


def experiment(path, folder):
    with np.load(folder / "beams.npz") as d:
        ns = d["header_ns"]
        t = (ns - ns[0]) * 1e-9
        scans = [
            a * [1, -1]
            for a in clouds(
                d,
                json.loads((folder / "summary.json").read_text())["resolution_m"],
                "all",
            )
        ]
    times, rates = gyro(path, ns[0])
    offsets = np.arange(-200, 201, 10)
    pairs = []
    for i in range(0, len(t) - 5, 5):
        j = i + 5
        if integrate(times, rates, t[i] - 0.2, t[j] + 0.2) is None:
            continue
        try:
            yaw = icp(scans[i], scans[j])[2]
        except ValueError:
            continue
        turns = [
            integrate(times, rates, t[i] + k / 1000, t[j] + k / 1000) for k in offsets
        ]
        pairs.append((i, j, yaw, turns))
    train = [p for p in pairs if p[1] < len(t) * 0.65]
    test = [p for p in pairs if p[0] >= len(t) * 0.65]

    def optimum(group):
        error = np.array([p[2] - np.array(p[3]) for p in group])
        return int(np.argmin(np.mean(abs(error), axis=0)))

    chosen = optimum(train)
    halves = [optimum(g) for g in (train[: len(train) // 2], train[len(train) // 2 :])]
    ref, ok = reference(path, ns)
    shifted, valid = reference(path, ns + int(offsets[chosen]) * 1000000)
    eval_pairs = [p for p in test if (ok & valid)[p[0] : p[1] + 1].all()]

    def step(k, poses):
        errors = []
        chain = []
        last = None
        for i, j, _, turns in eval_pairs:
            if i != last:
                position = poses[i, :2].copy()
                heading = poses[i, 2]
            delta = rot(-poses[i, 2]) @ (poses[j, :2] - poses[i, :2])
            xy, _, _ = project(
                scans[i], scans[j], None, None, turns[k], np.zeros(2), "uniform"
            )
            errors.append(np.sum((xy - delta) ** 2))
            position += rot(heading) @ xy
            heading += turns[k]
            last = j
            chain.append(np.sum((position - poses[j, :2]) ** 2))
        return [round(float(np.sqrt(np.mean(v)) * 1000), 4) for v in (errors, chain)]

    def score(k):
        delta = np.array(
            [turns[k] - (ref[j, 2] - ref[i, 2]) for i, j, _, turns in eval_pairs]
        )
        return round(float(np.rad2deg(np.sqrt(np.mean(delta**2)))), 5)

    return [
        path.stem,
        len(train),
        len(eval_pairs),
        offsets[chosen],
        *[offsets[k] for k in halves],
        score(20),
        score(chosen),
        *step(20, ref),
        *step(chosen, ref),
        *step(chosen, shifted),
    ]


if __name__ == "__main__":
    root, study, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=False)
    with (out / "injection.csv").open("w", newline="") as stream:
        control = csv.writer(stream)
        control.writerow(
            [
                "track",
                "offset_ms",
                "drift_ppm",
                "fit_ppm",
                "held_out_count",
                "max_error_ns",
            ]
        )
        for name in ("line", "L-shape", "circle"):
            with np.load(study / "near-40" / name / "beams.npz") as data:
                stamps = [int(v) for v in data["header_ns"]]
            for delay, ppm in [(0, 0), (80, 45), (-80, -45)]:
                truth = [
                    v + delay * 10**6 + round((v - stamps[0]) * ppm / 10**6)
                    for v in stamps
                ]
                result = compare(stamps, truth, anchor_budget_ms=0.001)
                n = result["held_out"]
                errors = [
                    abs(map_ns(result["proposal"], v) - t)
                    for v, t in zip(stamps[-n:], truth[-n:], strict=True)
                ]
                control.writerow(
                    [name, delay, ppm, round(result["apparent_ppm"], 6), n, max(errors)]
                )
    with (out / "alignment.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "track",
                "train",
                "held_out",
                "lag_ms",
                "early_ms",
                "late_ms",
                "raw_yaw_rmse_deg",
                "candidate_yaw_rmse_deg",
                "raw_step_mm",
                "raw_chain_mm",
                "gyro_shift_step_mm",
                "gyro_shift_chain_mm",
                "sonar_shift_step_mm",
                "sonar_shift_chain_mm",
            ]
        )
        for name in ("line", "L-shape", "circle"):
            bag = root / (name + ".bag")
            (out / (name + ".json")).write_text(
                json.dumps(read_bag(bag), indent=2) + "\n"
            )
            row = experiment(bag, study / "near-40" / name)
            writer.writerow(row)
            print(row)
