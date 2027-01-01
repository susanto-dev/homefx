"""Explicit embedded streams for fabricated local recordings only."""
from dataclasses import dataclass

from tools.direct_selection import _title
from tools.native_playback import _check_fixture
from tools.native_tracks import _snapshot
from tools.skin_playlists import PlaylistError


@dataclass(frozen=True, slots=True, repr=False)
class LocalTracks:
    """One movie or episode identity, exact rehearsal path and ordered streams."""
    identity: dict
    fixture: str
    streams: list | tuple


def _key(title, fixture):
    return frozenset(title.items()), fixture


def _same_streams(values, snapshot):
    # _snapshot returns an exact tuple of exact strings. Only that object
    # can skip validation. A list must be sampled again after every probe.
    try:
        return values is snapshot or _snapshot(values) == snapshot
    except ValueError:
        return False


class TrackCatalogue:
    """Index the original pairs once. Editing a fixture cannot retarget its tracks."""

    def __init__(self, fixtures):
        if type(fixtures) is not tuple:
            raise PlaylistError('invalid_track_fixtures')
        self._entries = {}
        self._episode_ids = {}
        for entry in fixtures:
            if type(entry) is not LocalTracks:
                raise PlaylistError('invalid_track_fixture')
            title = _title(entry.identity)
            _check_fixture(entry.fixture)
            if title is None or _key(title, entry.fixture) in self._entries:
                raise PlaylistError('invalid_track_fixture')
            self._entries[_key(title, entry.fixture)] = entry, _snapshot(entry.streams)

    def streams(self, title, fixture, *, episode_id):
        key = _key(title, fixture)
        pair = self._entries.get(key)
        if pair is None:
            return ()
        # LocalTracks supplies coordinates but no episode ID. Bind each
        # configured pair on its first accepted dispatch, never on a miss.
        if episode_id is not None and self._episode_ids.setdefault(key, episode_id) != episode_id:
            return ()
        return pair[1]

    def current(self, title, fixture, streams):
        pair = self._entries.get(_key(title, fixture))
        if pair is None:
            return False
        entry, original = pair
        return (streams is original and _title(entry.identity) == title
                and entry.fixture == fixture and _same_streams(entry.streams, original))
