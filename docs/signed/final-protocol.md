# Final follow-up • signed contribution beyond cycle consistency

On the six reserved windows the image tracker frequently broke continuity. Cycle-only weighting improved the original distance score on all six, including two fragmented windows. These findings motivated this final exploratory test.

Freeze six more windows at 10% and 90% of the same three recordings, each 154 frames. Exact hashes in final.sha256. Initial image and reference metadata for the parent recordings are known. Check timestamps and image sizes before scoring. Do not select any further windows.

Evaluate the original measurements and a hybrid estimator. The hybrid follows the image tracker, retries failed rigid fits with weights initialized from the median image displacement, then uses the first-return matcher only if tracking fails. Split at any remaining gap and count fallback uses. Retain the same eligibility, metrics and clocks.

For cycle loss C and signed exposure D, test combined loss C + sqrt(I−C) D sqrt(I−C). This preserves the unit bound and isolates the extra signed contribution relative to C. Primary test: hybrid combined versus hybrid cycle-only on the distance metric. Also report combined with shuffled D and all previous controls. Compare to the original equal-weight approach on matching intervals. Require improvement throughout the complete clips and both sites. Fragmented paths cannot establish full-track performance. No tuning after scoring.
