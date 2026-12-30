"""Reopen local Home preferences from a trusted synthetic POSIX profile."""
from threading import Lock

from tools.skin_layout import encode_layout, restore_layout
from tools.skin_playlists import PlaylistCatalogue, PlaylistError
from tools.skin_store import SkinStore


class SavedHome:
    """One synchronous editor. Reopen on conflicts, never merge stale edits.

    Supply a complete, fresh catalogue, not a filtered view or a partial
    response. Saving is explicit. Opening removes inaccessible pins so a
    later grant does not silently pin a previously withdrawn list.
    """

    def __init__(self, profile, catalogue):
        if type(catalogue) is not PlaylistCatalogue or not catalogue.current():
            raise PlaylistError('stale')
        self._lock = Lock()
        self._initial = catalogue
        self._scope = catalogue._scope

        def current():
            active = self._initial if self._initial is not None else self._rows._snapshot()
            return self._scope if active.belongs_to(*self._scope) else None

        self._store = SkinStore(profile, current)
        self._namespace, self._revision, data = self._store.load()
        self._rows = restore_layout(catalogue, self._namespace, data)
        self._initial = None
        if encode_layout(self._rows, self._namespace) != data:
            self.save()

    def __reduce__(self):
        raise TypeError('noncopyable_editor')

    @property
    def rows(self):
        return self._rows

    def save(self):
        """Reject simultaneous edits and invalidate an uncertain editor."""
        if not self._lock.acquire(blocking=False):
            raise PlaylistError('busy')
        try:
            if self._revision is None:
                raise PlaylistError('stale')
            data = encode_layout(self._rows, self._namespace)
            marker = self._rows.revision
            catalogue = self._rows._snapshot()

            def still_current():
                # The final profile probe can pump an edit or withdraw a pin
                # without changing the account. Do not probe again here.
                return marker is self._rows.revision and catalogue._retains_all(self._rows._pins)

            version = self._store.save(self._namespace, self._revision, data, still_current)
            if encode_layout(self._rows, self._namespace) != data or marker is not self._rows.revision:
                raise PlaylistError('stale')
            self._revision = version
        except PlaylistError:
            self._revision = None
            self._rows._retire()
            raise
        finally:
            self._lock.release()
