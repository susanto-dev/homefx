# Shared account interaction contract

`AccountFlow` accepts the existing Trakt or Real-Debrid session protocol. Its caller
supplies the session, UI, cancellation/wait callbacks, monotonic clock and a local
disconnect callback. It constructs no transport or Kodi screen and is not activated
by any preview route.

Use `Library.disconnect` for Trakt so account-bound list choices and invocation
cache are cleared with local credentials. Use `debrid_session.Session.disconnect`
for Real-Debrid. Both accept an expected generation and reject stale confirmations.
If the account changes during the initial status check, the controller skips
confirmation and reports the change. Only an explicit successful cleanup
result confirms disconnection. Provider-specific wording describes the cleanup.
Local disconnection does not revoke authorization remotely or erase profile backups.

The controller confirms replacement, issues a device code, shows only its user code
and canonical verification URL, and polls when the session permits. It bounds total
interaction time and waits in intervals no longer than one second. Transport calls
need their own bounded cancellation/timeouts; the controller cannot interrupt them.
Callback errors produce fixed outcomes without including request bodies, credentials,
filesystem paths or user codes. Both providers' explicit `session_changed` errors
preserve that outcome. Invalid or unknown failures remain failures.

The monotonic time budget includes replacement confirmation, account generation
and timing reads, and cancellation checks. The flow checks cancellation on both
sides of each deadline read so an abort during that read stops replacement,
code display or polling. If confirmation runs late or the clock
regresses or fails before `begin_login`, the flow sends no login request and
leaves the existing local grant intact. Starting a confirmed replacement removes
the previous grant. The flow checks the deadline before showing the code, while
waiting and during poll cancellation checks. If Kodi starts shutting down
while creating the progress dialog, the UI closes it without displaying the
code and the flow cancels the attempt without polling.

## Provider-specific meaning

A Real-Debrid success means the user-bound grant was installed locally. It does not
prove subscription entitlement, account-library correctness, a playable source or
successful playback. No account/download request follows authorization automatically.
No public application secret is supplied to this controller or bundled in HomeFX.

Real-Debrid's unverified pending-authorization responses are not guessed from a status
code. The session may receive an explicit, reviewed pending-response classifier; no
classifier is supplied by this controller. Unrecognized 400/403 responses fail once
rather than retrying indefinitely or asserting a distinct denial event. Local device
code expiry remains an `expired` result. A provider's future verified denial contract
would need explicit upstream support before exposing a distinct denial result.

Cancellation and replacement reject late installs. Cleanup is tied to the attempted
generation so it cannot erase a newer account. A prompt failure attempts UI cleanup;
a close failure cannot undo an already committed authorization. Code display is an
intentional private UI action, never diagnostics or persistence.

## Trakt sign-in cancellation

Only one poll can run per session. Cancelling or replacing the attempt
remains possible while that poll waits for a response. The
[commit tests](../tests/test_trakt_session.py) pause a poll immediately
before and after saving a synthetic grant in a temporary profile.

Both cancellation and installation check the same generation inside a
storage transaction. If cancellation commits first, it returns `True`
and the pending installation fails. If installation commits first,
cancellation returns `False` and the grant stays connected. A storage
failure stops local polling and reports an error. In that case, check the
account again because an installation already in progress may still commit.

## Trakt read recovery

Trakt clears the affected grant when a read returns HTTP 401 or a refreshed
token expires within the safety margin. If another login wins the store lock
before cleanup, the original read reports `session_changed`. The new account
stays signed in. HomeFX does not retry the read or refresh with that account.

The [session tests](../tests/test_trakt_session.py) simulate both races using
two stores in one temporary profile and fabricated responses.

## Inactive Real-Debrid session checks

A supplied cancellation probe must explicitly return `False` to continue.
The session checks device code expiry after reading the polling schedule.
Refresh checks claim ownership again after the issue clock runs. Link resolution
checks durable account ownership after the final expiry margin check, before
calling the injected provider adapter. If the grant enters the refresh window
at that check, HomeFX reports `refresh_required` and spends the choice without
sending the link. The viewer must check the account and confirm a new choice.
An account change takes precedence and leaves the replacement signed in.
These local checks cannot make network dispatch atomic with account changes.
A lost resolution response still leaves the result uncertain, and HomeFX never
retries automatically.

The inactive transport checks cancellation and elapsed time after reserving
quota, before connecting and after recording response headers. This covers
errors without a JSON body. Cancellation during a deadline reading blocks
the next connection, send or response handoff. A cancelled resolution
after dispatch stays uncertain. Only a boolean cancellation signal is accepted.
A local token cooldown still proves that no refresh was sent, even if the
reservation consumed the time budget. That distinction lets the session keep
the existing grant. A timeout after dispatch cannot provide the same assurance.

Tests use real temporary private stores and sessions with fabricated OAuth responses.
They cover polling, refusal, cancellation, replacement, stale disconnects and cleanup.
No live credentials, Real-Debrid traffic, Kodi UI or TV acceptance is involved.

## Reading download records offline

The [pagination tests](../tests/test_debrid_readiness.py) read 2,000
synthetic records in provider order through the inactive Real-Debrid
session. A duplicate ID or truncated response on page 20 fails the whole
read. An explicit retry starts at page one and takes 20 GETs of 100 records
each. A reported total of 2,001 stops the read on page one.

The [client checks](../tests/test_debrid_client.py) reject a blank download
ID or filename on any page. If a link resolution returns such a record,
its outcome is uncertain and HomeFX never repeats the request automatically.
Account checks also reject overflowing UTC offset minutes or seconds
instead of silently shifting the reported expiration.

Consistent totals, page lengths and unique IDs cannot guarantee a stable
snapshot. Records can change between requests without changing the count
or repeating an ID.

In the [account change tests](../tests/test_debrid_download_switch.py), a
second session using the same temporary profile disconnects or replaces
the account after the second GET but before its reply. The original read
discards page one, reports `session_changed` and never requests page three.
After disconnect, a new read stops before any request. A replacement login
survives even a late 401. Its next explicit read starts at page one.

The tests use synthetic HTTP responses. They never open the returned links
or establish title identity, entitlement or playback availability.

## Reopening after an interrupted refresh

The [process recovery tests](../tests/test_debrid_process_recovery.py) end a
child process while reading a simulated token response, just before saving the
rotated grant and immediately after saving it. The first two cases leave a
refresh claim in the temporary profile. Account reads report a busy refresh
until the claim expires, then require fresh authorization. Neither case repeats
the exchange. A late completion cannot replace a newly installed account.
After a completed save, the next account read uses the rotated grant directly.

The issued attempt still counts against the profile's Real-Debrid request
budget, and an existing Trakt cooldown survives independently. These tests
use in-memory HTTP responses and local SQLite. They do not establish Android
power-loss durability or live provider behavior.
