"""Reopen local Home preferences from a trusted synthetic POSIX profile."""
from contextlib import contextmanager
from threading import Lock

from tools.skin_layout import _digest, encode_layout, restore_layout
from tools.skin_playlists import PlaylistCatalogue, PlaylistError, _identifier
from tools.skin_store import SkinStore
from tools.skin_view import _pin_label


def _choose_visible(rows, choose):
    pins = rows.settings()
    if not pins:
        return 'empty'
    marker = rows.revision
    try:
        selected = choose(pins)
    except Exception:
        selected = None
    # Freeze the reply before a profile probe can change a shared list.
    if type(selected) is list and len(selected) <= len(pins):
        selected = tuple(selected)
    # Even Back or a failed dialog can mask a profile switch or withdrawal.
    rows.settings()
    if rows.revision is not marker:
        return 'stale'
    if selected is None:
        return 'cancelled'
    if (type(selected) is not tuple or len(selected) > len(pins)
            or not all(_identifier(key) for key in selected)):
        return 'invalid'
    keep = set(selected)
    if len(keep) != len(selected) or not keep <= rows._pins.keys():
        return 'invalid'
    updated = {key: key in keep for key in rows._pins}
    if updated == rows._pins:
        return 'unchanged'
    rows._pins = updated
    rows._revision = object()
    return 'changed'


class SavedHome:
    """One synchronous editor. Reopen on conflicts, never merge stale edits.

    Supply a complete, fresh catalogue, not a filtered view or a partial
    response. Saving is explicit. Opening or refreshing removes inaccessible
    pins so a later grant does not silently pin a previously withdrawn list.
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
        # Restore preserves order and visibility. This unpublished snapshot
        # can only lose pins, including during the final two profile probes.
        # Recheck all IDs locally before deciding whether to persist pruning.
        self._rows._read(lambda source: source._checked_remaining())
        pins = self._rows._pins
        if len(pins) != len(data) or not catalogue._retains_all(pins):
            self.save()

    def __reduce__(self):
        raise TypeError('noncopyable_editor')

    @property
    def rows(self):
        return self._rows

    @contextmanager
    def _editing(self):
        """Reject simultaneous edits and invalidate an uncertain editor."""
        if not self._lock.acquire(blocking=False):
            raise PlaylistError('busy')
        try:
            if self._revision is None:
                raise PlaylistError('stale')
            yield
        except PlaylistError:
            self._revision = None
            self._rows._retire()
            raise
        finally:
            self._lock.release()

    def save(self):
        """Explicitly commit the current edits."""
        with self._editing():
            self._write(encode_layout(self._rows, self._namespace), self._rows._pins)

    def choose_visible(self, choose, *, include_counts=False):
        """Stage 'Show only selected lists' in Settings. Call save separately.

        Offer (list ID, label, currently visible) in pin order. Start a fresh
        selection and return a list or tuple of IDs. None cancels, an empty
        selection hides all and choosing every ID restores all.
        With include_counts, also pass movie and series counts keyed by ID.
        """
        if not callable(choose) or type(include_counts) is not bool:
            return 'invalid'

        def present(pins):
            options = tuple((row.id, _pin_label(row), visible) for row, visible in pins)
            if include_counts:
                return choose(options, {row.id: (row.movies, row.shows) for row, _ in pins})
            return choose(options)

        return self._select_pins(present)

    def _select_pins(self, choose):
        if not self._rows._dialog_lock.acquire(blocking=False):
            return 'busy'
        try:
            with self._editing():
                return _choose_visible(self._rows, choose)
        except PlaylistError as error:
            return 'busy' if error.args == ('busy',) else 'stale'
        finally:
            self._rows._dialog_lock.release()

    def refresh(self, catalogue):
        """Recheck a complete fixture and prune saved pins without saving edits."""
        if type(catalogue) is not PlaylistCatalogue or catalogue in self._rows._used:
            raise PlaylistError('invalid_catalogue')
        with self._editing():
            previous = self._rows._snapshot()
            if catalogue._scope != self._scope:
                raise PlaylistError('stale')

            marker = self._rows.revision
            # The namespace is shared. Compare the other layout fields
            # directly before deriving any opaque storage keys.
            before = {row.id: (row.creator, row.private) for row in previous.find()}
            fresh = catalogue.find()
            if marker is not self._rows.revision:
                raise PlaylistError('stale')

            self._rows.refresh(catalogue)
            # Saved layouts also bind public/private status. Check both
            # snapshots locally after refresh, including for hidden pins.
            matching = {row.id: row for row in fresh
                        if before.get(row.id) == (row.creator, row.private)
                        and previous._retains(row.id) and catalogue._retains(row.id)}
            self._rows._pins = {key: visible for key, visible in self._rows._pins.items() if key in matching}

            # Check the saved revision even for a metadata-only refresh.
            # Pending unpins can still correspond to saved rows, and pending
            # additions, reorders and visibility edits must stay unsaved.
            marker = self._rows.revision
            _, revision, saved = self._store.load()
            if revision != self._revision or marker is not self._rows.revision:
                raise PlaylistError('stale')
            # Match the checkpoint independently of staged edits. Only
            # this scan can stop early, once all saved keys are accounted for.
            missing = {key for key, _ in saved}
            retained = {}
            for row in matching.values():
                if not missing:
                    break
                key = _digest(self._namespace, row)
                if key in missing:
                    retained[key] = row.id
                    missing.remove(key)
            data = [pair for pair in saved if pair[0] in retained]
            pins = {retained[key]: visible for key, visible in data}
            required = self._rows._pins | pins
            if not previous._retains_all(required) or not catalogue._retains_all(required):
                raise PlaylistError('stale')
            if data != saved:
                self._write(data, required, previous)

    def _write(self, data, required, previous=None):
        marker = self._rows.revision
        catalogue = self._rows._snapshot()

        def still_current():
            # The final profile probe can pump an edit or withdraw a pin
            # without changing the account. Do not probe again here.
            return (marker is self._rows.revision and catalogue._retains_all(required)
                    and (previous is None or previous._retains_all(required)))

        version = self._store.save(self._namespace, self._revision, data, still_current)
        if not catalogue.current() or not still_current():
            raise PlaylistError('stale')
        self._revision = version
