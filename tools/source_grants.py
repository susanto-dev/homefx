"""Retain only this synthetic menu's mutable source grants until dispatch."""
from tools.direct_selection import _title
from tools.personal_sources import _grant, _group
from resources.lib.playback_events import _integer


class SourceGrants:
    """One synchronous SourceDiscovery pass. Poll current() in its cancellation guard.

    The discovery menu detaches its candidates. Keep the original observations
    separately so a later fixture callback cannot silently withdraw a grant
    or change which source a selection denotes. Discard after this choice.
    """

    def __init__(self, title, generation):
        self._title = _title(title)
        if self._title is None or not _integer(generation, 1):
            raise ValueError('invalid_source_grants')
        self._original = title
        self._generation = generation
        self._used = set()
        self._observations = {}
        self._stale = False

    def __reduce__(self):
        raise TypeError('noncopyable_source_grants')

    def wrap(self, origin, reader):
        """Return a reader for one group. Errors cannot establish absence."""
        if type(origin) is not str or origin not in ('local', 'supplied', 'cloud', 'external'):
            raise ValueError('invalid_source_group')

        def read(title):
            if origin in self._used or _title(title) != self._title or not self.current():
                self._stale = True
                return None
            self._used.add(origin)
            try:
                rows = reader(title)
                choices = _group(origin, rows, self._title, self._generation)
            except Exception:
                # Failed and malformed groups remain unknown. Other valid
                # sources may still be presented; never retry this reader.
                return None
            self._observations[origin] = rows, tuple(fixture for _, _, fixture in choices)
            return rows

        return read

    def local_candidates(self):
        """Project the validated local group in the menu's first-seen order."""
        if 'local' not in self._observations or not self.current():
            return None
        _, fixtures = self._observations['local']
        return [dict(identity=self._title.copy(), fixture=fixture, authorized=True)
                for fixture in dict.fromkeys(fixtures)]

    def current(self):
        """Revalidate all successful observations, including known empty groups."""
        if self._stale:
            return False
        try:
            if _title(self._original) != self._title:
                raise ValueError
            for rows, fixtures in self._observations.values():
                # Readers returned exact lists or tuples. Keep checking every
                # grant, including order and empty groups. An unchanged exact
                # string on the same route needs no second path or URL parse.
                if len(rows) != len(fixtures):
                    raise ValueError
                snapshot = tuple(rows)
                if len(snapshot) != len(fixtures):
                    raise ValueError
                for row, fixture in zip(snapshot, fixtures):
                    if _grant(row, self._title, self._generation)['fixture'] != fixture:
                        raise ValueError
        except ValueError:
            self._stale = True
        return not self._stale


class FixtureRecorder:
    """Only fabricated paths reach this sink. No player or file access."""

    def __init__(self):
        self.items = []
        self.visibility = []
        self.confirm = None
        self.current_handle = None

    def play(self, *, item):
        # One last selection check after the native generation probes. An
        # interrupted call is uncertain and must not be replayed.
        current = self.current_handle
        handle = current() if current is not None else None
        if self.confirm is None or not self.confirm():
            raise ValueError('selection_lost')
        if current is None:
            self.items.append(item)
            return
        # A view or rights probe can deliver a terminal event. Only the
        # in-memory append shares the capture lock, never a probe or dialog.
        if handle is None or current() is not handle or not handle._record_fixture(self.items, item):
            raise ValueError('selection_lost')

    def getPlayingFile(self):
        return self.items[-1] if self.items else ''
