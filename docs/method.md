# First-return sensitivity

A bright hit can be fragile when a weaker echo closer to the sonar sits just below the threshold. A weak crossing can be stable when another hit immediately behind it would take its place. The two competing mechanisms explain why ranking by the crossing alone may fail.

## Claim and proof

For one near-first beam take the median s of each consecutive triple of uint8 intensities, retaining only valid centers. Let j be the first center with s[j] ≥ T. If none exists, abstain. Let k be the largest available bin offset whose distance is at most the tolerance. Compare offsets using the same floating-point multiplication as the replay.

For arbitrary independent integer pixel edits with maximum absolute change e, the smallest budget that can move this pick outside [j−k, j+k] or remove it is

```text
early = T − max s[i] for i < j−k       (infinity for an empty prefix)
late  = max { s[i] | i ≤ j+k } − T + 1
cost  = min(early, late)
```

More explicitly, late = 1 + max { s[i] − T | i ≤ j+k }. The extra count enforces a strict fall below threshold. The early prefix excludes the boundary because a move of exactly the tolerance is allowed.

The median is monotone in every coordinate. The componentwise smallest and largest possible inputs are the entire beam shifted by −e and +e with saturation. Median commutes with either clipped shift, including on overlapping windows. The upper extreme alone can establish the earliest attainable crossing. The lower extreme alone can suppress every crossing through the last acceptable center. These are exhaustive failure modes and each bound is attainable. Thus all edits with e < cost preserve a pick within tolerance, and some edit at equality breaks it. One prefix maximum per beam gives linear work in image size.

The crossing comparator uses s[j] − T + 1. The prefix comparator uses late alone. Neither accounts for a newly visible earlier echo. Tests enumerate all 243 five-bin inputs over {0,1,2} and all their edited versions at T=2 for three tolerances. Values above 2 cannot improve the minimum cost in that experiment.

## Replay protocol

Each recording is processed in bag order. A pair needs consecutive ping IDs, increasing header time, nondecreasing bag time and a header interval no larger than twice the median over otherwise eligible pairs. Gaps and counter wraps are excluded. A missing current hit has no score. A missing next hit counts as a dropout. A present next hit farther than the tolerance counts as a jump. Each comparison uses the same beam index. No pose compensation is applied.

The score uses only the current image. Retention cutoffs use each recording's score distribution offline. At the cutoff each tied item receives the same fractional weight to reach the target count. Scores are ranked globally within each sequence, so selection can change the spatial or temporal mix. Pings and beams are correlated. These are descriptive results on three tracks, with no independent holdout or claim of generalization. Next steps include synchronized pose and surveyed targets, spatial coverage checks and a frozen cutoff on a new site.

## Output contract

- summary.json records geometry, parameters, hit and event counts and risk by retention percentage. An empty risk object means no eligible observations.
- pings.csv gives both clocks in ns and event counts by source ping. The last row has no successor.
- beams.npz contains center_bin (zero-based after ordering, −1 missing), break_cost, crossing_cost and prefix_cost in intensity counts (zero missing). Each has shape pings × beams. bearings_raw retains the message convention. ping_id, header_ns and bag_ns index rows. eligible, jump and dropout have one fewer row and refer to the transition starting at that row.
- Resolution converts bin differences to metres. Absolute range origin, blind zones, gain compensation, multipath, mounting and beam geometry must be established independently. Geometry changes require splitting a recording. The adapter expects a single 8UC1 or mono8 image per ping with one column per bearing. Memory grows with ping count times beam count plus a working image.

