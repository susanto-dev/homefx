# Remote navigation and playback checks

These [roadmap](progress.md#sprint-evidence) measurements use fabricated
catalogues, local profile probes and a recording player. Count dialog
replies separately from individual remote presses. No measurement here
includes keyboard entry, Kodi rendering or device storage latency.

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
