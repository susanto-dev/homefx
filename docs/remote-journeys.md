# Remote navigation and playback checks

These [roadmap](progress.md#sprint-evidence) measurements use fabricated
catalogues, local profile probes and a recording player. Count dialog
replies separately from individual remote presses. No measurement here
includes keyboard entry, Kodi rendering or device storage latency.

## Choose an episode on page 500

For [show 10,000](../tests/test_skin_episode_local_projection.py), choose
S2E3, redraw its details, explicitly select a local file, resume at 40
minutes and verify the landing. Stop returns to slot 20. From episode
choice through return the standalone Search path needed four catalogue
scans versus 25 on `3021b43`. Both used 210 profile checks, 11 series
reads, one local file request and three progress reads. With those counters
in place the median CPU time over five runs after one warmup was 16.25 ms
versus 74.35 ms. This measures local test work only. Removing a list during
episode choice blocks the next series read.

## Choose a local file and subtitles

On [standalone Search](../tests/test_skin_source_local_projection.py),
select film 10,000 on page 500 and request local sources. Choose one file,
signal AV start on the recorder and select the second embedded subtitle.
Against `2b235cf`, catalogue scans fell from 45 to one across this sequence
while both paths made 158 profile checks and one local request. Median
process CPU time fell from 139.58 to 6.27 ms over five runs after one warmup
with a mock profile and scan counter. This excludes the initial Search,
details selection and Stop. Stop rereads the results to restore slot 20.
Withdrawing an earlier list in the picker blocks the recording or track
change. TV timing and the cost of profile checks remain open.

For [tagged Video Next](../tests/test_widget_tagged_next_compact.py),
the optional compact menu reaches the last of 20 local files in ten Down
and two Select presses versus 19 Down and one Select starting from the
first row without wrapping. Both read local files once. Checking the series
before the second menu adds a fourth series read. Back cancels even a
one-file group. A changed series or withdrawn file stops the handoff.

## Keep Find across the filter bar

From the second match on page two, press Up, then Down without changing
the filter. [Find Next](../tests/test_skin_find_filter_return.py) reaches
the third match on page 100 without retyping. The 2,000-film check used
eight profile checks instead of 16 against `6a5ebe7`. Local Search made
no lookup. The explicit Trakt route used one lookup for the entire visit.
A miss still blocks Select on return. Changing filters drops the cursor.

In [saved Video and native controls](../tests/test_widget_episode_replay.py),
a corrected episode ID cannot inherit a 65-minute local stop or issue
a seek just because the number and file match. Independent progress at
40 minutes remains eligible. Reopening the original episode with its
unchanged ID preserves its own stop.

In the [subtitle rehearsal](../tests/test_skin_track_replacement.py),
both the first-file fixture and the track catalogue keep the episode ID
from the first accepted dispatch for a configured file and title pair.
A replacement no longer sees the old label or triggers the setter.
Returning to the original ID still permits selection.

## Return from Home filters

On a distant Home row, press Up to its filter and Down to
[restore the same card](../tests/test_skin_home_filter_return.py).
A cancelled Jump keeps the position. Changing filters or leaving the
tab starts fresh. A miss stays unselected. The remote keeps coordinates,
discards the Find query and verifies the pin and title again.

For film 1,999 on page 100 of pin 100, Down took one preview and six
profile checks. Repeating Jump and Find took two menu replies, another
text submission, two previews and 22 checks against `419d0cc`.

In [Search replay](../tests/test_skin_source_episode_replay.py),
a different episode ID using the old file and S2E3 cannot inherit
the 65-minute local stop. The stale offer now ends after one progress
read instead of three and never prompts. The new episode can still use
its independent 40-minute position and record a new stop at 41:40.

Before [Next reads local files](../tests/test_widget_next_progress.py),
the optional progress callback can cancel either saved Video route.
Back spends the approval without a file read or a second dispatch.
Continuing still requires an explicit file choice.

## Retry from a distant Search result

In a [10,000-film catalogue](../tests/test_skin_search_retry_page.py),
choose Search Trakt on page 500. A duplicate response leaves the action
focused and reports unavailability. A new local selection token reuses
the verified page. This took zero catalogue scans instead of two,
11 profile checks instead of 13 and one explicit lookup. A withdrawal
during validation discards the selection. The next lookup requires
another request from the viewer.

In [saved Video](../tests/test_widget_page_finish.py), enable
`finish_on_page=True` with compact early source choices. Finish checking
can then continue from a numbered page, even after correcting the range.
Reaching the last of 40 sources took three group reads instead of four.
Back and re-entry repeated the local read. Losing authorization at Finish
prevented the remaining reads. A source still needs explicit selection.

[Independent Resume](../tests/test_skin_resume_episode_identity.py)
checks the selected episode after source choice. Replacing the episode
at S2E3 used to offer and accept a 40-minute position from the old one.
The replacement now stops before any of the three private reads or the
prompt. Stop returns to the same Search card without another lookup.

## Follow adjacent Find results

With a stable synthetic palette and `reuse_adjacent=True`, [Find Next
and Previous](../tests/test_skin_find_artwork.py) can keep the five
visible colours while focus moves between neighbours on one page.
Moving four places forward and back took five reads instead of 45 on
Home, My List, local Search and an explicit Trakt response. Each run
kept all 54 cancellation checks. Skipping 40 reader calls also avoided
80 profile probes around those calls. Changing pages starts fresh.
Cancellation discards reuse. These numbers exclude image decoding.

## Correct the season before choosing an episode

In the [compact picker](../tests/test_skin_episode_season_change.py),
return to a different season from the last displayed season menu once.
Confirm the new episode separately. On a 999-season fixture, correcting
season 999 to 998 and choosing episode five took five replies and six
series reads instead of eight replies and nine reads. A separate source
request used that episode. Stop returned to the same Search result
after one lookup.

If a [saved folder](../tests/test_widget_folder_recovery.py) loses
access after Stop and a successful return, the next redraw can explain
the loss once. Disconnect requires authorization. A refresh in progress
requires waiting. Repeated redraws made no additional fixture requests
and the notice needed only one local status check.

## Resume Find after Search Trakt

From the second local match, press Down, explicitly choose Search Trakt,
then Back and Up. [Find Next](../tests/test_skin_search_find_return.py)
continues from the second match even if you used another Find in the
response. A cancelled lookup also keeps the local match. A local miss
still blocks Select. Editing the query or losing a list clears the
remembered offsets.

In 1,999 movies, the next match was on page 100. Compared with
`9a3ae24`, reaching it after Down took 18 profile checks instead of
26, one explicit lookup and one local ordering pass in both cases.
The viewer skipped retyping the term and stepping past the first match.

In [My List](../tests/test_skin_list_preview_return.py), press Back from
a preview and reopen the same header. The Movies fixture had 1,983 films
and one series. Returning to the third film on page 100 took one fresh
preview read and four profile checks. Repeating Find took two reads and
ten checks. Jump and title selection took two reads, 18 checks and three
dialog replies. Moving to another header discards the remembered position.

The [saved season picker](../tests/test_widget_episode_slots.py) sorts
row positions, leaving the original progress order intact. Across 5,000
shuffled episodes, peak traced memory fell from 579,239 to 271,493 bytes.
Both runs used four replies and no fixture requests. A reorder during
selection cancels the choice. Device memory and latency remain unmeasured.

## Remove a page of pins

In Settings → Display, [check or clear a page](../tests/test_skin_unpin_page.py)
of up to ten Home pins. Only the displayed rows change. Keep individual
pins during review, Apply on the last page and Save separately. Back
cancels the selection. The lists themselves stay in My List.

With 100 pins, check pin 1 and the last ten matches for Mira.
Reaching the same two review pages and cancelling took 7 replies
instead of 16, with nine fewer profile checks and no title previews.
Repeating with Apply and Save left 89 pins and all 100 lists after restart.

## Confirm Next on Home

[Home Next](../tests/test_skin_home_next_projection.py) formats the
description once for confirmation instead of seven times through source
choice. The same seven progress reads and 306 profile checks still run.
Withdrawing a hidden pin stops the handoff. Stop returns to the same card.

With a 3,840-character multiline overview, median host CPU for confirmation
and source request fell from 11.28 ms to 3.95 ms against `c8384c0` over
101 alternating pairs after two warmup pairs. Setup and Stop were excluded.

After AV starts, an [explicit subtitle action](../tests/test_native_tagged_startup.py)
on a tagged recorder without the requested control now closes startup.
The 75-second local stop survives. A revised 40-second position no longer
prompts after the action. Each history reader went from four reads to zero.
Ignored and busy requests still permit Resume.

## Recover an episode choice

If a [Search episode](../tests/test_skin_search_source_recovery.py)
changes while choosing a source, discard its name and Resume text.
When the series still belongs to the active result, choose another
episode there. In the synthetic Trakt trial the viewer selected S2E2
after a correction to S2E1. Stop restored the same Find result and
Find Next wrapped without a second search. Ordinary Back from a source
picker kept the saved 2:07 Resume choice. Back rechecks the episode
so a simultaneous rename clears the old name and position. This local
series check needs no extra saved list or checkpoint read. Withdrawing
the list clears private text before the next key.

In [saved Video](../tests/test_widget_returned_airing.py), the All
season still shows upcoming episodes and those with unknown dates after
Stop. Neither can open a source by direct selection or episode number.
The seven-row trial retained focus on an aired rewatch and allowed a
different aired episode to record a 143-second stop. The original
return took seven fixture reads. Further selections needed none.

## Review 100 pins

In [Display](../tests/test_skin_display_review_work.py), review the 99
checked pins, move to the end and back, filter all 100 by name, move
to the last page and try text only. Back discards the edits. Those
31 screens used one Home summary calculation instead of 31. Both runs
made 35 profile checks and opened no previews. The summary changes when
the checked set changes, including Undo. A withdrawn hidden pin ends
the review before the next page.

Across 101 alternating pairs after two warmup pairs, median process
CPU fell from 0.81 to 0.43 ms against `f0c4839`. All displayed fields
matched on 11,500 screens across 500 seeded editing sequences. These
synthetic timings exclude setup, rendering and user input.

## Revisit a matching list

On a local title, open matching lists and jump to list 100. Back from
its preview returns to that header. Back again returns to the title.
Immediately [reopening the lists](../tests/test_skin_list_reentry.py)
focuses the same ID after a fresh header read. An earlier removal can
move its position. Losing that ID clears the selection. Moving to another
title or retyping starts fresh. An unsuccessful title Find still blocks
Select after visiting a preview.

Six visits to the last header on `e6663c4` needed 12 Jump replies and
60 profile checks. With focus restored they needed no replies and 24
checks. Both trials read headers six times and opened zero previews
after the initial visit.

## Correct an episode page

In the [compact Home and Search chooser](../tests/test_skin_episode_range_change.py),
change to another range from the last menu once, then confirm an episode.
With 5,000 episodes the viewer switched from the last ten to the preceding
ten and chose S2E4990. Correcting in place took five replies and six
series reads. Cancelling and reopening took eight and nine. The synthetic
Search trial used one explicit lookup. The personal reader waited for
a separate source request and Stop returned to the same result.

## Disconnect during Continue

A [Continue feed](../tests/test_native_continue_recovery.py) can disconnect
while the recorder checks the playing file. The adapter now checks the
original feed again locally. Five independent interruptions blocked
the activity read, the prompt, a 25-second Resume decision, confirmation
of the new position or a subtitle visibility change. No extra file
probes or fixture requests were needed.

## Cancel before sharing a movie title

From Home or Search, press Back during the final profile check before
a [personal movie lookup](../tests/test_skin_source_reader_cancel.py).
With one chosen local, supplied or Cloud reader, the simulated wait fell
from 90 ms to zero. The reader received no title, no picker opened and
nothing was recorded. The details panel stayed available for an explicit
new choice. Hiding a pin at the final cancellation check also prevented
disclosure. These figures measure simulated reader time only.

## Type between screen updates

Enter “Northern Glass” two letters at a time across 100 lists containing
10,000 titles. Flush once per pair. Against `dccccca`, the seven turns
needed two catalogue scans instead of seven. Both paths made 14 profile
probes. Median host CPU fell from 6.88 to 2.24 ms across 30 runs after
two warmups. These timings exclude keyboard entry and rendering.

A pending edit can reuse the first page only while every intervening
edit preserves its filter, verified text and matching cards. A withdrawn
list requires fresh results. Blank input clears the queue. A separate
comparison of 5,000 synthetic bursts with fresh searches matched across
aliases, Unicode, filter changes and four withdrawals. Verify actual
remote input latency separately on Kodi.

On Home, replace the selected episode ID during local source choice.
The old S1E2 Resume label must disappear and the show must remain
available for a fresh episode choice. A corrected Next must lose its
name, too. Hiding the pin clears the panel. Back with no correction
keeps the choice ready to retry without rereading the saved list.

With the recording adapter, pause at 10 seconds for subtitle search.
Repeat a delivered resume callback with the same dispatch and timestamp.
The duplicate is invalid and cannot supply elapsed viewing time.
A fresh independent measurement can still record a stop at 95 seconds.
A pending callback or a different timestamp must not unlock a timer.
Do not infer completion or Next from a gap in verified coverage.

## Retain a saved choice

On My List, open Movies and find the last of 2,000 titles. Press Right
ten times on page 100. Compared with `208d91c`, the same card and Find
state now need zero preview reads instead of ten. The row header still
gets two profile probes per press. Median host CPU for 100 repeated
presses fell from 6.44 to 2.02 ms over 21 runs after two warmups.
Only the current preview can stage a pin. The title picker uses verified
captions even if the displayed copy changes. Repeat with a public reference
and withdraw a list during the last profile probe in local Search.

Choose a saved pin for S1E2, then use the direction keys and Select
on the same details. The plain redraw clears private progress text.
Cancel a source choice, explicitly choose again and check that the
recording still offers Resume at 127 seconds. Stop and return to the
same result. For a movie shared by 100 pins, refresh saved details after
moving Right. The initial two picker replies and one membership scan
suffice for both views. A new layout invalidates the old choice.

In saved Video, withdraw the list on the last activity comparison before
the prompt, after consent or while verifying the landing. The first case
must suppress the prompt, the second must withhold the 40-second offset
and the third must reject the matching landing. The previous checkpoint
must survive all three. Repeat on Kodi when authorized.

## Stop at the last Home card

Pin 100 synthetic rows of 20 mixed titles. Move to the last card of the
first row and press Right ten times. Compared with `4c216a6`, checking
the live row size avoids 30 preview reads, including the second visible
row. The remaining 20 profile probes still detect a withdrawn sibling.
Focus stays put. Repeat with Movies and Series and with a full second
page. For 100 repeated presses the median host CPU fell from 12.00 to
0.99 ms across 21 runs after two warmups.

In Search, confirm Next on page 100 of 2,000 shows with a 3,600-character
overview and choose a local source. Rechecking the choice without
redrawing hidden panels cut panel builds from seven to one and title
formatting calls from 180 to 66. All seven progress reads and 118 profile
probes remained. Median CPU fell from 5.427 to 3.035 ms across 40
alternating pairs after two warmups. Verify actual input delay on Kodi.

In saved Video, cancel during the last library check before a progress
or early choice dialog. Neither prompt should open after cancellation.
Check that no later group starts and earlier completed reads keep their
own wait measurements. The interrupted fixture now stops after one local
read at 3 simulated ns instead of three reads at 100 ns. Library and
profile checks remain separate. A concurrent account change may only
become visible at the next ownership check.

## Leave Search with Up

In the four-tab model, Up from input or any Search filter returns to
tab 103 in one press. No additional profile or fixture reads are needed.
Queued text and any explicit response are discarded. Previously Up stayed
on the filter. Back from an explicit response still restores the local
action. Up inside matching lists returns to titles first.

Choose movie 1,999 on page 100 of 2,000 fabricated Trakt results. Request
a personal local source, stop the recorder and verify the same card.
Against `fd5b4bf`, formatting only the chosen title during source checks
reduced title formatting calls from 627 to 87. Median process CPU fell
from 2.373 to 1.594 ms across 40 alternating pairs after two warmups.
Both paths made 78 profile probes, one response read and one local read.

In saved Video, scrub during a Resume or subtitle dialog without a
separate seek callback. The busy poll must leave the timer alone while
invalidating the old position. Verify on Kodi that the old Resume target
cannot be confirmed and a new measured stop can still be saved.

## Correct a Search with many pins

Using 100 pins, open each Settings dialog and press Back. Each now
formats ten labels instead of 100. Next and Previous together bring that
to 20. A name filter still checks the entire scope. No preview reads
are needed. Closing the dialog discards the labels. Confirm on Kodi
that a saved change survives restart and a withdrawn pin disappears.

Median host CPU in microseconds per opening compared with `ab517ec`,
using 21 alternating pairs of 50 visits after two warmup pairs.

| Dialog | Back before | Back now | Next, Previous, Back before | Now |
|---|---:|---:|---:|---:|
| Order | 243.5 | 75.1 | 301.0 | 119.2 |
| Visibility | 303.9 | 94.2 | 370.3 | 201.5 |
| Remove pins | 275.5 | 87.8 | 301.7 | 120.2 |

Type “Northern Glass”, erase “Glass” and enter “Light” across 10,000
local titles. All 24 result pages matched, with 48 profile probes and
five scans instead of nine. Median CPU fell from 7.545 to 4.030 ms
over 40 alternating pairs after two warmups. Straight typing still took
three scans. No previous text is stored and no Trakt request is made.

In Video, choose episode 5,000 from a fabricated season using four
menus. Retaining one canonical ID reference per row cost about 40 KB
and reduced median CPU from 253 to 220 ms over 11 alternating pairs
after two warmups. Every guard still checks the full order and current
eligibility. Compare memory and actual input latency separately on Kodi.

## Keep the selected title

Compare with the earlier implementation at `7fcbcc8`. These are local
process CPU medians in milliseconds. They exclude network and rendering.

| Action | Before | After | Checks |
|---|---:|---:|---|
| Home, 50 pairs of Movies and All | 24.84 | 4.26 | 100 profile checks per ten switches |
| Jump, Back at first prompt | 2.531 | 1.566 | 8 profile checks |
| Jump, confirm | 3.283 | 1.903 | 12 profile checks |
| Jump, picker then Find and both filters | 5.841 | 4.453 | 18 profile checks |
| Continue, return to a reordered folder | 2.634 | 2.474 | 1 refresh and 5 guard calls |

- Find movie 999 among 2,000 alternating shows and movies. Over 21 visits
  after two warmups, the same focused title needs one position scan per
  visit. Ten switches still read ten previews. Moving focus drops the hint.
- Match all 10,000 distinct titles in Search. Across 40 alternating pairs
  after two warmups, each path scans once. Peak traced picker memory fell
  from 461,766 to 370,262 bytes. Partial matches and aliases still need
  ordered projection. Verify Back and focus in both cases.
- Return to 50 pauses already prepared in a new order. Across 21 runs
  after three warmups, validating the same snapshot through folder creation
  cut identity builds from 100 to 50. A further reorder, guard replacement
  or cleared view must withdraw the folder without another refresh.

## Switch filters on large results

Run `python3 -m tools.benchmark_unified_search` and inspect `filter_cycle`.
The local Search fixture has 100 lists and 10,000 titles. Submit “Title”,
find movie 9998, then switch from All to Movies and back three times.
Each switch keeps that exact movie on page 250 or 500. The complete mixed
order is reused only within the current query. A partial result cannot
stand in for the full catalogue. No list memberships are saved.

Across 31 timed runs and three separate allocation runs per version,
median CPU fell from 22.99 to 8.87 ms for the entire sequence. Median
peak traced allocation fell from 521,988 to 467,564 bytes. Title order
reads fell from seven to one with the same 18 profile probes, one initial
title read and no Trakt requests. These are local Python measurements.
They exclude keyboard time, drawing and catalogue setup.

## Advance without retyping

Choose Find Next after a successful title Find. It moves focus within the
current section and wraps at the last match. A miss or a newly opened
section needs a fresh Find. Select remains separate.

In the [three-section check](../tests/test_skin_tab_find.py), entering
“Night 198” once per section reached movie 198. Find Next reached movie
1980 on page 99 in Home, My List and local Search. That took three text
submissions instead of six. Home read one destination preview for the
jump. These counts exclude keyboard interaction time.

Following [five hits and wrapping](../tests/test_skin_row_find_next.py)
on the same 1,983-title row took one submission instead of six. Both
Home and My List read four previews each, unchanged. In a separate
[Search fixture](../tests/test_skin_search_find_next.py), cycling across
pages 1, 2, 100 and back to 1 took one submission instead of four.
Local Search built the title order once and checked the profile 14 times.
The explicit Trakt fixture needed one response read and one scan across
details and a recording-player stop.

## Limit Home and correct a source range

In Settings → Display, filter pins and keep the first N checked matches
in Home order. This replaces the staged selection, including checks outside
the filter. Hidden matches stay hidden. Empty checked lists count toward N.
Apply and Save separately. Future additions have no permanent limit.

The [100-pin check](../tests/test_skin_display_first.py) kept 12 of 25
mixed lists with five previously hidden. Selection took three replies
instead of six, seven profile checks instead of ten, two header reads
and zero title previews either way. Saving preserved all 100 pins in order.

In the [40-source check](../tests/test_skin_source_range_change.py),
switching from the first local range to the supplied range and choosing
link 20 took three replies and three reads (100 simulated ms). Back and
reopening took four replies and six reads (200 simulated ms). Only one
switch is available per pass. Grants are checked again before showing
the replacement page. Even a single remaining choice needs confirmation.

## Find a visible Home row

From Home, choose Jump and filter by a list name or creator when the
first menu offers groups of rows. Even one match requires confirmation.
Back from details restores the selected card. A miss, cancellation or
withdrawal opens no preview. Hidden rows stay out of the results.

The [100-pin fixture](../tests/test_skin_home_pin_filter.py) puts the
named row last. The sequential case opens each group in turn and backs
out of the first nine. The known-position case chooses group ten and
row ten. All three routes open just one preview.

| Method | Replies | Profile checks | Median CPU |
|---|---:|---:|---:|
| Check groups in order | 20 | 66 | 1.44 ms |
| Filter by name and confirm | 2 | 12 | 0.53 ms |
| Go to a known position | 2 | 12 | 0.34 ms |

Each method used 21 timed Python trials after two warmups. The known
position is still useful when entering text is awkward. Filtering
matches the displayed spelling and keeps at most ten choices per menu.

## Exchange two named rows

In Settings, choose Display and Reorder. Keep the first pin selected
while filtering for the second by name or creator. Review the exchange
in the full order before applying. Save remains a separate action.

The [swap fixture](../tests/test_skin_order_target.py) hides pin two
and exchanges the first and last of 99 visible rows. Advancing nine
pages took 13 replies and 17 profile checks. Filtering for the target
took five replies and nine checks, the same as a known page jump.
Each route read two header sets and zero previews. Reopening before
Save kept the original order. Reopening after Save kept the hidden
slot intact. Counts exclude moving within dialogs and saving.

## Confirm Next from the open list

After choosing an episode from a [Search list preview](../tests/test_skin_preview_next.py),
ask for Next using that list. One saved Video list read and one
checkpoint read establish the offer. No other list needs a membership
scan. Confirming S2E1 updates the episode panel. Choosing a source
requires another explicit action. Declining leaves the checkpoint
unchanged and reads no source. Saving a stop for the successor takes
a second list read. Return restores the preview, header and Search card.

## Pause before the first timer sample

A [recording player](../tests/test_native_adapter_synchronous.py) can
announce AV start before its play call returns. Acknowledging the
original timed start keeps a subsequent pause in order. Opening a
subtitle dialog at second one and resuming at second 40 blocked three
polls without reading a position. Two samples at seconds 40 and 135
showed movement from zero to 95 seconds. Ending offered Next once.
Reaching the same position at second 100 gave no such credit. Neither
the dialog time nor an untimed pause proves continuous viewing.

## Preview a title on My List

The [static four-tab prototype](../skin/1080i/Home.xml) features the
first visible title above the My List filters. All and Movies show
Paper Aurora without inventing a stop time. Series shows the same
episode, remaining time and story as Search. Public and Private replace
that information with the selected playlist and its creator.

[Walking the layout](../tests/test_skin_home.py) still finds 17 focus
stops and no lookup or playback action. The extra four labels bring the
XML from 32,624 to 34,115 bytes. Parsing the complete file with Python
ElementTree took 0.740 ms median process CPU versus 0.684 ms before,
over 101 alternating trials after two warmups. This measures parsing
only. Confirm font fit, focus transitions and frame time on a device.

## Return from a named episode

With `show_titles=True`, refresh the current Home or Search details
after choosing an episode. A verified name appears alongside the number.
Only the identity goes to the source reader. Keep the returned panel for
the next action. Once a pin is bound, use saved details to refresh it.
A plain redraw cannot replace that pin. Back clears the choice.

The [recording journey](../tests/test_skin_episode_track_return.py) uses
one explicit Trakt fixture request and one local source read. Confirm
S2E3, check “Orbit” in details, choose the local file and confirm Resume.
After landing at 2,400 seconds, pause and narrow the embedded tracks to
`id`. One menu offers tracks 63 and 64 from 64 streams. Choosing the
second records index 63 and leaves the recorder paused. Stop restores
the selected Trakt card. Back and Up restore the local card.

The optional language filter is for a single compact menu. It matches
two or three ASCII letters without regard to case. A preferred language
only sets focus. A filter miss selects nothing and starts no external
search. Changing tracks on a TV still requires device verification.

## Move focus across posters

The [adjacent movement rehearsal](../tests/test_skin_adjacent_artwork.py)
opts into `SkinTabs(editor, reuse_adjacent=True)` with a stable synthetic
palette. Move Right five times, letting each five-poster strip settle.
Home, local Search and explicit Trakt results each used 10 swatch reads
instead of 30, with all 36 cancellation checks intact. Each step kept the
same titles, colours and featured selection as a fresh read. My List
changes pages on Left and Right so its colours cannot carry over.

[Holding a direction at the edge](../tests/test_skin_edge_artwork.py)
keeps the same focused card. With that option enabled, ten extra Left
presses at the first card took five swatch reads in total instead of 55.
Ten extra Right presses at the end of a short final page took three
instead of 33. This held on Home, local Search and the explicit Trakt
fixture. Each trial included the initial display. All 66 and 44
cancellation checks respectively remained. Profile probes fell from
284 to 184 and 196 to 136 because skipped reads no longer needed
their own checks. A failed slot retries, a new palette starts fresh
and a withdrawal during the final check clears the strip.

Run `python3 -m tools.benchmark_skin_journey` to compare the Search
phases `fresh_posters` and `adjacent_posters`. Across 101 alternating
trials per mode, median host time for six strips including five moves
fell from 521 to 413 microseconds. This uses a loaded 100-list fixture
and palette numbers. It does not measure image decoding or TV rendering.

## Slide a strip of posters

On Home, My List and local Search, [slide five visible slots](../tests/test_skin_artwork_overlap.py)
one position at a time with card five focused. With all five strips
settled separately, each tab used 25 swatch reads for an ordinary
reader. A stable synthetic palette used nine, five initially and one
new slot per move. Profile checks fell from 120 to 88. Both modes made
30 cancellation checks and showed identical captions and colours.

Use `SwatchSnapshot(reader)` only while successful colours are fixed.
Replace the wrapper when they change. By default only the preceding strip
on the same view can supply matching slots. Each still counts toward the
Display limit. Misses retry on the next pass. Cancellation clears reuse.
The cache holds palette numbers and weak references to the reader
wrapper and view. It does not keep either alive after navigation.

Across 201 alternating trials, median local time to queue and flush
the five strips fell from 195.5 to 156.5 microseconds on Home, 223.3
to 174.4 on My List and 198.9 to 150.8 on Search. These synthetic
timings exclude setup, navigation, image decoding and rendering.

## Find a title inside an explicit Trakt result

After explicitly requesting the [synthetic Trakt response](../tests/test_skin_trakt_find.py),
Find searches the active filter locally. In a 2,000-entry response it
found movie 1,999 on page 100 with one page jump and four profile checks.
Stepping right to the same title took 1,998 presses, 99 page jumps
and 3,996 profile checks. Find counts as one action excluding text entry.
The whole journey used one original query. Repeating the text cycles
through matches. A miss keeps the position but prevents accidentally
opening the old card. Cancelling a source leaves the player untouched.
After an explicit recording and stop, Back leads from the same hit to
the Trakt action and then the original local title.

## Cancel before the next source group

The [saved Video rehearsal](../tests/test_widget_discovery_progress.py)
can show a group name before each reader. Back before cloud stopped
after two reads, with no picker or recording. A new explicit local-only
pass recorded once and returned once to the reordered row at index one.
Withdrawing the saved view before manually requested alternatives stopped
after three personal reads and one picker. No title reached the external
fixture.

In the [direct discovery fixture](../tests/test_source_discovery_progress.py),
Back before the last group skipped 700 of 808 synthetic nanoseconds,
both after confirmed absence and after requesting alternatives. Going
ahead kept the total at 808 even when each progress prompt advanced the
fake clock by 30,000. These values test which waits are counted. They
do not predict service latency.

## Narrow Home without restoring hidden lists

In Display, filter by name or composition. Check the count of matching
rows already selected. Keep those matches to narrow the draft without
restoring hidden rows. Replacing the selection with every match remains
available. Neither operation creates a rule for future pins.

The [100-pin fixture](../tests/test_skin_display_narrow.py) started with
91 visible lists. Of 25 mixed lists, nine were hidden. Keeping the 16
checked matches took three replies and seven profile checks. Replacing
the selection and hiding nine exceptions again took 14 replies and 18
checks. Each path read two header sets and zero previews. A separate
Save kept the original order and all 100 pins after restart.

To remove local pins instead, [show hidden pins](../tests/test_skin_unpin_hidden.py)
before checking individual rows. Finding hidden pins two and 99, selecting
both and reaching a decision on review took five replies versus 13
through sequential pages. Review still includes every checked pin even
when the filter changes. Apply stages removal. Saving left 98 pins,
the same visible Home rows and all 100 playlists in the catalogue.

## Choose a saved source early

A [saved Video row](../tests/test_widget_discovery_early.py) can offer
a confirmed personal match while later groups remain unchecked. The
local movie choice used one reader instead of three. Stop returned
focus once to the reordered movie. Only the matching delivered callback
allowed the return.

For an episode, Finish checking read the two remaining groups once and
kept the original local result. The fake clock showed the first menu at
three nanoseconds and all reads at 100. This measures accounting only.
The second menu required an explicit selection. Stop restored episode
three. The early menu operates within personal sources only.

## Choose an episode by title

From [Home](../tests/test_skin_compact_episodes.py) or a
[Search result](../tests/test_skin_episode_find.py), narrow the chooser
to a known aired episode name. A miss opens no substitute. Even a single
match needs confirmation. Choosing a source remains separate.

In a 5,000-episode season, choosing the last episode by number took four
menus of five, ten, ten and ten options and five series reads. Searching
by name took a single confirmation and two reads, excluding typing.
Cancel used one read. The Search journey used one original Trakt fixture
lookup. Stop restored the selected result, then Back and Up returned to
the search action and original local card.

## Move matching Home rows together

In Settings, open Display and Reorder. Choose visible rows, filter by
name or creator and bring matches to the front. Page through the proposed
order, then Apply or continue editing. Save separately to persist. Each
group keeps its previous order. Hidden slots stay fixed in visible mode.

The [100-pin comparison](../tests/test_skin_order_group.py) moved 49
visible matches while keeping the second pin hidden in place. Moving
pins individually with direct page jumps used 193 replies and 197 profile
checks. Grouping took four replies and eight checks. Both paths read
headers twice and opened zero previews. Counts exclude Save. Reopening
after Save preserved the order.

## Find a title in a saved Video season

The [saved folder](../tests/test_widget_episode_find.py) supports the same
name shortcut as Home and Search. Only aired episodes in the open folder
can match. Confirm by season, number and title. A changed match during
selection cancels. A miss leaves the folder open.

Episode 500 took three number menus or one title confirmation with zero
additional data reads for either choice. Refreshing after a recorded stop
still cost seven reads. Finding an earlier pause by name in that returned
folder left focus on episode 500 and preserved the parent selection.

## Find inside local Search results

Use Find on a local title card to jump within the active query and media
filter. Repeat the text to cycle. A miss preserves the card but blocks
Select. Opening details and returning from a recording preserve a hit.
Searching Trakt still requires a separate action.

The [1,983-movie comparison](../tests/test_skin_local_find.py) reached
movie 1,981 in one Find with four profile checks versus 1,980 Right
presses with 3,960 checks. Find built one reusable title order and
skipped 99 page searches. Jump by page remains cheaper if the page
number is known.

For ten lists of 1,000 distinct movies named Night 1 through Night 10000,
open a fresh local Night query each time. Across 31 trials, finding
Night 10000 took 4.34 ms median process CPU. Finding Night 2 immediately
afterward took 0.08 ms. Only an explicit Find needed the full order here.
These figures exclude opening Search, input and device rendering.

## Change media inside My List

On an open All, Movies or Shows preview, change the media filter without
leaving the list. Keep the header search and follow the same title by
type and ID. If the new filter excludes it, start on page one without
selecting a replacement. An empty destination keeps the original preview.
Visibility and pins do not change.

In the [100-list trial](../tests/test_skin_list_filter_preview.py),
movie 999 appeared in slot 18 of page 100 among 2,000 mixed titles.
Switching to Movies put it in slot 19 of page 50. Reopening and finding
it again cost eight actions, two preview reads and 20 profile checks.
Changing the open filter cost one action, one preview read and six
checks. Back returned to the same list at position 85. With another movie
list withdrawn it returned to position 84. With the selected list gone,
Back retired the preview.

On the same fixture, 40 alternating Movies and All changes took 3.21 ms
of CPU versus 5.08 ms on `2b235cf` (median of 11 runs after one warmup,
mock profile included). These offline figures exclude Kodi rendering.
Only Back needs the matching headers. If the filter returns to its initial
value and the catalogue count is unchanged, Back reuses the original order
after checking the profile.

## Choose from a long season

The [500-episode check](../tests/test_widget_episode_preflight.py)
validates the folder before the menu, after each reply and after binding
the episode. The last reply also supplies the check immediately before
binding. No result carries over to a new dialog or selection.

Across nine paired runs the median CPU time by name fell from
85.35 to 65.41 ms with three full season checks instead of four.
Number selection fell from 144.86 to 118.65 ms with five checks instead
of six. Neither path made an additional library read. These observations
compare the same fixture on one host and exclude user input.

## Preserve Next during a subtitle change

The [recording player](../tests/test_native_adapter_subtitle_pause.py)
watched ten seconds, paused for 60 and watched another 85. A timer poll
during track selection or a visibility change returned busy without a
position read. Previously that poll discarded the first interval.
Each journey now retains 95 seconds of evidence and offers Next once.
The pause contributes nothing. A seek or interrupted reading still
prevents joining unrelated intervals.

## Find in the active section

Use [Find](../tests/test_skin_tab_find.py) to move focus inside an open
Home row, My List preview or Search result. Repeat the same text for
another match. A new Find cancels queued artwork. Select remains separate.
This command neither opens a different list nor submits a Trakt request.

Starting at the first card of pin 100, each route reached Night 1983 on
page 100, slot three. The table excludes reaching the pin and typing.
Jump assumes the viewer knows the page. Local CPU medians include
instrumented profile checks over three sequential and 31 shortcut trials.

| Route | Preview reads | Profile checks | Median CPU |
|---|---:|---:|---:|
| Right 1,982 times | 99 | 4,558 | 91.91 ms |
| Jump with two replies, then Right twice | 1 | 16 | 0.28 ms |
| Find by name | 1 | 10 | 0.42 ms |

## Show useful directions

The [layout study](../tests/test_skin_home.py) now shows one footer
for the current focus level. The tab bar suggests Down. Each child
shows Up and names the return tab. All 17 stops keep their previous
destinations. The old shared hint advertised a direction that stayed
in place at each stop.

Six mutually exclusive hints increased the XML from 34,115 to 36,309
bytes. Median Python ElementTree process CPU across 101 parses stayed
near 0.65 ms. Median traced peak memory across five parses grew from
300,480 to 312,937 bytes. Check font fit and actual rendering on Kodi
before drawing device performance conclusions.

## Keep a title when switching media

With an open row, list preview or result, choose All, Movies or Series.
The [shared remote command](../tests/test_skin_tab_filter.py) retires
queued artwork. Follow the current title by media type and ID. If the
new filter hides it, choose again before opening details. An empty Home
or My List destination keeps the previous list. Switching the Home filter
starts a fresh row trail at that pin. Search keeps the query. Filtering
a Trakt result only examines the original response.

Each trial switched movie 999 from mixed page 100, slot 18 to Movies
page 50, slot 19. The old Home route reopened pin 100 and used Find.
Search used Up, Right, Down and Find. The new route took one command
in each section. Profile checks are local, separate from service calls.

| Context | Actions before | Profile checks before → after | Preview reads before → after |
|---|---:|---:|---:|
| [Home](../tests/test_skin_home_filter_row.py) | 6 | 22 → 10 | 2 → 1 |
| [My List](#change-media-inside-my-list) | 8 | 20 → 8 | 2 → 1 |
| [Local Search](../tests/test_skin_search_filter.py) | 4 | 10 → 2 | 0 → 0 |
| [Explicit Trakt response](../tests/test_skin_search_filter.py) | 4 | 10 → 2 | 0 → 0 |

In a separate 2,000-title fixture with one mixed list, median process
CPU over 31 switches was 0.32 ms on Home, 0.39 ms on My List, 0.54 ms
in local Search and 0.28 ms in the explicit response. Each response
trial used one initial fixture read and zero further queries.

## Check a name before choosing an episode

In Home or Search, [show available titles](../tests/test_skin_episode_titles.py)
with `show_titles=True` and a range picker or exact episode key. Only
the final menu adds names. Missing titles keep the number and watched
status. If a shown name changes before confirmation, the choice expires.

With 5,000 indexed episodes, compact Home menus contained 5, 10, 10 and
10 entries. Five series reads sufficed with or without names. Exact
Search confirmation for S2E4999 formatted one name using two reads.
Neither path starts playback.

The [independent Video chooser](../tests/test_widget_episode_titles.py)
also accepts `show_titles=True` in an open season or a returned folder.
For 500 episodes it inspected names only for the final ten rows, or one
for exact entry. It checked the shown names again after the reply and
after binding the selection. No further library reads were needed to
choose from the open folder. A changed label invalidated the choice.

## Choose a known episode number

In an open [Video season](../tests/test_widget_episode_number.py), enter
the episode number. From [Home or Search](../tests/test_skin_episode_key.py),
give both season and episode. Only an aired match in scope reaches the
confirmation menu. A miss never opens another episode. A number cannot
authorize a source or supply a resume position.

For S50E24 the [compact menus](../tests/test_skin_compact_episodes.py)
needed four replies and five series reads. Exact entry used one reply
and two reads. The original Trakt fixture was read once. After a separate
source choice and recorded stop, Back and Up restored the local card.

For S1E500 the Video chooser used three folder checks instead of five.
Across 21 alternating trials per route, median host CPU fell from 117.88
to 70.02 ms. Counts exclude entering digits. After clearing the synthetic
library cache, reopening cost seven reads. Choosing episodes 3 and 500
from the returned folder resumed at 143 and 98 seconds respectively
without additional library reads. The parent and episode focus stayed put.

## Resume from the open Search preview

Explicitly use the [saved preview](../tests/test_skin_preview_startup.py)
when requesting local sources from a Search list. The chosen pin must
be visible and saved. Its name and card position cannot authorize playback.
Skipping the separate progress display reduced the movie and episode
journeys from four Video list reads to three through the landing check.

Both fixtures confirmed resume at 127 seconds. The movie then saved a
measured stop at 310 seconds and returned once to page two, slot two.
A conflicting list ID cannot replace the chosen pin. Changing the saved
layout invalidates the earlier choice.

## Confirm a named successor

With a saved series open in a Search list, request Next with
`show_titles=True`. The [saved preview check](../tests/test_skin_named_successor.py)
shows “Second Light” alongside S2E1 before confirmation and on the
updated panel. A source still needs a separate action. A title correction
during that action prevents recording. Back at confirmation leaves the
original list focused without opening a source.

Both numbered and named confirmations used one list read, one checkpoint
read, three local series reads and one reply through the panel update.
Mutable rows and a published episode index gave the same counts.
Stopping the recording returned to the preview, then Back reached the
same list header and Search result. These checks do not cover Kodi text
fit or input latency.

## Find across a long saved season

In the [500-episode Video check](../tests/test_widget_episode_title_work.py),
each title ends in 220 copies of “É”. Searching for “éÉ” and taking the
last option on three menus reached episode 500. Matching unchanged titles
once per dialog cut matching calls from 2,500 to 500. The journey retained
all five folder checks with no extra data reads. Back on the second menu
stopped after two checks. A newly named match invalidated the open menu.

Against `a4fa750`, median CPU for the picker alone fell from 4.715 to
1.287 ms over 40 alternating pairs after two warmup pairs. All 80 timed
selections returned slot 499. This isolates local menu work and excludes
folder checks, identity binding, input and rendering.

## Find across an indexed series

For a broad Search match, [the episode picker](../tests/test_skin_episode_find_work.py)
filters a current, immutable series once per dialog. Choosing a season
takes a slice of those matches. Each range still checks access and reads
the series again. A changed publication needs a fresh comparison. Mutable
rows always take the full path.

In a 5,000-episode season with 220 copies of “É” appended to every title,
searching for “éé” and taking the last entry at each step reached S2E5000.
Median CPU for the Search choice fell from 41.47 to 10.96 ms against
`6c221ab` over 31 alternating pairs after two warmup pairs. Both paths
used five local series reads and four replies. The timing excludes index
publication, text entry, the initial Trakt fixture lookup and source choice.

## Correct Home settings

In [Display](../tests/test_skin_display_return.py), hide pin 2 on page
ten, review checked rows, then choose All pins to hide its neighbour.
The full order returns to page ten even if the review is empty. Against
`3021b43`, this took six replies and ten profile checks instead of seven
and 11 with a direct page jump. No title previews opened. Losing a pin
blocks the return. A fresh dialog starts on page one.

In Reorder, choose Another after a swap to keep browsing. Even if the
next filter finds nothing, Apply still stages the swap. Back discards
it. Only Save changes the next session. In the [100-pin check](../tests/test_skin_order_apply.py)
with pin 2 hidden, swapping pins 1 and 100 and applying after a miss took
seven replies and 11 profile checks. Clearing the filter and selecting
again took nine replies and 13 checks. Both paths needed two header reads
and no previews.

## Avoid a late Resume prompt

A [manual subtitle request](../tests/test_skin_unavailable_startup.py)
after AV start ends the Resume window even if no tracks or dialog are
available. In saved Home and Search trials the unavailable action
prevented two subsequent list reads and a prompt at 127 seconds. Stop
still returned to the original card. An ignored request leaves the
window open.

In [saved Video](../tests/test_widget_unavailable_startup.py), the same
decision after restart avoided two independent progress reads, four
checkpoint reads and a prompt at 3,700 seconds. Stop preserved the
original checkpoint. Busy and ignored requests kept Resume available.
This check covers the local recorder only.

## Undo display and removal edits

In Display, Undo restores the last change to checked rows. It leaves the
current filter and artwork limit alone. In [a 100-pin check](../tests/test_skin_display_undo.py),
correcting Clear took 10 replies instead of 17 with Back and re-entry.
Profile checks fell from 25 to 14 and header reads from four to two.
Neither path opened any title previews.

In Reorder, Undo reverses the last move, swap or group change. In removal
review, choose Keep on a displayed pin to leave it on Home with its
existing visibility. Review restarts at page one for the remaining pins.
Keeping the final one returns to the selection page. Back discards the
dialog. Apply stages edits and Save persists them.

The [combined rehearsal](../tests/test_skin_unpin_keep.py) corrected all
three edits before one Save. Settings opened no previews. Restart retained
99 of 100 pins and read only the two visible rows, in order 3 then 1.

In the [reorder comparison](../tests/test_skin_order_undo.py), a mistaken
49-pin group move followed a long swap. Undo kept the swap and the hidden
slot. Compared with cancelling and repeating the swap, replies fell from
14 to 10, profile checks from 22 to 14 and header reads from four to two.
Neither route loaded titles.

## Correct a saved Video source choice

Set `compact=True` on the offline saved Video discovery menu for a
personal-only choice. Pick a range, then a numbered source. To change
range once, reply with `('range', index)` using the zero-based position
in `menu.other_ranges`. The new page still requires a visible selection.
Back cancels. Source labels omit fixture names. The original recording
and confirmation checks still apply.

With [40 sources](../tests/test_widget_compact_sources.py), correcting
the first range to the last and selecting supplied link 40 took three
replies and three group reads. Back and reopening took four replies
and six reads. Both routes selected the same recording. The corrected
route returned to the reordered movie after Stop. With an early local
choice, correcting the range did not trigger either remaining reader.

[Reader waits](../tests/test_widget_menu_wait.py) exclude dialog time.
In a scripted example, the early menu reported 3 ms and listed supplied
and cloud checks as pending. Finish checking read only those groups and
reported the original 3 ms first match and 100 ms total. A failed local
read stayed unknown and did not appear in the pending group list.
These values test timing arithmetic, not provider speed.

## Correct the Next episode file

After confirming Next, use the [compact local picker](../tests/test_widget_next_compact.py)
to change ranges without spending a second approval. In a 20-file fixture,
choosing the first range, correcting to the second and selecting file 20
used one local reader call. The final series check ran once. Stop returned
focus to the successor. Back consumed the approval without that final read
or another dispatch. A replacement file matching the previous episode
blocked the corrected page. No range choice starts playback.

## Return to the previous match

After Find, use Find Previous to recover a skipped title. From the first
match it wraps to the last. Find Next reverses the step. Both stay in the
current filter and require a separate Select. A miss disables both.

- In [Home](../tests/test_skin_home_previous.py), “Night 198” matched
  five titles. From the first, reaching the last took one reverse action
  and one preview read, versus four forward actions and two preview reads.
- In [My List](../tests/test_skin_list_previous.py), reversing from the
  first of 1,983 hits opened only page 100. Moving forward through every
  match opened 99 pages. These counts compare the two Find directions.
  Jump remains available when the destination page is known.
- [Local Search](../tests/test_skin_search_previous.py) reached the same
  last slot on page 100 with one reverse action. Across seven alternating
  pairs after a warmup pair, median local CPU was 0.061 ms for this step
  versus 25.12 ms for all 1,982 forward steps. This excludes setup, initial
  Find, input and rendering. In the separate Trakt fixture, reversing,
  opening details, stopping a recording and changing direction used one
  explicit lookup and one response scan in total.

When comparing distant [Search matches](../tests/test_skin_find_reversal.py),
reversing the last step uses one extra offset. No other titles need to
be inspected between those hits. A change of query clears it, and a
withdrawal during navigation discards the selection. With two hits at
opposite ends of 10,000 titles across 100 lists, ten pairs of Previous
and Next took 0.88 ms of median process CPU versus 20.08 ms on
`7218045`. Both paths kept 80 profile probes. These were 21 synthetic
trials after two warmups each, excluding initial Find and rendering.

## Measure one Search lookup

On explicit Search Trakt, `SearchRemote.lookup_wait_ns` measures the last
reader call only, even when the reader fails or the response is discarded.
It contains no query or result. Cancelling before the read, editing, losing
access or closing clears the measurement.

In the [scripted loading check](../tests/test_skin_lookup_wait.py), 500 ms
for loading and three 100 ms cancellation probes contributed nothing to
the reported 37 ms reader wait. The full scripted turn took 837 ms.
Against `bb50c7b`, the same action built two views instead of seven.
All 14 profile probes and the single read remained. These are model views
and scripted times. Kodi drawing and live service latency remain unmeasured.

## Revisit large lists

These offline comparisons use fabricated lists. Local CPU times exclude
Kodi drawing, network latency and remote input.

- [Home Settings](../tests/test_skin_pin_budget.py) now looks up the
  configured IDs and any new candidate directly, including hidden pins
  for withdrawal checks. With five pins among 100 lists, 1,000 Settings
  reads took 5.8 ms of CPU versus 20.2 ms before. With all 100 pinned,
  the same comparison was 23.8 versus 30.0 ms. Each figure is the median
  of seven runs after one warmup. Each read still checked the profile twice.
- [My List](../tests/test_skin_list_filter_cost.py) kept movie 999 focused
  through ten switches between Movies and All in a 2,000-title list.
  The switches needed one position scan, ten page reads and 60 profile
  checks instead of 80. Header searches fell from ten to zero. Selecting another title drops
  the saved position.
- [Local Search](../tests/test_skin_search_list_order.py) returned from
  matching lists to page 500 and repeated Find six times across 10,000
  titles. Reusing the verified order avoided six full title scans with
  all 72 profile checks intact. A withdrawal invalidates that order even
  when the current page looks unchanged.

## Check one Home title

When a selected title needs another access check, Home verifies the
surrounding headers and reads cards from the selected row only. Back
still renders the full window. In the [four-row rehearsal](../tests/test_skin_focus_cost.py),
choosing a local file and stopping the recording took 30 preview reads
instead of 120, with 371 profile checks in both cases. Returning to the
third row read all four previews again and focused the eighth card.

## Correct a short group

In saved Video, [change an episode range](../tests/test_widget_episode_range_change.py)
once. Switching from 491–500 to 481–490 and picking 490 took four
replies and six checks versus six and eight on reopen. Stop returned to 490.

[One last match](../tests/test_widget_episode_short_range.py) among 1,001 hits
can switch back to the first thousand. Picking E2000 took five replies
instead of six and 2,002 title checks instead of 4,004. Confirm the episode.

For an [exact Search request](../tests/test_skin_episode_projection.py)
on a mutable 5,000-episode fixture, opening
S2E5000 through recording and return needed eight series reads and 13
full validations. Projecting the requested episode after validation cut
title checks and option tuples from 65,000 each to 13 each. Median CPU
time fell from 205.5 to 149.9 ms over 20 alternating pairs after two
warmup pairs. This excludes device and service time.

## Check progress in the open list

[Checking progress in a Search preview](../tests/test_skin_preview_progress.py)
saved two replies and one membership scan across 100 lists sharing a movie.
Both paths read Video once and showed 2:07. Median CPU fell from 13.50 to
11.46 ms over 21 alternating trials after two warmups. Reading [one header](../tests/test_skin_progress_headers.py)
still catches withdrawals elsewhere in the layout.

Page two resume used four Video reads.
Stop restored Find. Back reached the header and Search card.
Series still require an episode choice.

## Choose an aired episode by number

The [500-episode Video season](../tests/test_widget_episode_picker.py)
reached S1E500 in three menus (5, 10 and 10 rows), or 25 Down and Select
presses from the first slots. Back cancelled the final choice. Reopening
the stop after cache clearing used seven synthetic reads. Checking S1E3’s
143-second position needed no more reads and retained S1E500 and parent focus.

## Visit a saved Video folder from Search

From a [Search preview](../tests/test_skin_search_folder.py), finding movie
22 on page two made no Video request. Opening the same pin read one saved
list. Back restored Movies, Find, the header and original result without
another search. Hidden or same-name substitutes failed.

With 100 visible pins and a preloaded 2,000-title mixed Video list,
visiting page 100 from Search took 5.48 ms median CPU and peaked at
135,713 traced bytes. Home rose from 6.09 to 6.28 ms while peak memory
fell from 234,945 to 135,025 bytes. These synthetic measurements used
31 interleaved trials after two warmups and five separate memory trials,
excluding selection setup.

## Correct a range without reopening Search

From the first menu of individual pages, titles or list names, switch
once to another range from the last range menu. Choose an item there
explicitly, even if only one remains. Back cancels. In a 500-page search
the correction stays within the hundred pages already chosen.

- [Local Search](../tests/test_skin_jump_correction.py) reached page 500
  after a wrong ten-page range with four replies instead of six. Back
  from details restored the same result. In a synthetic Trakt result,
  cancelling a replacement and trying again used the original response.
- With [100 pins](../tests/test_skin_row_range_change.py), changing
  the first range to the last saved one reply. Home checked the profile
  14 times instead of 18 and opened one preview either way. Saved-pin
  Search checked it 30 times instead of 42, scanned matching pins once
  instead of twice and still read one Video list.

## Reuse the result order after a large jump

For more than 2,000 matches, the first local page picker can reuse
the title order from its count after a confirmed jump. The order holds
at most 10,000 title references. Back discards the new order. A direct
jump to page 500 can also reuse its full scan. This changes no Trakt
request or account check.

With 10,000 synthetic titles, jumping to page 500, finding movie 4999
and switching to Movies and back to All gave these median CPU times.
The comparison used 40 alternating pairs after two warmup pairs.

| Route | Before | After | Match scans | Profile checks |
|---|---:|---:|---|---:|
| Picker | 9.97 ms | 5.66 ms | 3 to 1 | 18 |
| Direct jump | 8.44 ms | 5.64 ms | 2 to 1 | 8 |

The picker sequence peaked at 461,766 traced bytes versus 467,035 before.
Between jumping and Find, retained memory rose from 5,834 to 84,830 bytes.
Cancelling the first picker cost 2.91 ms instead of 1.49 ms and peaked
at 461,766 bytes instead of 370,262. Reopening after Back reuses the count.
Check this tradeoff on the target device before enabling the skin.

## Resume after a manual seek

An [explicit seek](../tests/test_native_adapter_seek_hint.py) during a native recording interrupts the old position,
even if Kodi supplies no separate seek callback and the timer read fails.
Previously a stop could still report 30 seconds from before the seek.
A failed manual seek could also leave Resume waiting for its old target
and accept a later sample at 25 seconds. The offline adapter now rejects
that confirmation without another timer read.

In the [reopened Home fixture](../tests/test_skin_saved_focus_cost.py),
details and saved progress read the selected row twice in total instead
of reading all four rows twice. Both paths used 35 profile checks and
one Video read. Back rebuilt the four rows and focused the third one.
Withdrawing the last row after the selected preview blocked Video access.

On a [returned Continue folder](../tests/test_widget_returned_continue_cost.py)
with 50 pauses, redrawing and choosing a different pause rebuilt one
identity instead of 200. Both paths made six original guard calls, seven
returned guard calls and six ownership checks, with no new feed reads.
The full ordered rows still have to match. Median host CPU fell from
5.85 to 4.77 ms over 51 synthetic visits after four warmups.

## Correct Next

On 10,000 fabricated shows, confirming named S3E1 in local Search,
choosing a local source and stopping the recorder returned to page 500,
index 19. Catalogue scans fell from 16 to 4 with 122 profile checks,
seven progress reads and one source read. Median test CPU fell from
61.21 to 21.48 ms over 12 paired runs. TV latency remains unknown.

In tagged Video Next, choosing 1–10 by mistake used to end the attempt
on correction. Switching once to 11–20 and picking file 20 now takes
three replies and one local read. The series is checked again before
the new page appears. Back cancels even with one file.
