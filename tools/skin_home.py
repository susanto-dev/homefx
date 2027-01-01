"""Single-view, memory-only HomeFX row preferences for the offline skin prototype."""
from threading import Lock
from weakref import WeakSet

from tools.skin_playlists import PlaylistCatalogue, PlaylistError, _identifier


class HomeRows:
    """Retain only ordered list IDs and visibility across one account generation.

    One UI thread owns edits. Read the catalogue again for every presentation
    and open. Returned labels are snapshots, never authority to open a row.
    """

    def __init__(self, catalogue):
        if type(catalogue) is not PlaylistCatalogue:
            raise PlaylistError('invalid_catalogue')
        self._catalogue = catalogue
        self._pins = {}
        self._revision = object()
        self._dialog_lock = Lock()
        self._used = WeakSet([catalogue])
        self._refreshing = False

    def __reduce__(self):
        # A shallow copy would retain a superseded catalogue after refresh.
        raise TypeError('noncopyable_home_rows')

    @property
    def revision(self):
        """Local edit marker only. Always recheck access before displaying rows."""
        return self._revision

    def _retire(self):
        self._catalogue = None
        self._pins.clear()
        self._revision = object()

    def _snapshot(self):
        if self._catalogue is None or self._refreshing:
            raise PlaylistError('unavailable')
        return self._catalogue

    def refresh(self, catalogue):
        """Replace this view with a fresh same-profile fixture, never saved labels.

        A changed creator requires a new pin, even for the same public ID.
        Losing the account or a trusted snapshot retires the view. Start a
        new HomeRows in that case rather than falling back to the old data.
        """
        old = self._snapshot()
        if type(catalogue) is not PlaylistCatalogue or catalogue in self._used:
            raise PlaylistError('invalid_catalogue')
        self._refreshing = True
        try:
            if catalogue._scope != old._scope:
                raise PlaylistError('stale')
            # Only configured pins can survive. Include hidden rows and
            # run both profile guards even when no pins remain.
            fresh = catalogue._pin_headers(self._pins, None)
            # Verify the old grant last, including withdrawals pumped by
            # the new catalogue probe. A new snapshot cannot undo a revoke.
            if fresh:
                previous = old._pin_headers(fresh, None)
                self._pins = {key: self._pins[key] for key, row in previous.items()
                              if row.creator == fresh[key].creator}
            else:
                old._checked_remaining()
                self._pins = {}
            # The old probe can also revoke a fresh pin. Prune it now,
            # without another callback, and reject an expired snapshot.
            if not catalogue._retains_all(self._pins):
                self._pins = {key: visible for key, visible in self._pins.items()
                              if catalogue._retains(key)}
                if not catalogue._retains_all(self._pins):
                    raise PlaylistError('stale')
            self._catalogue = catalogue
            self._used.add(catalogue)
            self._revision = object()
        except PlaylistError:
            self._retire()
            raise
        finally:
            self._refreshing = False

    def _read(self, project):
        source = self._snapshot()
        revision = self._revision
        try:
            rows = project(source)
        except PlaylistError as error:
            if error.args == ('stale',) and source is self._catalogue:
                self._retire()
            raise
        if revision is not self._revision:
            raise PlaylistError('stale')
        return rows

    def playlists(self, query='', *, visibility='all'):
        """My List and Search can distinguish public and private lists from ownership."""
        if type(visibility) is not str or visibility not in ('all', 'public', 'private'):
            raise PlaylistError('invalid_visibility')
        rows = self._read(lambda source: source.find(query))
        return tuple(row for row in rows
                     if visibility == 'all' or row.private == (visibility == 'private'))

    def _ordered(self, candidate=None):
        available = self._read(lambda source: source._pin_headers(self._pins, candidate))
        if not self._pins.keys() <= available.keys():
            self._pins = {key: visible for key, visible in self._pins.items() if key in available}
            self._revision = object()
        return available

    def pin(self, list_id):
        """Idempotent. Re-pinning a hidden row restores its place."""
        if not _identifier(list_id) or list_id not in self._ordered(list_id):
            raise PlaylistError('unavailable')
        if not self._pins.get(list_id):
            self._pins[list_id] = True
            self._revision = object()

    def _require_pin(self, list_id):
        self._ordered()
        if not _identifier(list_id) or list_id not in self._pins:
            raise PlaylistError('unavailable')

    def move(self, list_id, position):
        """Zero-based position in Settings, including hidden pins."""
        self._require_pin(list_id)
        if type(position) is not int or not 0 <= position < len(self._pins):
            raise PlaylistError('invalid_position')
        keys = list(self._pins)
        if keys[position] == list_id:
            return
        keys.remove(list_id)
        keys.insert(position, list_id)
        self._pins = {key: self._pins[key] for key in keys}
        self._revision = object()

    def hide(self, list_id):
        self._require_pin(list_id)
        if self._pins[list_id]:
            self._pins[list_id] = False
            self._revision = object()

    def unpin(self, list_id):
        self._require_pin(list_id)
        del self._pins[list_id]
        self._revision = object()

    def settings(self):
        available = self._ordered()
        return tuple((available[key], visible) for key, visible in self._pins.items())

    def home(self, kind='all'):
        """List headers only. Read cards when their row is opened."""
        if type(kind) is not str or kind not in ('all', 'movie', 'show'):
            raise PlaylistError('invalid_filter')
        return self._window_headers(kind, None, None)

    def _window_headers(self, kind, first, limit):
        headers, missing = self._read(lambda source: source._home_headers(self._pins, kind, first, limit))
        if missing:
            for key in missing:
                del self._pins[key]
            self._revision = object()
        return headers

    def open_row(self, list_id, kind='all', *, page=1):
        # Check visibility locally. The guarded page read already looks up
        # this exact ID and can retire it without scanning every header.
        if not _identifier(list_id) or not self._pins.get(list_id):
            self._ordered()  # Still observe withdrawals on a stale selection.
            raise PlaylistError('unavailable')
        items = self._read(lambda source: source.preview(list_id, kind, page=page))
        if items is None:
            del self._pins[list_id]
            self._revision = object()
            raise PlaylistError('unavailable')
        return items
