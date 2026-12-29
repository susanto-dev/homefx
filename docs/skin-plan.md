# HomeFX Skin implementation plan

[Owner decisions R10 and R11](decisions.md#2026-12-29--homefx-skin)
extend [B10](backlog.md#browsing-and-personal-library). This is an optional
Kodi 21 skin in development. There is no skin download or installation step.
Use the [existing widget setup](widgets.md) for current releases.

## What the viewer sees

| Tab | Main task | Remote behaviour |
|---|---|---|
| Home | Resume, see the next episode and browse pinned rows | Start with mixed titles. Filter by Movies or Series without changing tabs. |
| My List | Browse personal, private and public lists | Preview a list, identify its creator and pin it locally. Distinguish an owned public list from someone else's list. |
| Search | Find titles or playlists | Try local names and creators first. Make any future online lookup explicit. |
| Settings | Manage Home and account privacy | Reorder, hide, restore or remove rows without editing Trakt. Keep Kodi settings accessible. |

Left and Right move between tabs. Down enters the active section. Up returns
to its tab. Keep the selected tab and card when returning from details.
Loading one row must not start playback or provider discovery. A playlist
entry is metadata and conveys no permission to play anything.

## Parallel batches

The first three batches can be tested independently. S04 connects them.
Keep the existing Video and recovery work moving alongside this track.

| Batch | Scope and dependencies | Evidence needed to finish |
|---|---|---|
| S01 | Original four-tab layout, independent | [Home.xml](../skin/1080i/Home.xml) and [focus tests](../tests/test_skin_home.py) cover the static 1080p sample. Check Kodi rendering, Back, safe areas and focus on TV later. |
| S02 | Playlist discovery and preview, independent | [Catalogue](../tools/skin_playlists.py) and [tests](../tests/test_skin_playlists.py) cover synthetic owner, public, foreign private and revoked lists. Verify real Trakt identifiers, permissions, pagination and limits separately. |
| S03 | Local row controls, after S02 | [Row model](../tools/skin_home.py) and [tests](../tests/test_skin_rows.py) cover preview, pin, order, hide, restore and remove in memory. Verify durable per-profile preferences and recovery before persistence. |
| S04 | Connect S01–S03 with an offline Video adapter | [Focus adapter](../tools/skin_view.py) and [journeys](../tests/test_skin_view.py) map XML controls to safe headers and restore reordered rows by ID. Next, connect actual Video folders and test loading, denial and revocation on Kodi. |
| S05 | Public list discovery and personal list refresh, after S02 and S04 | Rehearse explicit search by name or creator and preview by validated Trakt list reference. Reject arbitrary URLs. Verify a public list going private and owner changes without stale cards. Keep online access gated. |
| S06 | Home performance and artwork, after S04 | Load visible rows first. Measure cold and warm startup, time to first usable row, request counts and peak memory. Check account isolation before any cache reuse. Use original placeholders until artwork rights are verified. |
| S07 | Details, progress and return navigation, after S04 and playback batches 2–6 | Test Continue Watching, Next, episode details and explicit source choice with the recording player. Recheck history corrections and return focus. |
| S08 | Kodi integration, after S04 | Provide fonts with documented rights, required windows, settings, accessible controls and a safe path back to the previous skin. Verify offline packaging separately from Preview. |
| S09 | Acceptance after S05–S08 | Owner TV checks, privacy after restart, large mixed lists, disconnect, rollback and distribution review. Check package capacity and immutable history before any release. |

## Current evidence and limits

The offline adapter follows Home, My List and Search focus IDs. A lost
selection leaves focus unset instead of opening a neighbouring row.
Discard previous labels on every refresh, including unavailable and empty
results. The adapter returns plain display data. No Kodi window is running.

The XML uses static sample labels and symbolic fonts HomeFXTitle, HomeFXMenu
and HomeFXText. It has no add-on manifest and does not call the Python model.
The offline catalogue uses synthetic creator identifiers and limits each
snapshot to 100 lists, 2,000 entries per list and 10,000 total. It filters
before paging in groups of 20. These are rehearsal limits. No API quota or
TV performance has been established.

Run `python3 tools/run_tests.py --pattern 'test_skin*.py'` from the repository
root. These checks need no Kodi installation, credentials, provider or network.
[Playback checks](playback-plan.md#implementation-batches) stay separate.
