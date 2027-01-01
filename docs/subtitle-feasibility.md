# Kodi subtitle service review

**Use Kodi’s player controls for the first trial.** Let the viewer choose an
embedded track, adjust delay or open subtitle search. Leave automatic search
on playback start and a direct OpenSubtitles API client out of HomeFX.
This covers the source review in [batch 5](playback-plan.md#implementation-batches).
Device acceptance is still open.

## What opens a search

Kodi 21.2 Omega has [separate movie and TV service settings](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/system/settings/settings.xml#L839-L869).
Both allow an empty selection. A missing external service should leave local
playback usable.

1. Kodi’s [Search control](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/video/dialogs/GUIDialogSubtitleSettings.cpp#L187-L206)
   opens a dialog. [Opening it](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/video/dialogs/GUIDialogSubtitles.cpp#L196-L213)
   can pause the player and starts a search if a service is selected.
   Simply opening this dialog can disclose viewing information.
2. Kodi [passes search languages and a preferred language](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/video/dialogs/GUIDialogSubtitles.cpp#L345-L389).
   The [service entry point](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/blob/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8/resources/lib/subtitle_downloader.py#L111-L149)
   handles search, manual text search and download. Search can use media
   identifiers or fall back to a filename. Treat results as candidates.
3. Kodi’s [download-first setting](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/video/dialogs/GUIDialogSubtitles.cpp#L415-L426)
   defaults off. It can act on a nonempty result when the player has zero
   subtitle tracks and the current file differs from the last automatic
   download. An existing track in the wrong language still counts. Leave
   this setting off for manual testing and preserve the viewer’s settings.

## Interface and privacy

The [native player adapter](playback-events.md) should follow the active
playback attempt through AV start, pause, resume and termination. Kodi
owns track selection and delay. HomeFX should neither open a dialog on AV
start nor initiate another search, seek, resume decision or dispatch after
the viewer closes one. Ignore late callbacks from a prior attempt.

Keep credentials, session refresh and quota handling inside the subtitle
service. The [manifest](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/blob/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8/addon.xml#L1-L14)
recommends registration. The [client](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/blob/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8/resources/lib/osclient/provider.py#L415-L429)
also attempts downloads without credentials. Availability and daily allowance
depend on the service. Do not promise a fixed allowance or anonymous access.
The [download handler](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/blob/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8/resources/lib/osclient/provider.py#L461-L481)
can retry a 401 once with credentials. It distinguishes daily exhaustion
(406) from throttling (429). HomeFX must add no retry.

The service can [read the playing path](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/blob/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8/resources/lib/data_collector.py#L51-L55).
Its [filename cleanup](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/blob/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8/resources/lib/utilities.py#L89-L108)
alone cannot establish privacy for all signed URLs. Start with authorized
local media. Before trying provider-backed search, check with synthetic
path and query markers that credentials and private links cannot reach
search requests, diagnostics or cached results. Keep that trial deferred
if this cannot be verified.

## Narrow the embedded track menu

For the offline recorder, pass `compact=True` and a two- or three-letter
language code to narrow the numbered menu. For example, `language="id"`
includes ID and id. It does not infer aliases or read a filename as a
language. The preferred code alone only sets focus. Duplicate entries
keep their original stream numbers. Even one match requires confirmation.
A miss never starts external search.

From the unfiltered compact range menu, [narrow in place](../tests/test_track_range_language.py)
with `('language', 'Id')` once. Choosing the second of two matches still
selected stream 64 in Home, Search and saved Video. The recorder read
the stream list six times instead of eight with Back and reopen. Counts
exclude typing. Verify focus and entry time on a remote before acceptance.

| 64-stream fixture | Before filtering | After filtering |
|---|---|---|
| [Native adapter](../tests/test_native_track_language.py) | Seven ranges then four rows, eight stream reads | Two rows, six reads |
| [Saved Video](../tests/test_widget_compact_tracks.py) | Seven ranges then four rows, six stream reads | Two rows, six reads |

Counts exclude entering a code. Both selected stream 64 at index 63.
The native recorder kept its 25-second bookmark. Saved Video restored
the reordered row once after stop. A miss needed two stream reads and
no selection. The [source menu](../tests/test_source_track_language.py)
also checks that changing the supplied file before a second prompt
blocks selection and that choosing a host track performs no additional
resolution. These checks use fabricated local fixtures only.

## Offline manual controls

After a verified AV start, the [source menu](../tools/source_handoff.py)
accepts a manual track request tied to the original callback handle.
This covers local files, supplied media, supported host links and existing
cloud downloads in the recorder. A replay of the same title needs a new
handle. Opening the simulated search dialog requires a verified local
file. The recorder passes no URL, filename or title to the dialog.

On a [saved local recording](../tests/test_widget_tagged_restart.py),
request hide or show with the current dispatch tag and a Boolean.
An optional visibility recorder receives only that flag and tag.
The action works during playback or pause without choosing another
stream or opening search. A separate manual search opens the local
fixture dialog without arguments. A lost acknowledgement or stop
during the visibility call leaves the outcome uncertain. Never retry
automatically. A recorded request cannot prove that text is visible.

[Widget list controls](../tests/test_widget_subtitles.py) and
[Home and Search](../tests/test_skin_visibility_video.py) share the local
recording reservation. A viewer can request show or hide while paused,
even without a list of embedded tracks. The request takes one Boolean
and the original callback handle. It never enumerates streams, changes
language or opens search. A captured stop blocks the request immediately.
If list access changes after recording, report uncertainty and do not
repeat the action. Real subtitle visibility and timing need a device.

The [recording player journey](../tests/test_native_journey.py) uses a
viewer request tagged with the current attempt and account generation.
The [picker](../tools/native_tracks.py) preserves stream order, numbers
duplicate entries and highlights an exact language code match ignoring
case. It displays only two- or three-letter codes and substitutes a
neutral label for other names. The viewer still chooses the track.

[Kodi 21.2](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/interfaces/legacy/Player.cpp#L515-L547)
returns each stream's language or a fallback name. These labels cannot
prove whether a stream is embedded or external. For a valid index,
`setSubtitleStream` also enables visibility. Its void return gives no
confirmation of the result.

The recorder checks the tracks before opening the picker, before applying
the choice and after the setter returns. At each step it reads a nonempty
list at most twice, comparing even hidden names. It checks each returned
list for in-place edits during the ownership check. A second read can
also detect a [reorder hidden by a detached copy](../tests/test_native_tracks.py).

A detected change before the prompt or setter blocks that action. A change,
failed read or loss of ownership after dispatch leaves the result
`uncertain` without a retry. Cancellation during the setter skips further
reads. A `selected` result means the setter returned normally and the
observed lists matched. Identically labelled tracks can swap places and
the player can change after the last check. Verify the actual language
and visible text separately on TV.

The [search tests](../tests/test_native_subtitles.py) inject a dialog
that takes no arguments. Results and service errors are fabricated.
The harness does not establish what Kodi or the service sends externally.

The [direct provider rehearsal](../tests/test_direct_journey.py) limits its
subtitle controls to simulated embedded tracks. A fabricated path with a
private query marker appears as `Unknown` in the picker. Cancelling and
then explicitly choosing a track keeps playback paused at the same position
without another provider request. An account change during the picker
discards the choice. This path has no external search or download action.
Masking a label cannot establish that a subtitle service would handle the
playing path privately.

## Acceptance scenarios

Run the TV column later with the installed skin and a controlled movie and
episode. No real account is needed for embedded tracks.

| Scenario | Offline expectation | Kodi 21.2 TV check |
|---|---|---|
| Preferred embedded track | AV start triggers no external request | Select a language, adjust delay, seek and confirm sync |
| Wrong language or no track | No inferred match or automatic download | Open search explicitly and verify the movie or episode and language before choosing |
| Cancel or no match | Pause and resume keep one attempt | Back returns to the same video and preserves the prior pause state |
| Service absent, login rejected, 406 or 429 | No HomeFX retry, redispatch or completion | Verify absence with local media. Simulate failures offline instead of consuming quota |
| Stop or change item during search | Old events cannot affect a new attempt | Check the next video has no stale track and Back restores widget focus |

## Evidence boundary

On 2026-12-27 the Kodi Omega mirror
listed OpenSubtitles.com 1.0.90.
The archive measured 465,613 bytes with SHA-256
`e327c92ac9d09bfcb2330eb217a15632b3b04d655ccf064aaf8a33e3f04c7660`.
The manifest declares `service.subtitles.opensubtitles-com`, the
`xbmc.subtitle.module` extension, Python API 3.0.0, Requests 2.25.1+matrix.1
and GPL-2.0-only. Keep it separately installed.

Compared with [upstream v1.0.90](https://github.com/opensubtitles-dev/service.subtitles.opensubtitles-com/tree/69f9eaeff5465ad41672feb6c1032f8d5c84d5e8),
`addon.xml`, `service.py` and four files under `resources/lib` matched byte
for byte — `subtitle_downloader.py`, `data_collector.py`, `utilities.py`
and `osclient/provider.py`. This static comparison supports an Omega trial.
It does not authenticate the whole package or establish Android compatibility.
No external code was installed, imported, executed or bundled. No account,
search, playback or subtitle download was used.

## Correct a subtitle range

After picking a range, the first compact track page accepts one
`('range', index)` correction. Count from zero in the original range
menu, including the current range. Choose a different range. Back
cancels and the replacement page still needs a manual track selection.

On the [native recorder](../tests/test_native_track_range_change.py),
selecting stream 64 after a wrong range took three replies and ten stream
reads instead of four and twelve after reopening. The paused bookmark
remained 25 seconds. In [Home and Search](../tests/test_recording_track_correction.py),
the filtered menu reached stream 42 in six reads instead of eight.
Saved Video blocked the new prompt when the row, a hidden stream or
cloud authorization changed. No external subtitle search ran.

## Bind the track menu

Each saved Video recording player has one synthetic stream list. Bind
it on the first accepted selection, even if the viewer never opens the
menu. Compare the title, exact episode ID where present and selected
file before offering tracks again. A corrected episode can share the
same season, episode number and path with the old one.

For a different target, a manual request returns unavailable without
opening the picker or setting a stream. A later recording of the
original target still requires an explicit choice. These checks use a
recording player and do not establish device behavior.
