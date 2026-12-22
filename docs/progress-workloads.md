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

The [multi-widget workload](widget-load.md) compares three sequential and
overlapping refreshes using the same Development Video profile. It also checks
how rows recover from a shared Trakt cooldown.

## Reading the JSON

Each sample reports total GET attempts, submitted media rows, list item requests,
per-show watched progress requests, personal calendar requests and pause
snapshot requests (`pause_reads`). The last four counters are subsets of total GETs. Totals also include account and
metadata reads. These are local regression budgets for this fixture only.

| Feed | Fabricated input | Expected rows per open | GET ceiling per open |
|---|---|---:|---:|
| Continue Watching | Five paused episodes in different shows | 5 | 12 |
| Upcoming (`calendar`) | Twelve future episodes in the personal calendar | 12 | 2 |
| Next aired | Two seven-show lists with four shows in common, twelve aired episodes per show | 10 | 36 |
| Selected Continue watching | Five paused episodes across ten shows | 5 | 36 |
| Selected Next aired | Same shows as the existing Next aired widget | 10 | 36 |
| Selected Upcoming | One future episode per selected show | 10 | 36 |
| Selected Aired unwatched | Eleven aired episodes per show after excluding the watched premiere | 110 | 36 |
| Aired unwatched, first page | Direct open of page 1 | 20 | 36 |
| Aired unwatched, last page | Direct open of page 6 | 10 | 36 |
| Dashboard, all shows | Seven started, two caught up and one untouched | 10 | 36 |
| Dashboard, started shows | Same ten shows filtered by progress | 7 | 36 |

The two seven-show lists overlap on four shows. Each selected feed reads both
lists and requests watched progress once per distinct show. Episode widgets check
parent identities and terminal media rows on both opens. Only the personal calendar reads
the calendar endpoint. Account-wide Continue Watching and the personal calendar
request no list items.

The dashboard fixture gives seven shows a watched premiere, marks all aired
episodes watched for two more and leaves one untouched. Five of the started
shows also have paused episodes. Each open checks all ten shows individually
and shares one pause snapshot across them. The started filter changes which
shows appear while keeping the full history read budget.

The workload also opens two pages directly, once each. It checks the episode
order against the corresponding slice of the full widget and excludes the
navigation folder from the row count. Both pages still read the full selection.
The JSON contains only aggregate counts.

## Recovery cases

- **offline / retry** interrupts the tenth show's watched progress request.
  The failed directory must submit zero rows. Reopening the same link with
  the failure removed restores all ten shows.
- **stale / reselected** changes the selection to the first list during item
  construction. The old directory must submit zero rows. The next open of
  that link must show only the seven remaining shows. The stale sample
  includes the selection change's own list enumeration requests.

Every sample checks directory completion. Widgets stay silent and direct pages
show only the loading indicator. The workload
uses no live account or service. Request counts cannot establish provider
latency, Kodi startup, skin responsiveness or device acceptance. Keep the
[TV checks](testing-on-tv.md) separate.

For mixed movie and show lists without history reads, see the
[offline catalogue and local search workload](catalogue-workloads.md).
