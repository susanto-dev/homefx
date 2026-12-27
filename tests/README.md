# Find a HomeFX test by scenario

Run from the repository root after [setting up the development tools](../docs/development.md).
The tests use fabricated data and temporary profiles. For a physical device,
follow the [TV checklist](../docs/testing-on-tv.md) separately.

## Run the smallest relevant check

For example, to investigate a season jump that loses focus, start with the
individual scenario. Then run the feature with its larger workload.

```sh
python3 -m unittest discover -s tests -p 'test_development_video_unwatched.py' -k jumps_to_first_qualifying
python3 tools/run_tests.py --pattern test_development_video_unwatched.py --pattern test_unwatched_shows_benchmark.py
```

To check the shared menu or dialog code, run all Development Video scenarios.
Run the complete suite before integration.

```sh
python3 tools/run_tests.py --pattern 'test_development_video*.py'
python3 tools/run_tests.py --summary dist/tests/summary.json
```

## Preview menus and saved choices

Start in [test_adapter.py](test_adapter.py) for a single Kodi action.
If the problem appears after reopening a saved row, use
[test_preview_restart.py](test_preview_restart.py) to check historical demo
profiles and links against the current Preview ZIP in fresh processes.

| Scenario | Group for `-k` |
|---|---|
| Follow a route, open a widget or search | `DirectoryTests` |
| Check device readiness or probe storage | `DiagnosticTests` |
| Open widget, playback or Trakt setup guidance | `SetupTests` |
| Filter movies or edit a collection | `MovieTests` |
| Browse seasons or change watch progress | `EpisodeTests` |
| Select lists, reset a profile or handle conflicting edits | `ProfileTests` |

```sh
python3 -m unittest discover -s tests -p test_adapter.py -k ProfileTests
```

## TMDB artwork

For an unexpected ID, image path or HTTP response, start with the simulated
requests in [test_tmdb_artwork.py](test_tmdb_artwork.py). For behavior across
reads and refreshes, use [test_tmdb_cache.py](test_tmdb_cache.py).

| Scenario | Group for `-k` |
|---|---|
| Fill a cold cache, check expiry or keep languages separate | `RefreshTests` |
| Overlap refreshes or recover after a process exits | `LeaseTests` |
| Respect a rate limit or handle a clock rollback | `CooldownTests` |
| Cancel a request or lose authorization | `FailureTests` |
| Evict the least recently used entry or reject an unsafe database | `StorageTests` |

```sh
python3 -m unittest discover -s tests -p test_tmdb_cache.py -k StorageTests
```

## Development Video

Each filename below works with `--pattern`. Start with the feature, then
look for a test name describing the action and expected outcome.

| User scenario | Test module |
|---|---|
| Open the menu, reject malformed routes or verify a packaged install | [test_development_video.py](test_development_video.py) |
| Choose, check, replace or clear saved lists | [test_development_video_selection.py](test_development_video_selection.py) |
| Find a saved list or search inside one | [test_development_video_lists.py](test_development_video_lists.py) |
| Search across lists, filter by date or find containing lists | [test_development_video_catalogue.py](test_development_video_catalogue.py) |
| Look up a title or browse related results and seasons | [test_development_video_discovery.py](test_development_video_discovery.py) |
| Page through saved titles and discovery results | [test_development_video_paging.py](test_development_video_paging.py) |
| Compare movie progress and revisit a saved detail | [test_development_video_movies.py](test_development_video_movies.py) |
| Find paused titles and open Continue rows | [test_development_video_continue.py](test_development_video_continue.py) |
| Compare shows or follow dashboard highlights | [test_development_video_dashboard.py](test_development_video_dashboard.py) |
| Browse unwatched episodes and jump to a season | [test_development_video_unwatched.py](test_development_video_unwatched.py) |
| Reopen saved episode windows and Next rows | [test_development_video_episodes.py](test_development_video_episodes.py) |
| Search a week or browse a busy calendar day | [test_development_video_calendar.py](test_development_video_calendar.py) |
| Time one list or a whole catalogue | [test_development_video_timing.py](test_development_video_timing.py) |
| Diagnose a missing row or check a local wait | [test_development_video_help.py](test_development_video_help.py) |

## Trakt account and request scenarios

These tests use temporary profiles and simulated responses. For a failed
request, start with the group closest to the symptom.

| Scenario | Test module | Groups for `-k` |
|---|---|---|
| Device login, cancellation or clock changes | [Session](test_trakt_session.py) | `DeviceLoginTests`, `SessionClockTests` |
| Reject stale reads, refresh a token or block an unsafe write | [Session](test_trakt_session.py) | `GuardedReadTests`, `SessionRefreshTests`, `SessionMutationTests` |
| Select lists, reopen saved choices or disconnect | [Library](test_trakt_library.py) | `ListSelectionTests`, `SavedSelectionTests`, `DisconnectTests` |
| Cache metadata, compare progress or load every season | [Library](test_trakt_library.py) | `MemoryCacheTests`, `MetadataTests`, `MovieProgressTests`, `EpisodeProgressTests`, `CompleteSeriesTests` |
| Check request headers, read routes or simulated writes | [Transport](test_trakt_transport.py) | `RequestHeaderTests`, `ReadRouteTests`, `MutationTransportTests` |
| Diagnose response errors, rate limits, timeouts or connection failures | [Transport](test_trakt_transport.py) | `ResponseTests`, `RateLimitTests`, `DeadlineTests`, `ConnectionTests` |

For example, check token refresh in isolation, then run all three modules.

```sh
python3 -m unittest discover -s tests -p test_trakt_session.py -k SessionRefreshTests
python3 tools/run_tests.py --pattern test_trakt_session.py --pattern test_trakt_library.py --pattern test_trakt_transport.py
```

## Trakt preference recovery

If a saved list disappears, start with the [preference store](test_trakt_preferences.py).
For a saved row that opens the wrong content, see [widget restart scenarios](#saved-widgets-after-restart).

| Scenario | Group for `-k` |
|---|---|
| Check account identity, feed scope and list order | `SelectionTests` |
| Reject stale saves after clearing lists or reaching revision limits | `RevisionTests` |
| Upgrade a legacy database or roll back a failed migration | `MigrationTests` |
| Reject an invalid schema or corrupt rows | `IntegrityTests` |
| Detect unsafe permissions, links or replaced files | `PathSafetyTests` |
| Open the database while SQLite removes or recreates a journal | `JournalRaceTests` |

```sh
python3 -m unittest discover -s tests -p test_trakt_preferences.py -k MigrationTests
```

## Offline Real-Debrid sessions

The [session tests](test_debrid_session.py) use temporary credential stores
and simulated responses. For a refresh interrupted by process exit, use
[process recovery](test_debrid_process_recovery.py).

| Scenario | Group for `-k` |
|---|---|
| Poll a device login or replace the account during login | `DeviceLoginTests` |
| Cancel before or after credentials are saved | `LoginCancellationTests` |
| Rotate tokens or prevent a second refresh after interruption | `SessionRefreshTests` |
| Check account status or handle an HTTP 401 | `AccountReadTests` |
| Block link resolution after an account change or prevent a retry after a timeout | `ResolutionTests` |

```sh
python3 -m unittest discover -s tests -p test_debrid_session.py -k SessionRefreshTests
```

## Saved widgets after restart

[Widget restart tests](test_widget_restart.py) use the packaged Development
Video add-on. Each scenario extracts a fresh install, creates its own profile
and launches a new interpreter for each action. The simulated service runs
offline. Only the original ZIP is shared within each group.

| Scenario | Group for `-k` |
|---|---|
| Reopen catalogue, Continue, dashboard or calendar links after a change | `SavedRowTests` |
| Recover from a failed page, a wait or an interrupted refresh, or reject an old account or app identity | `RecoveryTests` |
| Disconnect, change lists or refresh while another request is still running | `OverlapTests` |

Run the overlap scenarios first, then check all three groups.

```sh
python3 -m unittest discover -s tests -p test_widget_restart.py -k OverlapTests
python3 tools/run_tests.py --pattern test_widget_restart.py
```

## Development downloads

The [download suite](test_development_download.py) builds the plain and
configured sites once per module using fabricated settings. Each group
can run on its own with `-k`.

| Scenario | Group |
|---|---|
| Reject an incomplete ZIP, altered contents or private configuration | `ArchiveTests` |
| Check links, guide labels and the build information shown on the download page | `PageTests` |
| Rebuild, compare published bytes offline or unpack a Pages artifact | `PublicationTests` |

```sh
python3 -m unittest discover -s tests -p test_development_download.py -k PageTests
python3 tools/run_tests.py --pattern test_development_download.py --slowest 5
```

## Related coverage

| Question | Discovery pattern |
|---|---|
| Does a saved row survive a restart? | `test_*restart.py` |
| Does a complete user journey work across components? | `test_*journey*.py` |
| Does navigation stay within the expected request budget? | `test_*benchmark.py` |
| How does Trakt handle account changes or failures? | `test_trakt*.py`, `test_account*.py` |
| What do the offline provider and player simulations cover? | `test_debrid*.py`, `test_playback*.py`, `test_native*.py` |
| Are previous packages retained and updates reproducible? | `test_repository.py`, `test_release*.py`, `test_reproducibility.py` |

## Keep scenarios distinct

- Put feature-specific setup beside the scenario. The shared
  `DevelopmentVideoTests` fixture supplies isolated profiles, simulated
  HTTP responses and the Kodi dialog adapter to both tests and benchmarks.
  Keep test methods in its feature subclasses so discovery runs each once.
- In the video fixture, in-memory connections reuse one default TLS context
  per scenario. The service checks certificate verification and hostname
  settings for each connection. Run `test_transport_tls.py` separately to
  exercise actual TLS handshakes over local socket pairs.
- Use named subtests when only the input varies and the expected result
  stays the same. Keep separate tests for different outcomes, such as an
  empty list and an interrupted read that must hide partial results.
- Before repeating a large workload, check whether the existing benchmark
  already captures the needed output. A small scenario can check focus
  after cancelling a season jump while a workload checks the request count
  across hundreds of episodes.
