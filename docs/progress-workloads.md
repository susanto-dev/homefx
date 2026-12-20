# Offline progress widget workload

From the repository root, run the workload and its regression checks with Python 3.11 or 3.12.

```sh
python3 tools/benchmark_progress.py
python3 tools/run_tests.py --pattern test_progress_benchmark.py
```

The workload drives HomeFX's Development directory renderer through the shared
Kodi test doubles. It uses a temporary account profile, fabricated GET responses
and a fixed view clock of 14 November 2026 at noon UTC. It opens each source,
saves its folder URL in memory and renders that folder twice. Each render starts
a fresh library and session against the same temporary stores. Setup and source
picker calls are excluded from the counts.

## Reading the JSON

Each sample reports total GET attempts, submitted rows, list item requests,
per-show watched progress requests and personal calendar requests. The last
three counters are subsets of total GETs. Totals also include account and
metadata reads. These are local regression budgets for this fixture only.

| Feed | Fabricated input | Expected rows per open | GET ceiling per open |
|---|---|---:|---:|
| Continue Watching | Five paused episodes in different shows | 5 | 12 |
| Upcoming (`calendar`) | Twelve future episodes in the personal calendar | 12 | 2 |
| Next aired | Two seven-show lists with four shows in common, twelve aired episodes per show | 10 | 36 |

Both opens check the identity of every parent show and require terminal rows.
The overlapping lists should require ten watched progress reads in total per
Next aired open. Continue Watching and Upcoming should request no list items.

## Recovery cases

- **offline / retry** interrupts the tenth show's watched progress request.
  The failed directory must submit zero rows. Reopening the same link with
  the failure removed restores all ten shows.
- **stale / reselected** changes the selection to the first list during item
  construction. The old directory must submit zero rows. The next open of
  that link must show only the seven remaining shows. The stale sample
  includes the selection change's own list enumeration requests.

Every sample checks directory completion and rejects modal UI. The workload
uses no live account or service. Request counts cannot establish provider
latency, Kodi startup, skin responsiveness or device acceptance. Keep the
[TV checks](testing-on-tv.md) separate.
