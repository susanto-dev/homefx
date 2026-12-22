# Offline catalogue and local search workload

From the repository root, run the benchmark and its tests with Python 3.11 or 3.12.

```sh
python3 tools/benchmark_catalogue.py
python3 tools/run_tests.py --pattern test_catalogue_benchmark.py
```

The benchmark uses Development Video's dispatcher, directory renderer and search
dialogs with simulated Kodi controls, a temporary profile and fabricated GET
responses. Each open uses a fresh session and library against the same saved
choices. Setup and the initial catalogue folder picker are outside the counts.

Two 101-entry lists share 41 titles. Adjacent movies and shows have the same
numeric ID to check that both survive the merge. The local search uses different
capitalization and literal punctuation. Its 81 matches span five dialog pages.

| Sample | Expected rows |
|---|---:|
| All titles, first open and reopen | 161 |
| Shared titles | 41 |
| First and last catalogue pages (1 and 9) | 20 and 1 |
| Local search, first open and reopen | 81 |
| Final list page unavailable, directory and search | 0 each |
| Explicit retry after recovery, directory and search | 161 and 81 |

The JSON contains aggregate counts only. `rows` counts media tiles without
navigation folders, or matching titles across the search dialogs. Each sample
makes seven simulated GET attempts (`gets`). Four are list item reads
(`item_reads`), two per list. The other three fetch account settings and the
personal and liked list indexes. The benchmark checks all request paths and
parameters against those expected reads. A history request, remote search or
extra query parameter fails the check. Both failure samples interrupt the second
page of the second list. The failed attempt counts toward the seven GETs.

Direct catalogue pages still require complete list reads. Moving through the
loaded search dialogs makes no additional requests. These counts apply to the
fabricated inputs. Live service latency, skin navigation and restart behavior
remain [TV checks](testing-on-tv.md).

## Optional timing check on the TV

Use the **HomeFX Development Video** main menu with your existing Trakt connection
and saved lists. **Time one catalogue load (reads Trakt lists)** is a manual
diagnostic. The offline benchmark above needs no account and provides no TV timing.

1. After restarting Kodi, choose the timing action. Confirm only if you want
   HomeFX to fetch your selected lists from Trakt. Declining leaves the profile
   unopened. The action never starts login. You can cancel while loading.
2. Record the first elapsed time and outcome privately. A successful read shows
   the total distinct titles, movie and show counts and skipped unsupported
   entries. A title present in two lists counts once. Empty results have a
   separate message. Stop on failure and keep the fixed message.
3. For an immediate repeat, leave the selection unchanged and choose the action
   again. Each run needs separate confirmation. HomeFX saves no timing results.
4. Check normal browsing separately under **Widget folders → Titles across
   selected lists → All**. Measure time until the row appears in the skin and
   you can move focus. Keep existing widgets and login in place.

The timer starts before account setup for this read and stops once the library
has checked the complete catalogue against the account and selection. One run
can make several requests for settings, list indexes and list contents, including
multiple pages. It may refresh existing credentials. It reads no watch history.
The same [catalogue limits](selected-catalogue.md) apply, up to five lists and
10,000 distinct titles.

The elapsed seconds exclude menu navigation, confirmation, result display,
directory submission and skin drawing. Other widgets can run before the first
sample or compete for network time. A repeat can be faster or slower. Share only
the outcome, first and repeat times, and aggregate counts if comfortable. Keep
titles, list names, credentials, profile paths, screenshots and logs private.
