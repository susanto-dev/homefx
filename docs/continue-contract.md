# Enriched continue-watching contract

`Library.enriched_continue_view(now=None, feed='continue')` is an explicit read operation, used by the
[Development account-wide widget candidate](continue-widget.md). Public Preview
does not activate it.
It supplements paused-playback metadata with authenticated title details and watched
snapshots. The existing `continue_view` remains unchanged and never implicitly adds
these requests. Neither method starts playback, obtains sources or writes history.

## Identity, evidence and ordering

Pause rows often omit release dates. Movie details are fetched by the movie Trakt ID;
episode details use the verified show Trakt ID plus season and episode number. The
returned episode Trakt ID must also equal the pause ID. Different identifier
namespaces and title strings are never interchangeable identity evidence.

HomeFX fetches the complete movie watched snapshot once when enriching movies.
A matching movie ID in that snapshot excludes the pause before the movie
detail request. An episode with the same numeric ID still needs its own
identity check. HomeFX validates the movie history once and indexes
each distinct show's progress once before reading title details.
Show progress includes specials only when a pause under enrichment for
that show is in season zero. Known watched results
override stale pauses and are excluded. Missing episode progress remains
`watched=None` and `aired_unwatched=False`; it never becomes an unwatched assertion.

Only known aired metadata with unfinished progress enters the returned view. Future
and unknown release dates are excluded. A movie release date does not establish
regional or streaming availability. Results sort by latest paused UTC instant, then
stable identity. Duplicate pause IDs select the newest timestamp; a newer zero or
complete progress value supersedes an older unfinished one. Conflicting progress at
the same timestamp or conflicting episode coordinates fail the whole read.
Each episode ID must map to one show, season and episode number, and that
combination must map back to one ID. This check includes completed pauses
and rows outside the selected feed. Pause timestamps use the same format
as episode air times. Invalid offset minutes cannot shift a pause into a
different position or establish that an episode has aired.

An officially nullable episode title gets the display fallback `Episode SxxExx` with
`title_unknown=True`; it is not presented as a known provider title. Unknown duration
is not invented. Progress remains a percentage and is never converted into resume
seconds. Every returned row has `playable=False`.

## Bounds and failure behavior

At most 100 pause rows and 50 distinct unfinished candidates are accepted, without
silent truncation. The mixed feed retains its original reference domain and URL.
The optional feed values `continue_movies` and `continue_episodes` use independent
account-bound folder and item references. Filtering follows full pause validation
and bound checks. Only episodes can lead to season navigation. Each nested open
rechecks current membership in the originating feed.

For a widget detail or nested show link, HomeFX matches the opaque item
reference against unfinished candidates in the requested feed after validating
the entire mixed pause snapshot. Exactly one match is required before any
history or title request. Only that candidate proceeds through the usual
watched, metadata identity and air date checks. A watched, future or undated
match is unavailable. A required read failure still fails the open.
Full folders and finder searches continue to enrich every candidate in scope.

Enrichment reads details once per remaining candidate and watched progress
once per applicable account/show. This caps the operation at 101 logical data reads
(pauses, details and history), before underlying bounded pagination, optional saved
preference identity checks and credential refresh. No sleeps, background jobs or
retries are added. Empty or entirely zero/complete pause data causes no detail or
history read.

Input clock validation precedes account work. Invalid timestamps, future pause times,
malformed identities/progress, mismatched details, provider failures and account/data
revision changes reject the compound result and clear its invocation cache. A partial
successful list is never returned after such a failure. The existing bounded cache
stores only invocation-memory response copies; no persistent history/cache is added.

Tests use fabricated responses and temporary accounts only. They establish library
contracts, not a live Trakt response, entitlement, playable source, device resume
position, successful scrobble or TV acceptance. The Development widget guide explains the extra reads and unknown watched state;
actual endpoint and device acceptance remain unverified.
