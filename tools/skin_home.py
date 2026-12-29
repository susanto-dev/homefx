"""Single-view, memory-only HomeFX row preferences for the offline skin prototype."""
from tools.skin_playlists import PlaylistCatalogue, PlaylistError, _identifier


class HomeRows:
    """Retain only ordered list IDs and visibility for this catalogue's lifetime.

    One UI thread owns edits. Read the catalogue again for every presentation
    and open. Returned labels are snapshots, never authority to open a row.
    """

    def __init__(self, catalogue):
        if type(catalogue) is not PlaylistCatalogue:
            raise PlaylistError('invalid_catalogue')
        self._catalogue = catalogue
        self._pins = {}

    def _available(self, query=''):
        try:
            return self._catalogue.find(query)
        except PlaylistError:
            if not self._catalogue.current():
                self._pins.clear()
            raise

    def playlists(self, query='', *, visibility='all'):
        """My List and Search can distinguish public and private lists from ownership."""
        if type(visibility) is not str or visibility not in ('all', 'public', 'private'):
            raise PlaylistError('invalid_visibility')
        return tuple(row for row in self._available(query)
                     if visibility == 'all' or row.private == (visibility == 'private'))

    def _ordered(self):
        available = {row.id: row for row in self._available()}
        self._pins = {key: visible for key, visible in self._pins.items() if key in available}
        return available

    def pin(self, list_id):
        """Idempotent. Re-pinning a hidden row restores its place."""
        if not _identifier(list_id) or list_id not in self._ordered():
            raise PlaylistError('unavailable')
        self._pins[list_id] = True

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
        keys.remove(list_id)
        keys.insert(position, list_id)
        self._pins = {key: self._pins[key] for key in keys}

    def hide(self, list_id):
        self._require_pin(list_id)
        self._pins[list_id] = False

    def unpin(self, list_id):
        self._require_pin(list_id)
        del self._pins[list_id]

    def settings(self):
        available = self._ordered()
        return tuple((available[key], visible) for key, visible in self._pins.items())

    def home(self, kind='all'):
        """List headers only. Read cards when their row is opened."""
        if type(kind) is not str or kind not in ('all', 'movie', 'show'):
            raise PlaylistError('invalid_filter')
        return tuple(row for row, visible in self.settings() if visible and (
            (kind != 'movie' and row.shows) or (kind != 'show' and row.movies)))

    def open_row(self, list_id, kind='all', *, page=1):
        self._require_pin(list_id)
        if not self._pins[list_id]:
            raise PlaylistError('unavailable')
        items = self._catalogue.preview(list_id, kind, page=page)
        if items is None:
            raise PlaylistError('unavailable')
        return items
