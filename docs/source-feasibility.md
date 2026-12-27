# CocoScrapers feasibility for native playback

**Decision on 2026-12-27 — defer adoption of 1.0.45.** The declared Python
requirement fits Kodi 21.2. The review could not establish a supported way to
verify the exact title, restrict discovery to authorized sources or cancel an
individual search. Keep CocoScrapers out of the HomeFX dependency list.

Continue [native playback work](playback-plan.md#implementation-batches)
with controlled local media. For a future Real-Debrid trial, require an
explicitly supplied, authorized host link and separate confirmation of the
intended movie or episode. Keep playback disabled until device review.

## What was checked

The [CocoJoe2411 index](https://github.com/CocoJoe2411/repository.cocoscrapers/blob/46166a791cc9a792ceb678ab0e1960a43af7525f/zips/addons.xml)
lists module 1.0.32, but its repository entry points to a different account
for updates. The [referenced feed](https://github.com/not-coco-joe/repository.cocoscrapers/blob/420ced4d2a11789e7821d2006eb67013d89a9417/zips/addons.xml)
and [module manifest](https://github.com/not-coco-joe/repository.cocoscrapers/blob/420ced4d2a11789e7821d2006eb67013d89a9417/zips/script.module.cocoscrapers/addon.xml)
agree on `script.module.cocoscrapers` 1.0.45. This explains the version
choice. Publisher ownership and the provenance of an installed copy remain
unverified.

- Reviewed [the ZIP](https://github.com/not-coco-joe/repository.cocoscrapers/blob/420ced4d2a11789e7821d2006eb67013d89a9417/zips/script.module.cocoscrapers/script.module.cocoscrapers-1.0.45.zip)
  at revision `420ced4d2a11789e7821d2006eb67013d89a9417` in memory.
  It contained 98 entries and measured 367,569 bytes. SHA-256
  `45abbf2134b7c7f545cc9d9a1e378a64d51764aba5fe0a3e4cb1e58573b87521`.
- The packaged manifest and [changelog](https://github.com/not-coco-joe/repository.cocoscrapers/blob/420ced4d2a11789e7821d2006eb67013d89a9417/zips/script.module.cocoscrapers/changelog.txt)
  matched their repository copies after CRLF normalization. Only metadata
  and selected Python syntax were inspected. No installation, import,
  provider query, account access or playback occurred.

## Findings and conditions for reconsideration

| Area | Evidence | Needed before adoption |
|---|---|---|
| Kodi | The manifest requires `xbmc.python` 3.0.0 and `script.module.requests` without a version. [Kodi 21.2](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/addons/xbmc.python/addon.xml) advertises 3.0.1 with 3.0.0 compatibility. The module also declares an executable and a startup service. | Verify dependencies and startup behavior on an isolated target profile before trusting a separately installed module. |
| Interface | In the ZIP, `lib/cocoscrapers/__init__.py` exposes provider enumeration. Under `lib/cocoscrapers/sources_cocoscrapers/`, all 26 inspected `sources` methods take `self`, `data` and `hostDict`. No explicit per-request cancellation argument was present. | Obtain a supported input and result schema with version checks, bounded work and cancellation semantics. Prove that late results after cancellation or an account switch cannot trigger resolution. |
| Identity | The changelog describes episode air-date matching and a later date-validation fix. No verified result contract binds a match to HomeFX's selected title. | Reject ambiguous remakes, conflicting show IDs and wrong episodes. Test movie year, parent show identity, season and episode against fabricated results. Never infer a match from a filename alone. |
| Licence and rights | The manifest declares GPLv3 and disclaims ownership of content. No standalone licence file was identified in the ZIP. Neither a disclaimer nor a resolver subscription establishes permission to access media. | Confirm package origin, third-party notices and licence obligations before reuse or distribution. Establish permitted provider access under each service's terms and restrict searches to authorized sources before sending any query. |

If any condition remains open, leave discovery unavailable. A failed search
or uncertain resolution must return control to the user without dispatching
through Umbrella or another provider.
