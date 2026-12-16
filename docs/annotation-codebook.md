# Historical PR annotation

Freeze the sampling frame, seed, class definitions and policy thresholds before reviewing held-out PRs. Keep chronological development and held-out subsets separate. Use a separate database for each study split. Record repository inclusion decisions, revisions, the split dates, hardware, dependency profile and annotation date with the campaign. The benchmark database stores the sampled manifest and reports.

## Independent review

Generate one CSV using `proofgate bench annotation-template --db pilot.sqlite --out blind.csv`. The default selects up to 50 PRs per repository, balancing across available manifest strata. Give each reviewer a separate copy. The sheet contains repository and PR identifiers. Review the historical PR description, diff and available tests before viewing generated verdicts or the other reviewer's sheet.

Enter one primary intent per row. Use BUGFIX for restoring previously intended behavior, FEATURE for adding behavior, REFACTOR for a behavior-preserving restructuring, DEPENDENCY for dependency or build-environment changes, DOCS for documentation-only changes and TEST_ONLY for a change confined to test behavior. Use MIXED when substantial independent intents coexist and UNKNOWN when the available history cannot establish intent.

Enter PLAUSIBLE when the historical evidence directly exercises the claimed change or an appropriate preservation check. Enter INSUFFICIENT when the evidence is available for review and lacks a relevant check. Enter UNCERTAIN when intent, provenance or test meaning cannot be resolved. A merge alone supplies no correctness label. Record rationale, ambiguity and any unavailable material in the review log.

Archive both independent sheets before adjudication. Resolve disagreements with a third review or recorded discussion. Produce a third sheet with the same identifiers and adjudicated values. Run:

```sh
proofgate bench score-annotations --db pilot.sqlite --first reviewer-a.csv --second reviewer-b.csv --adjudicated final.csv --out annotation-scores.json
```

The output gives unweighted Cohen's kappa for each independent label, a confusion matrix using adjudicated intent as rows, per-class F1, macro-F1 over classes appearing in predictions or adjudicated labels, and missing predictions. Undefined statistics are JSON null. Report missing cases and coverage alongside F1. This deliberately class-balanced annotation subset describes classifier behavior on the reviewed subset.

## Policy statistics

The summary JSON includes raw policy counts by repository and inferred class. Acceptance includes VERIFIED and EXEMPT. Weighted estimates use the reciprocal of each PR's manifest inclusion probability. The Wilson interval applies to the unweighted acceptance proxy on terminal reports. The paired exact McNemar comparison includes PRs with determinate outcomes under both policies. Repository bootstrap draws reuse entire repositories across both policies; their percentile interval estimates the weighted acceptance-proxy difference. Two thousand draws use seed 20261215. With few repositories the interval is unstable; inspect the individual repository results. Recorded time is summed over observed runs per PR, and incomplete attempts can contribute partial time. Pending jobs and exclusions are counted separately. No empirical findings are claimed here.
