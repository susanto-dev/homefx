# Umbrella playback handoff evidence

## 1. Decision and scope

**Evaluate Umbrella first on the TV. Keep the HomeFX Play action disabled.**
A separately installed Umbrella could own source selection, playback and
resume. The first question is whether the installed version can play a known
authorized movie and episode by itself with automatic history reporting off.
That baseline needs no HomeFX adapter.

Two gaps block integration even if the baseline succeeds. HomeFX cannot yet
prove that a widget identifies the same item in Umbrella, or associate a Kodi
playback event with the specific handoff. Neither route below supplies a
verified acknowledgement for that purpose. Require an agreed external
interface and a correlation method before building an adapter. If either
is unavailable, keep browsing independent and evaluate an explicitly supplied
authorized link through the [direct path](playback-plan.md#offline-evidence-for-the-direct-path).
Never switch providers automatically.

## 2. Source snapshot and licence

On 2026-12-24 the [Omega index](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/zips/addons.xml)
and [manifest](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/addon.xml)
both identified `plugin.video.umbrella` **6.8.04**. The previous inspection
covered [6.8.00](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/e4f24004462d22757d375ebbea0bad26e9d983cc/omega/plugin.video.umbrella/addon.xml).
Recheck the installed version before relying on these observations.

- Upstream revision `d5c195e4506ca0d3ed6d47235a5039b2fbc83e89`.
- [Omega ZIP](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/zips/plugin.video.umbrella/plugin.video.umbrella-6.8.04.zip)
  measured 14,261,828 bytes. SHA-256
  `f1a599721c53d6c35c180734d5d004461979833c7f8b397e69aa617892eb1da4`.
- Compared each archive member below with the same relative path under
  `omega/plugin.video.umbrella` at that revision. The player and changelog
  matched byte for byte. The manifest, entry point, router, sources, Trakt
  module and licence matched after converting CRLF to LF. No code was
  installed, executed or imported into HomeFX. This comparison covers eight
  files and establishes neither package authenticity nor TV compatibility.

The manifest declares Python API 3.0.0, requests and optional YouTube. It
declares GPL version 3 and includes the [GPLv3 text](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/LICENSE.txt).
Keep the installation separate. Do not redistribute that source as MIT-only.
Any bundling or code reuse needs an exact-file provenance, dependency and
licence review.

## 3. Observed routing contract

The [entry point](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/umbrella.py#L7-L10)
passes Kodi's query argument to the router. These observations describe
6.8.04 internals. No supported minimal external parameter set was established.

| Feature | Observed behavior | HomeFX implication |
|---|---|---|
| Dispatch | The [router](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/router.py#L1671-L1685) handles matching playlist entries in `play_Item` before source lookup. `play_info` skips that step. [Legacy play](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/router.py#L1813-L1815) supports older stream files. | These actions have different queue semantics. Never try a second route after an uncertain first dispatch. |
| Identity | [Source selection](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/sources.py#L144-L166) treats an absent show title as a movie and can look up missing metadata using IMDb, TMDb and TVDb IDs. | [HomeFX widget IDs](../addons/plugin.video.homefx/resources/lib/trakt_widget_ui.py#L83-L93) include Trakt and sometimes TMDb. An episode's parent show TMDb ID is distinct from the episode ID. Never substitute a Trakt ID or infer missing identity from a filename. |
| Sources | [Provider and queue checks](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/sources.py#L85-L119) can return a notification when providers are missing or reuse a pre-resolved episode. | A dispatched request proves neither correct content nor playback. Check the title, year, show identity and episode numbering independently. |
| Resume | The [player](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/player.py#L312-L316) consults Kodi's resume argument and its own bookmark logic. | Let Umbrella handle the prompt. HomeFX must not issue a second seek or resume decision. |

## 4. Bounded TV experiment

Defer TV checks until the owner is ready. Start with an isolated configuration
and content the owner is authorized to access. Stop at the first unmet condition.

| Scenario | Pass condition |
|---|---|
| Installed baseline | Record Kodi, Android and Umbrella versions and package provenance. Verify the source configuration, disable autoplay and competing writers, and confirm reporting is off before playback. |
| Standalone movie and aired episode | In Umbrella alone, verify the correct title, year, show, season and episode. Confirm picture and sound, subtitles, seek, stop and return. This tests Umbrella alone. |
| Future adapter preflight | With the external contract and event correlation agreed, reject missing add-on, unsupported version, missing or conflicting IDs and unaired episodes before dispatch. |
| One explicit selection | A repeated click produces one dispatch. Confirm the expected item starts and one matching terminal event returns focus to the original widget. Ignore callbacks from older media. |
| Cancel, no source or lost acknowledgement | No second dispatch, provider fallback, inferred completion or history change. Return control to the user. |
| Resume and completion | At most one resume decision. No automatic next episode, duplicate start or remote reporting. Test history synchronization separately only after explicit approval. |

Record versions, scenario, result and failure category. Omit private titles,
links, tokens, viewing history and raw logs. No full Kodi backup is needed.

## 5. Playback ownership and security

Umbrella added a Trakt read-only setting after the previous inspection.
Its [Trakt module](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/trakt.py#L629-L631)
checks `trakt.readonly`. The [player](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/resources/lib/modules/player.py#L1080-L1101)
gates automatic Trakt reporting separately from other services. The
[changelog](https://github.com/umbrellaplug/umbrellaplug.github.io/blob/d5c195e4506ca0d3ed6d47235a5039b2fbc83e89/omega/plugin.video.umbrella/changelog.txt#L24-L25)
explicitly allows manual watched changes. Avoid manual changes and check
other services and Kodi add-ons independently. If reporting cannot be
isolated, stop before starting media.

HomeFX should only observe [correlated events](playback-events.md#input-contract)
during a future trial. Keep credentials in their owning component. Never pass
tokens or resolved links through plugin parameters. Validate and bound
metadata, then encode each field without interpolating it into Kodi commands.
Before any later synchronization test, assign exactly one owner for each of
resume, next-episode control and history updates.

## 6. Acceptance status

Source and package comparison complete for the listed files. Installed
provenance, external contract, source rights, event correlation and device
behavior remain open. No account access, playback, remote writes or new
dependency were needed for this review.
