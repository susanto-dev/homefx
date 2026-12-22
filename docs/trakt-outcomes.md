# Offline checks for Trakt write outcomes

HomeFX Development Video remains read-only. The standard Trakt assembly returns
`writes_disabled` without sending a request. The [outcome tests](../tests/test_trakt_outcomes.py)
explicitly inject the inactive mutation transport into a test session. They use
fabricated credentials kept in a temporary store outside any Kodi profile,
in-memory HTTP responses, a simulated clock and a shared request-limit database.
No account, provider connection or Kodi menu is needed.

Run from the repository root with the [development dependencies](development.md).

```sh
python3 tools/run_tests.py --pattern test_trakt_outcomes.py
```

## How to interpret a result

Each simulated action targets a single Trakt ID. The tests inspect serialized
requests, including the authorization header, owned-list path or history path
and the UTC watch time. Every subsequent read is an explicit test step. An
unexpected extra connection fails the check.

| Simulated response | Outcome | What the follow-up read establishes |
|---|---|---|
| Valid movie history counts | Confirmed | The previous view is invalid. A fresh watched snapshot shows the movie. |
| Owned-list response reports an existing movie | Already present | The movie belongs to the list. No new addition is claimed. |
| Truncated movie history response | Uncertain | A paginated watched snapshot is rejected. A complete snapshot later shows the movie watched. |
| Episode history returns HTTP 503 | Uncertain | Fresh episode progress still shows unwatched. The test never resends the play. |
| Owned-list counts claim both added and existing | Uncertain | A failed second list page leaves membership unknown. A later complete read finds the movie on page two. |
| Account replaced during a POST, followed by a late 401 | Uncertain | The old view is invalid. The new login remains usable. Its data cannot reconcile the previous account. |
| HTTP 429 with a 17-second wait | Failed, rate limit | An independent session on the profile makes no request at 16 seconds. A read succeeds at 17 seconds. |
| HTTP 420 with the same header | Failed, account limit | No timed cooldown is inferred. An explicit read can still succeed. |

A read establishes the state observed at that moment. It cannot prove which
request caused a change or how many plays a service recorded. An unchanged
view can reflect delayed processing. Preserve the uncertain outcome and avoid
automatic retries, especially for history where another POST can add another play.

## Before enabling any live action

- Review [identity and service contracts](trakt-authentication.md#explicit-actions-and-identity)
  and provider permissions. Require explicit consent for the specific title,
  account and destination. Reject liked lists and stale confirmations.
- Use the originating session and profile. Complete any credential refresh
  before confirmation and keep the [credential generation](architecture.md#explicit-action-contracts)
  with the action. After a change, reload and reconfirm. Never send an old
  account's pending action to a new account.
- Distinguish a rejected request from an uncertain one in the UI. Keep provider
  text, tokens, titles and history out of diagnostics. If the outcome is unclear,
  use a fresh read for the original account before considering any manual action.

Live responses, consent, cross-device changes and TV behavior remain unverified.
These checks add no automatic reconciliation, offline queue, scrobbling,
history removal or remote mark-unwatched action.
