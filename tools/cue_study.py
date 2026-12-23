"""Insert known errors into clean survey lines and count what the cues find.

Usage: python tools/cue_study.py line.all line.kmall
The inserted errors are synthetic. The result says nothing about error types
that were not inserted.
"""

import sys
from pathlib import Path

import numpy as np

from sonar_integrity import checks
from sonar_integrity.survey import load_line


def main():
    print("recording,depth_error_percent,inserted_pings,found_pings,other_pings_listed")
    for name in sys.argv[1:]:
        points, _, (beam, head, track) = load_line(Path(name))
        ping = points[:, 3].astype(int)
        n = len(head)
        for error in (0, 0.05, 0.12, 0.2, 0.4):
            found = other = total = 0
            for seed in range(5):
                rng = np.random.default_rng(seed)
                bad = np.zeros(n, bool)
                if error:
                    bad[rng.choice(n, n // 20, replace=False)] = True
                # Each bad ping loses a random run covering 30-100% of its beams.
                width = rng.uniform(0.3, 1, n)
                left = rng.uniform(0, 1 - width)
                hit = bad[ping] & (beam >= left[ping]) & (beam < (left + width)[ping])
                trial = points.copy()
                trial[hit, 2] *= 1 - error
                _, result = checks.review(trial, beam, head, track)
                listed = np.array(result["ping_state"]) > 0
                total += bad.sum()
                found += (listed & bad).sum()
                other += (listed & ~bad).sum()
            print(f"{Path(name).name},{error * 100:.0f},{total},{found},{other}")


if __name__ == "__main__":
    main()
