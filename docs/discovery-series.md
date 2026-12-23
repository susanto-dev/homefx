# Browse a show from Trakt search results

In **HomeFX Development Video**, open a saved list and use **Search this title
(Trakt)** from a show's context menu. On a show in the results, open the context
menu and choose **Browse seasons (reads Trakt history)**. This action is available
from paged and older unpaged results, including when the result show is absent
from your saved lists. A normal click on the result still opens its metadata.
See [title discovery](title-discovery.md).

The season chooser lists regular seasons. Open one to browse episodes with
available watched status and progress. Use **All episodes in this season** or
**Aired unwatched episodes in this season** from a season or episode row's context
menu. Clicking an episode opens metadata only and does not start playback.
The same menus offer **Open search results**,
which takes you to the first page of the original search. Where Kodi's Back
button returns and which item gets focus still need checking on the TV.

## Membership and loading

Each open resolves the current account and checks that the original source show
still belongs to the selected list and that the chosen result still belongs to
the current title search. The links identify the source show and the result
separately using opaque references. Season and episode links stay scoped to the
result and recheck its season and episode membership as applicable. Removing the
source show, deselecting its list or losing the result from the search can make
an old link unavailable.

The chooser reads every regular season to show episode counts, up to 50
seasons and 5,000 episodes. Other request limits can stop it sooner. Opening a
season or an episode checks the season index again and loads episode metadata
only for that season. Each of these views reads watched progress and pauses
again. If you only need the show's metadata, click the search result directly
to avoid reading history.

## Offline request counts

Run `python3 tools/benchmark_discovery_series.py` from the repository root
with the [development dependencies](development.md). The simulated show has
50 seasons of 100 episodes each, with one watched and 99 aired unwatched.
Counts exclude setup and initial search navigation. TV timings remain unverified.

| Action | GETs | Result |
|---|---:|---|
| Open the season chooser | 58 | 50 seasons |
| Open it with a simulated 503 on season 50 | 56 | Failed before history reads, no rows |
| Reopen after recovery | 58 | All 50 seasons restored |
| Open season 50 | 9 | 100 episodes |
| Open episode 100 | 9 | Watched status and details |
| Reopen that episode after the show disappears from search | 5 | Unavailable before season or history reads |

Each open starts with five GETs for the account, two list indexes, the source
list and the search. A successful open adds the season index, one request
per season needed and two history reads. Going from the chooser through a
season to episode details takes 76 GETs in this example. Retrying the chooser
after a failure starts over, even when only the last season failed.

## Short TV check

[Check the installed Development Video build](install.md#check-the-installed-video-build).
Keep the existing login and saved lists. Continue beyond show metadata only
if you want to read Trakt history.

1. On Kodi 21.2 with Arctic: Zephyr - Reloaded 3.0.3, use **Search this title
   (Trakt)** on a saved show. If possible, choose a result outside your selected
   lists. Check that a normal click still opens show metadata.
2. Use **Browse seasons (reads Trakt history)**. Open a regular season, switch
   between all episodes and aired unwatched, and open an episode's details.
   Check the season and episode labels and available watched or progress fields.
3. Check where the remote's Back button returns and where focus lands. Use
   **Open search results** from the context menu to check the page-one fallback.

Record pass, fail or not run. For first and repeat loads, time the chooser
separately from opening a season and its episode details. Keep titles,
lists, history, credentials and raw logs private.
