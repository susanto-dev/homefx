"""Browse one explicit synthetic Trakt response within the offline Search tab."""
from tools.skin_playlists import PlaylistError
from tools.skin_search import _FILTERS
from tools.skin_unified_search import SearchResults


class SearchSession:
    """One UI interaction. Discard returned pages and details on exit or error.

    Keep references to matching immutable titles and the active filter only.
    Back restores the local search, close drops everything without a profile read.
    """

    __slots__ = ('_local', '_matches', '_visible', '_control', '_page', '_busy')

    def __init__(self, local):
        if type(local) is not SearchResults or local.source != 'local':
            raise PlaylistError('invalid_search')
        self._local = local._origin
        self._matches = None
        self._visible = ()
        self._control = None
        self._busy = False
        self._page = 1

    def __reduce__(self):
        raise TypeError('noncopyable_search')

    def close(self):
        self._local = self._matches = None
        self._visible = ()

    def back(self, rows):
        """Cancel or leave Trakt. Recheck the original local page for withdrawals."""
        local = self._local
        self.close()
        if local is None:
            raise PlaylistError('stale')
        return local.read(rows)

    def search_trakt(self, rows, fixture):
        """Only this action can read a fixture. None cancels the request."""
        local = self._local
        if local is None or self._matches is not None:
            raise PlaylistError('invalid_search')
        if fixture is None:
            return self.back(rows)
        return self._move(rows, local.control, 1, fixture=fixture)

    def _move(self, rows, control, page, *, fixture=None):
        local = self._local
        if self._busy or local is None or fixture is None and self._matches is None:
            raise PlaylistError('invalid_search')
        # Profile probes may pump another input event. Never reopen a closed
        # session or let a nested Next race the pending page.
        self._busy = True
        try:
            if fixture is not None:
                matches = local.lookup(rows, fixture, browse=True)
            else:
                local.check(rows)
                rows._read(lambda source: source._checked_remaining())
                matches = self._matches
            if self._local is None:
                raise PlaylistError('stale')
            self._matches = matches
            if control != self._control:
                kind = _FILTERS[control]
                self._visible = (matches if kind == 'all' else
                                 tuple(item for item in matches if item.kind == kind))
            self._control, self._page = control, page
            items = self._visible[(page - 1) * 20:page * 20]
            return local.trakt_result(control, page, items)
        except PlaylistError:
            self.close()
            raise
        finally:
            self._busy = False

    def change_filter(self, rows, control):
        """A different filter starts at page one. Reselecting keeps the current page."""
        if type(control) is not int or control not in (401, 402, 403):
            raise PlaylistError('invalid_search')
        same_kind = _FILTERS[control] == _FILTERS.get(self._control)
        return self._move(rows, control, self._page if same_kind else 1)

    def next_page(self, rows):
        page = self._page + 1 if self._page * 20 < len(self._visible) else self._page
        return self._move(rows, self._control, page)

    def previous_page(self, rows):
        return self._move(rows, self._control, max(1, self._page - 1))
