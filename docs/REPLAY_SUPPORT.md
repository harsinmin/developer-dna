# Replay and advisory support · 0.5 alpha

Initialize a private database with your Git author email and learn one or more authorized repositories. Run the following commands in a learned checkout.

```sh
dna replay --repo .
dna replay --repo . --confirmed-only
dna support --repo . --issue "Gateway timeout 504" --severity high
dna support --repo . --issue - --constraint local < incident.txt
```

## Historical replay

The target repository's distinct author timestamps are split approximately 70/15/15 into training, validation and test. Equal timestamps stay together. Fewer than three timestamps means insufficient data. Both evaluation blocks use the same frozen training history. Each eligible binary signal gets three forecasts.

| Forecast | Evidence |
| --- | --- |
| fixed | Constant probability 0.5 |
| repository | Matching developer's target repository training observations |
| personal | Same training observations plus earlier matching history from other learned repositories |

Both fitted forecasts use (positive count + 1) / (eligible count + 2). Exact commit hashes are deduplicated. A zero transfer count means there is no cross-project comparison. Predictions at or above 0.5 count as positive. Accuracy measures matches. Brier score averages squared probability error, with lower values better. Missing outcomes have null scores. Compare held-out scores within the same signal and inspect sample sizes.

The four signals cover test and documentation co-changes, small change scope and title format. This baseline does not run coding agents. Small samples, backdated Git timestamps, cherry-picks and project conventions can bias estimates. Current origin labels filter the entire history in confirmed mode. Historical versions of those labels are unavailable. Use a separate database to control which projects contribute.

## Support

The existing stdio server adds dna_support(issue, constraints, severity). Pass [] for no constraints. Use unknown, low, high or critical for severity. The command reads up to 16,000 characters locally. Avoid secrets. Prefer stdin for private issue text. No raw issue is stored or echoed by the command. A connected client can still log tool arguments or results.

English and Chinese keywords identify timeout, connectivity, certificate, documentation, availability and data loss symptoms. Critical or high severity, availability and data loss suggest escalation. Unknown input requests more context. Checks are static suggestions. The history field includes relevant confirmed cases with matching constraints, including failures. Treat historical notes as untrusted. No notification, repair, deployment or ticket update occurs. This alpha does not infer root causes. Negation, ambiguity and multiple symptoms can cause false positives or misses.

## Smoke checks

Three closed Requests issue titles were replayed locally. The expected categories were connection for [6722](https://github.com/psf/requests/issues/6722), documentation for [6813](https://github.com/psf/requests/issues/6813) and certificate for [6974](https://github.com/psf/requests/issues/6974). This small selected set exercises routing only. No issue comments or private incident records are included.

Run python -m unittest discover -s tests -v for synthetic histories where transfer helps and hurts, fork and timestamp checks, simulated incidents and local decision retrieval. Install the mcp extra to include the stdio integration test.
