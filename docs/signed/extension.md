# Follow-up protocol after the first nine clips

The first Aracati 80% chain summed to 0.081 m while its surface position reference traveled 8.092 m. The existing detector can lock onto returns that barely move. Attenuating constraints alone cannot restore the lost motion. We therefore also test a different source of pose measurements. Keep the original runs, including gaps and regressions.

Lock this version before scoring any reserved excerpt. Six same-session, non-overlapping 154-frame excerpts near 35% and 65% of each recording were selected. We checked image dimensions, stream counts and timestamp spacing. These are new time intervals from the two field datasets, not new sites.

Use robust SE(2) fits to tracked sonar image features for adjacent and long measurements. Reject tracks failing forward/backward consistency. Retain the same strides, scoring, splits and nominal geometry as the [first protocol](protocol.md). For each long fit recompute the signed response of the first-return system at the tracked pose. This is a cross-check using a different measurement model. It does not differentiate the optical flow estimator. Keep unit weight if the probe is unavailable and count it. Keep the unchanged original sonar-only pipeline as a control.

Primary comparison: signed vs equal within the image tracking graph on the reserved clips. Also compare both with original equal weights on exactly matched intervals. Keep the cycle and shuffled controls. Require improvement across complete excerpts, including both sites. Report disconnections and stationary controls. No parameter tuning on the reserve.
