# Local decision memory

Use a trusted, already learned repository. Each non-merge commit has one local decision timeline per repository. A draft shows the commit's rule-based hypotheses and current revision. Unknown motives, outcomes and alternatives stay unset. Inspect the commit yourself before saving.

The following example assumes you actually chose caching in response to repeated reads and verified the result. Replace the values with your evidence. Omit the outcome if the result is unknown.

```bash
dna decision draft --repo .
dna decision save --repo . --revision 0 --context repeated-reads --constraint local --choice cache --alternative batch --reason "Same keys repeat" --outcome success --lesson "Check invalidation"
dna decision history --repo .
dna decision recall --repo . --context repeated-reads --constraint local
dna decision evaluate --repo .
```

Use --ref SHA on draft, save, history and retire to target an older commit. Provide the current revision on save or retire. Each save is a full replacement. Omitted details reset to unknown in the new revision. Retire with `dna decision retire --repo . --revision 1` to remove the example from future recall. A fresh save at the latest revision reactivates it. Earlier versions remain in local SQLite, including retired notes. Keep secrets out of notes and command history. No automatic export or execution occurs.

## Recall and evaluation

Use consistent short labels. Context and the unordered set of constraints must match exactly after trimming and case folding. Choice matching is case sensitive. Recall returns active examples including failures. The most frequent successful choice wins unless tied or contradicted by a failure or mixed result for that choice. Even one example can yield a prediction. Check the evidence before applying it.

By default these commands include all local notes, even those about AI work. Add --confirmed-only to recall or evaluate for human-authored or human-corrected origin snapshots recorded at save time. Later attribution edits require a new save to change the snapshot. Historical evaluation retains the original snapshots.

Replay predicts the first recorded choice per commit using only previously saved active examples with strictly earlier Git author timestamps. Later revisions change future evidence only. Retirement never erases prior evaluation targets. Accuracy covers predictions only. Coverage divides predictions by targets. Undefined ratios are null. Backfilled notes can contain hindsight and author timestamps are unverified. This measures consistency of manually supplied labels. It cannot establish task quality, causal reasoning or production readiness.
