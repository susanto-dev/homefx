# Browse a show from an episode widget

In **HomeFX Development Video**, episode rows from **Continue watching**, **Next
aired episodes** and **Upcoming episodes (personal calendar)** offer **Browse
seasons (reads Trakt history)** in their context menu. Use the remote's context
button or long-press. An ordinary click still opens episode metadata; it does not
start playback. Continue Watching movies do not offer the season action.

The season chooser opens the episode's show, even when a Continue Watching or
calendar show is absent from your saved lists. Open a regular season, then use
**All episodes in this season** or **Aired unwatched episodes in this season**
from a season or episode context menu. Episode clicks open metadata only. Available
watched status and unfinished progress come from Trakt reads, not from the source
row's presence. If Continue Watching supplies no show title, the new episode
details use **Show title unavailable** rather than treating the episode title as
the show's name.

The 0.17.27 candidate extends season browsing to the four
[episode views across selected lists](selected-series.md). Each view checks its
own current membership before reopening a show. The selected-list Continue
and Upcoming folders use different sources from the account feeds below.

The [show dashboard](show-dashboard.md) also offers season browsing in the
0.17.28 candidate. Here the link belongs to a show in a progress view. If the
show changes views, find it again under **All**. **Open show progress** returns
to the original filtered row while the show still qualifies.

## Three distinct source rows

- [Continue Watching](continue-widget.md) contains eligible unfinished pauses.
- [Next aired](selected-next-widget.md) chooses one eligible aired/unwatched
  episode per show across the selected lists.
- [Upcoming](calendar-widget.md) is the personal calendar's future window. It is
  not a complete schedule for arbitrary selected lists. Its source row keeps
  unknown watched status; only the explicit season action adds history reads.

Dates never prove playable availability. The new action neither changes these
feeds nor marks episodes watched. The context menu offers **Open Continue
watching**, **Open Next aired** or **Open personal calendar** to reopen the correct
current feed. It does not substitute a selected-list link. Back and focus behavior
in the skin still need TV acceptance.

## Membership, loading and privacy

Each season, episode or detail open rechecks the current account and source feed
item before browsing that item's show. Opaque links do not authorize access. If a
pause disappears, the selected-list Next candidate changes, or a calendar item
airs or leaves the current window, an old nested link can become unavailable.
Reopen the current feed to choose an eligible item. Account replacement or local
disconnect also invalidates the old context.

The season chooser uses the existing bounded series join: up to 50 regular
seasons and 5,000 episodes, with watched and paused progress. An episode view
checks current season membership and metadata before its additional history reads.
Resolving the source feed happens first and can already read history or other shows;
Next aired can complete its multi-show join before browsing the chosen show.
Source-feed work retains its existing limits, which can stop an operation earlier. Incomplete,
failed or over-limit reads fail instead of becoming a successful empty result.

Each open can repeat account, source-feed, metadata and history requests. There is
no new provider, profile, persistent cache or background fetch. Loading times are
unmeasured on the TV; no speed improvement is claimed. Public Preview remains
synthetic, and playback, remote writes and scrobbling remain inactive.

## Smallest TV check

After merge and verified publication, update Development Video from the current
checksum-named ZIP at the [existing HomeFX source](https://susanto-dev.github.io/homefx/)
and fully restart Kodi. Retain your current login, saved lists and skin rows.
Completed login/storage tests do not need repeating for this change.

1. In one nonempty episode feed, check that a normal click still opens metadata.
   Use **Browse seasons (reads Trakt history)** and privately verify it is the
   same show. Use the feed folder if the skin does not expose the context menu.
2. Open a regular season, switch between all episodes and aired unwatched, then
   open one episode's details. Check available watched/progress fields. Nothing
   should play or change watched status.
3. Press Back and note return position and focus. Check the context menu's feed
   return action. Record approximate first-open and immediate-reopen times.

Report pass, fail or not run, fixed error categories and approximate timings only.
An empty feed can be marked not run; do not alter viewing history to populate it.
Keep titles, private lists/history, tokens, device codes, profile paths, raw logs
and backups private. Synthetic checks do not establish live or TV acceptance.
