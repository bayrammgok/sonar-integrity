"""Print the tables of the method comparison from the counts of every line.

Usage: python tools/noaa_report.py [noaa_methods.json]

The counts in tools/noaa_methods.json are used by default, so this needs no
download. Brackets hold 95% intervals from drawing whole cruises 10,000 times.
"""

import itertools
import json
import sys
from pathlib import Path

import numpy as np
from noaa_methods import CROWDS, LIMITS, SIZES, SLOPES, TIMES

COUNTS = Path(__file__).with_name("noaa_methods.json")
SHOWN = ["full", "stray", "scatter, two passes", "CUBE"]


class Sample:
    """Totals over the lines, and over 10,000 draws of the cruises."""

    def __init__(self, lines):
        self.lines = lines
        names, self.cruise = np.unique(
            [r["cruise"] for r in lines], return_inverse=True
        )
        self.cruises = len(names)
        draw = np.random.default_rng(2026).multinomial
        self.weights = draw(
            self.cruises, np.full(self.cruises, 1 / self.cruises), 10000
        )

    def sums(self, values):
        values = np.asarray(values, float)
        parts = np.array([values[self.cruise == c].sum(0) for c in range(self.cruises)])
        return values.sum(0), np.tensordot(self.weights, parts, 1)

    def rates(self, name=None, values=None):
        """5% or more, 2% or more, false marks, marks on rejected soundings."""
        if values is None:
            values = [r["marked"][name] for r in self.lines]
        size = self.sums([r["soundings"] for r in self.lines])
        return [rates(n, f) for n, f in zip(size, self.sums(values))]


def rates(n, f):
    with np.errstate(invalid="ignore", divide="ignore"):
        two = (f[..., 0] + f[..., 1]) / (n[..., 0] + n[..., 1])
        hit = f[..., :3].sum(-1) / f.sum(-1)
        return 100 * np.stack(
            [f[..., 0] / n[..., 0], two, f[..., 3] / n[..., 3], hit], -1
        )


def interval(value, draws, digits=1):
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return f"{value:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def table(title, sample):
    size = np.sum([r["soundings"] for r in sample.lines], 0)
    print(f"\n{title}: {len(sample.lines)} lines, {sample.cruises} cruises")
    print(f"rejected by 5% or more {size[0]:,}, by 2% or more {size[0] + size[1]:,}")
    print("method | 5% or more | 2% or more | false marks | marks on rejected")
    for name in sample.lines[0]["marked"]:
        value, draws = sample.rates(name)
        digits = (1, 1, 3, 1)
        cells = [interval(value[i], draws[:, i], d) for i, d in enumerate(digits)]
        print(name, *cells, sep=" | ")


def differences(sample):
    print("\nDifferences in percentage points")
    for a, b in (
        ("full", "stray"),
        ("scatter, two passes", "full"),
        ("stray or CUBE", "CUBE"),
    ):
        (value, draws), (value_b, draws_b) = sample.rates(a), sample.rates(b)
        gap, spread = value - value_b, draws - draws_b
        print(
            f"{a} minus {b}: 2% or more {interval(gap[1], spread[:, 1])},",
            f"false marks {interval(gap[2], spread[:, 2], 3)}",
        )


def equal_marks(sample, share=0.1):
    """Compare two curves at the same share of false marks."""
    found = {}
    for name in ("scatter, two passes", "CUBE"):
        curve = np.array([r["curves"][name] for r in sample.lines])
        runs = [sample.rates(values=curve[:, i]) for i in range(curve.shape[1])]
        value = np.array([r[0] for r in runs])
        draws = np.array([r[1] for r in runs])

        def at(rate, marks):
            order = np.argsort(marks)
            marks = np.log(np.maximum(marks[order], 1e-6))
            return np.interp(np.log(share), marks, rate[order])

        found[name] = (
            at(value[:, 1], value[:, 2]),
            np.array([at(draws[:, i, 1], draws[:, i, 2]) for i in range(10000)]),
        )
    (a, da), (b, db) = found.values()
    print(f"\nAt {share}% false marks: scatter {a:.1f}, CUBE {b:.1f},", end=" ")
    print("difference", interval(a - b, da - db))


def curves(sample):
    print("\nCurves: setting, 2% or more, false marks")
    for name, settings in (("scatter, two passes", TIMES[1:-1]), ("CUBE", LIMITS)):
        curve = np.array([r["curves"][name] for r in sample.lines])
        print(name, end=": ")
        for i, setting in enumerate(settings):
            value = sample.rates(values=curve[:, i])[0]
            print(f"{setting:g} {value[1]:.1f} {value[2]:.3f}", end="; ")
        print()


def spread_over_lines(sample):
    print("\nFalse marks per line: median, highest, share of the three highest lines")
    accepted = np.array([r["soundings"][3] for r in sample.lines])
    for name in SHOWN:
        marks = np.array([r["marked"][name][3] for r in sample.lines])
        rate = 100 * marks / accepted
        top = 100 * np.sort(marks)[-3:].sum() / marks.sum()
        print(f"{name}: {np.median(rate):.3f}, {rate.max():.1f}, {top:.0f}")


def shares(title, values, labels):
    print(f"\n{title}: soundings, then marked by: {' | '.join(SHOWN)} (%)")
    for label, (n, *marks) in zip(labels, np.sum(values, 0)):
        print(label, f"{n:,}", *(f"{100 * m / n:.2f}" for m in marks), sep=" | ")


def explain(sample):
    lines = sample.lines

    def steps(edges, unit):
        return [f"{a:g} to {b:g}{unit}" for a, b in itertools.pairwise(edges)]

    percent = [100 * s for s in SIZES]
    shares(
        "Size", [r["size"] for r in lines], [*steps(percent[:-1], "%"), "20% or more"]
    )
    flags = sorted({f for r in lines for f in r["flag"]}, key=int)
    none = [0] * 5
    shares(
        "Flag value, 2% or more",
        [[r["flag"].get(f, none) for f in flags] for r in lines],
        flags,
    )
    shares("Slope, accepted", [r["slope"] for r in lines], steps(SLOPES, " degrees"))
    crowds = steps([0, 10, 25, 50, 100], "%")
    assert len(crowds) == len(CROWDS) - 1
    shares("Wrong neighbours, 2% or more", [r["crowd"] for r in lines], crowds)
    wide = [r["wide window"] for r in lines]
    shares("Size from a wider window", wide, ["5% or more", "2% or more"])
    overlap = np.sum([r["overlap"] for r in lines], 0)
    names = "both", "only CUBE", "only stray", "neither"
    print("\nStray rule and CUBE, 2% or more:", end=" ")
    parts = zip(names, 100 * overlap / overlap.sum())
    print(", ".join(f"{n} {v:.1f}%" for n, v in parts))


def maps(sample):
    print("\nMaps: compared nodes, off by more than 2%, lost, reduction, lines")
    mean = ["all soundings", "full", "stray", "scatter, two passes"]
    for title, names in (("mean map", mean), ("CUBE map", ["all soundings", "stray"])):
        values = np.array([r[title] for r in sample.lines])
        total, draws = sample.sums(values)
        for i, name in enumerate(names):
            nodes, off, lost = total[i].astype(int)
            print(f"{title}, {name}: {nodes:,} | {off:,} | {lost:,}", end="")
            if i:
                cut = 100 * (1 - total[i, 1] / total[0, 1])
                spread = 100 * (1 - draws[:, i, 1] / draws[:, 0, 1])
                change = np.sign(values[:, i, 1] - values[:, 0, 1])
                better, same, worse = ((change == s).sum() for s in (-1, 0, 1))
                print(f" | {interval(cut, spread, 0)}%", end="")
                print(f" | better {better}, same {same}, worse {worse}", end="")
            print()


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else COUNTS
    lines = json.loads(source.read_text(encoding="utf-8"))
    from noaa_methods import TUNING, rows

    tuned = {"/".join(r["raw"].split("/")[:2]) for r in rows()[:TUNING]}
    everything = Sample(lines)
    table("All test lines", everything)
    new = [r for r in lines if r["cruise"] not in tuned]
    table("Cruises that are not in the tuning set", Sample(new))
    for ship in sorted({r["cruise"].split("/")[0] for r in lines}):
        chosen = [r for r in lines if r["cruise"].startswith(ship)]
        table(ship, Sample(chosen))
    for part in (differences, equal_marks, curves, spread_over_lines, explain, maps):
        part(everything)


if __name__ == "__main__":
    main()
