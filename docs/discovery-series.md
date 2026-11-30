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

The season chooser completes the bounded series join. It reads up to 50 regular
seasons and 5,000 episodes, along with watched progress and paused progress. An
episode list or detail view checks the show's season membership and reads the
chosen season's episode metadata, watched progress and pauses. Each Kodi invocation
can repeat account, selected-list and discovery reads. Existing workload limits
can stop the operation sooner. Failed, incomplete or over-limit reads surface as
failures. The feature uses the existing read-only Trakt connection and holds the
series metadata and history for the current invocation.

## Short TV check

After merge and verified publication, update Development Video from the current
checksum-named ZIP in the existing HomeFX File manager source. Fully restart
Kodi and keep the existing login and saved lists. [HomeFX source](https://susanto-dev.github.io/homefx/)

1. On Kodi 21.2 with Arctic: Zephyr - Reloaded 3.0.3, use **Search this title
   (Trakt)** on a saved show. If possible, choose a result outside your selected
   lists. Check that a normal click still opens show metadata.
2. Use **Browse seasons (reads Trakt history)**. Open a regular season, switch
   between all episodes and aired unwatched, and open an episode's details.
   Check the season and episode labels and available watched or progress fields.
3. Check where the remote's Back button returns and where focus lands. Use
   **Open search results** from the context menu to check the page-one fallback.

Record pass, fail or not run and approximate first and repeat load times. The
public checksum-named ZIP filename identifies the build. Keep titles, lists,
history, credentials and raw logs private.
