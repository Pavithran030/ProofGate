A regression test passes on a pull request. Would it have failed yesterday? And if we put the original tests back, would they still pass today?

I built ProofGate to ask both questions. Its Python CLI pins the Git revisions, plans four combinations of source and tests, and records the evidence behind a review decision. A reviewer can see which test changed behavior, whether an original test regressed, or why the comparison was inconclusive.

One design decision mattered more than I expected: a missing worker is itself a result worth recording. A report should tell a maintainer when the experiment never ran.

ProofGate also has a resumable benchmark CLI for comparing strict and class-aware policies on the same historical changes. The local reporting and benchmark flows have been exercised on synthetic repositories. Live VM replay and a historical pilot are still ahead.

When you review a bug fix, which gives you more confidence: seeing the new test fail on the old code, or seeing the old suite pass on the new code?

#SoftwareTesting #DeveloperTools #Python
