# HomeFX

A personal Kodi video add-on project targeting Kodi 21.2, with configurable
home-screen widgets and standard folder browsing. The Python target follows the
official Kodi 21.2 Android build (Python 3.11); development checks also cover 3.12.

## Install on Android or Google TV

Start with the [step-by-step installation and first-use guide](docs/install.md),
or use the [phone-friendly guide on GitHub Pages](https://susanto-dev.github.io/homefx/install.html).
Keep your existing skin. Choose the add-on that matches your goal on the
[HomeFX download page](https://susanto-dev.github.io/homefx/).

- **Try demo lists without an account.** Install the repository ZIP, then
  **HomeFX Preview** from **Install from repository**. Kodi manages Preview updates.
- **Browse your Trakt lists as an invited tester.** Install the checksum-named
  [HomeFX Development Video](docs/development-video.md) ZIP from the main source.
  It has a separate profile and requires manual updates. Already connected?
  Keep your login and [assign a saved list to a skin row](docs/widgets.md).
  On your phone, open the [TV widget guide](https://susanto-dev.github.io/homefx/widgets.html).
- **Run account diagnostics only.** The [Development Test program](docs/development-device-test.md)
  lives under **advanced/**. Neither video add-on requires it.

HomeFX offers metadata and widgets. Playback, Real-Debrid, scrobbling and remote
list or history writes remain disabled.

## Preview releases and device evidence

The [release records](docs/releases.md) track package and publication checks.
The [TV checklist](docs/testing-on-tv.md) covers the separate device checks.

- Preview's synthetic storage test passed on the reported TV after the 0.17.4 update.
- Development Video saved a real list and displayed more than 100 movies.
  Skin-row navigation, season browsing, restart persistence in that video profile
  and loading times still need device checks.
- The separate diagnostics program passed storage, authorization, refresh,
  restart, cancellation, local disconnect and offline recovery checks. These
  results apply only to its profile.

## What HomeFX Preview does

The preview supplies four selectable demo lists, a series episode browser,
continue-watching, next aired unwatched episodes, and a seven-day upcoming view.
Widget sources groups the content folders for skin configuration. List context menus
filter all, unwatched, released unwatched or upcoming titles. Series context menus
open season folders with watched and aired-unwatched counts. Upcoming saved movies
have their own folder; release dates do not establish playable availability.
Movie context menus offer related demo movies, editable title search, and add/remove
actions for My movie list—including upcoming movies. Episode menus offer all
episodes or aired unwatched episodes in narrative order. Watch-state
changes are local demonstration overrides, never Trakt updates. A separate episode
context action previews the next-episode choice without starting media.

Movies/episodes open an explanatory dialog when selected. Shows open their episodes.
**Device readiness** shows local capabilities and the installed repository version.
**Test private storage** uses temporary synthetic data after confirmation.
The [storage boundaries](docs/storage-boundaries.md) describe what stays local.
Passing a storage test does not enable a live account. Preview's connection and
playback setup menus provide information only.

Original geometric placeholder artwork is included; no third-party skin or artwork
is bundled. The current skin stays installed separately.

## Build and try

```sh
python3 -m pip install --require-hashes -r tools/build-requirements.txt
python3 -m unittest discover -s tests -v
python3 tools/package.py
```

The ZIP and SHA-256 sidecar appear in `dist/`.
Use the [install guide](docs/install.md) for repository-first setup. Installing
a local video ZIP alone does not configure repository updates. Automatic updates
still need a TV check.

## Development

- [Contributing and review](CONTRIBUTING.md)
- [Development](docs/development.md) and [testing](docs/testing.md)
- [Account setup and activation gates](docs/account-setup.md)
- [Trakt authentication contracts](docs/trakt-authentication.md)
- [Real-Debrid and playback plan](docs/playback-plan.md)
- [Architecture](docs/architecture.md), [decisions](docs/decisions.md), [backlog](docs/backlog.md)
- [Security reporting](SECURITY.md) and [weekly scanning / manual triage](docs/security.md)
- [Packaging and preview releases](docs/releases.md)

Original code currently carries the existing MIT licence. The owner's final licence
preference remains pending. No third-party code reuse is authorized by that licence.
NBA and a separate Android application are outside scope.
