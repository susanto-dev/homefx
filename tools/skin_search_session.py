"""Browse one explicit synthetic Trakt response within the offline Search tab."""
from weakref import ref

from tools.skin_playlists import PlaylistError
from tools.skin_search import _FILTERS
from tools.skin_unified_search import SearchResults


def _focused_page(items, card):
    """Locate an existing title by media type and ID, never by display text."""
    kind, title_id = card[:2]
    for position, item in enumerate(items):
        if item.kind == kind and item.id == title_id:
            return position // 20 + 1
    raise PlaylistError('selection_lost')


class SearchSession:
    """One UI interaction. Discard returned pages and details on exit or error.

    Hold this session while displaying its results. A new page retires old
    cards and details. A new selection retires the previous return target.
    Back restores the local search, close drops everything without a profile read.
    """

    __slots__ = ('_local', '_matches', '_visible', '_control', '_page', '_busy',
                 '_current', '_selected', '_response_labels', '__weakref__')

    def __init__(self, local):
        if type(local) is not SearchResults or local.source != 'local':
            raise PlaylistError('invalid_search')
        self._local = local._origin
        self._matches = self._current = self._selected = self._response_labels = None
        self._visible = ()
        self._control = None
        self._busy = False
        self._page = 1

    def __reduce__(self):
        raise TypeError('noncopyable_search')

    def close(self):
        self._local = self._matches = self._current = self._selected = self._response_labels = None
        self._visible = ()

    def _back_from_page(self, rows):
        return self.back(rows)

    def _read_local(self, rows):
        return self._local.read(rows)

    def back(self, rows):
        """Cancel or leave Trakt. Recheck the original local page for withdrawals."""
        if self._busy or self._local is None:
            self.close()
            raise PlaylistError('stale')
        self._busy = True
        try:
            result = self._read_local(rows)
            if self._local is None:
                raise PlaylistError('stale')
            return result
        finally:
            self.close()
            self._busy = False

    def search_trakt(self, rows, fixture):
        """Only this action can read a fixture. None cancels the request."""
        local = self._local
        if local is None or self._matches is not None:
            raise PlaylistError('invalid_search')
        if fixture is None:
            return self.back(rows)
        return self._move(rows, local.control, 1, fixture=fixture)

    def _move(self, rows, control, page, focus=None, *, fixture=None):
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
            if control == self._control and page == self._page:
                return self._current.display()
            self._matches = matches
            if control != self._control:
                kind = _FILTERS[control]
                self._visible = (matches if kind == 'all' else
                                 tuple(item for item in matches if item.kind == kind))
            if focus is not None:
                page = _focused_page(self._visible, focus)
            self._control, self._page = control, page
            items = self._visible[(page - 1) * 20:page * 20]
            result = local.trakt_result(control, page, items, session=ref(self))
            self._current = result._origin
            # One immutable response page only. Keep raw strings separately
            # so even a change with identical escaped text invalidates reuse.
            self._response_labels = tuple((item.title, card) for item, card in zip(items, result.cards))
            self._selected = None
            return result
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

    def jump(self, rows, page):
        """Recheck the profile and display a page of the existing response."""
        if type(page) is not int or not 1 <= page <= 100:
            raise PlaylistError('invalid_search')
        if (page - 1) * 20 >= len(self._visible):
            page = self._page
        return self._move(rows, self._control, page)

    def next_page(self, rows):
        page = self._page + 1 if self._page * 20 < len(self._visible) else self._page
        return self._move(rows, self._control, page)

    def previous_page(self, rows):
        return self._move(rows, self._control, max(1, self._page - 1))
