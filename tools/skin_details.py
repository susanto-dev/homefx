"""Synthetic Home detail selection. No title text or catalogue stored on the handle."""
from dataclasses import dataclass

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, _identifier
from tools.skin_unified_search import SearchDetails, _Origin
from tools.skin_view import HomeWindow, VisibleRow, _home_window


def _standalone_local(selection):
    return (type(selection) is SearchDetails and type(selection._origin) is _Origin
            and selection._origin.session is None and not selection._origin.trakt_page)


def _poll_card(rows, selection):
    """Recheck an already resolved card between episode, source and player callbacks."""
    if not _standalone_local(selection):
        return selection.card(rows)
    # Even a standalone local result is fixed after the initial full lookup:
    # the same catalogue can only lose lists. Check both profile probes and
    # the active page again, rejecting any withdrawal that could move aliases.
    selection._origin.check(rows, selection)
    remaining = rows._read(lambda source: source._checked_remaining())
    selection._origin.check(rows, selection)
    if remaining != selection._remaining:
        raise PlaylistError('selection_lost')
    return selection._kind, selection._title_id, selection._label


def _only_index(indices):
    matches = tuple(indices)
    if len(matches) != 1:
        raise PlaylistError('selection_lost')
    return matches[0]


@dataclass(frozen=True, slots=True, repr=False)
class CardDetails:
    """Ephemeral focus coordinates. Resolve against the original view before every use."""
    _revision: object
    _control: int
    _first: int
    _count: int
    _row_id: int
    _kind: str
    _title_id: int
    _page: int = 1

    def __reduce__(self):
        raise TypeError('noncopyable_details')

    def return_focus(self, rows):
        """Return the fresh window and zero-based row and card indices, or fail closed."""
        focus, _ = self._resolve(rows)
        return focus

    def _resolve(self, rows, *, include_info=False, focused=False):
        if (type(rows) is not HomeRows or rows.revision is not self._revision
                or not _identifier(self._row_id) or not _identifier(self._title_id)
                or type(self._kind) is not str or self._kind not in ('movie', 'show')):
            raise PlaylistError('selection_lost')
        selected = (self._row_id, self._kind, self._title_id) if include_info else None
        window, info = _home_window(rows, self._control, first=self._first, count=self._count,
                                    page=self._page, selected=selected,
                                    only_row=self._row_id if focused else None)
        if window.state != 'ready' or window.revision is not self._revision:
            raise PlaylistError('selection_lost')
        row = _only_index(i for i, item in enumerate(window.rows) if item.list_id == self._row_id)
        card = _only_index(i for i, (kind, key, _) in enumerate(window.rows[row].cards)
                           if (kind, key) == (self._kind, self._title_id))
        return (window, row, card), info

    def card(self, rows):
        """Return only the current sanitized (kind, ID, title) tuple."""
        (window, row, card), _ = self._resolve(rows, include_info=True, focused=True)
        return window.rows[row].cards[card]


def _valid_row(row):
    # In particular, True compares equal to integer ID 1 in a tuple.
    return (type(row) is VisibleRow and _identifier(row.list_id) and type(row.heading) is str
            and type(row.cards) is tuple and len(row.cards) <= 20
            and all(type(card) is tuple and len(card) == 3 and type(card[0]) is str
                    and _identifier(card[1]) and type(card[2]) is str for card in row.cards))


def open_details(rows, window, row_id, kind, title_id):
    """Accept only a card that was visible on this exact Home screen."""
    if (type(window) is not HomeWindow or type(window.state) is not str or window.state != 'ready'
            or window.next_id is not None and not _identifier(window.next_id)
            or type(window.rows) is not tuple or not 1 <= len(window.rows) <= 4
            or not all(_valid_row(row) for row in window.rows)):
        raise PlaylistError('selection_lost')
    details = CardDetails(window.revision, window.control, window.rows[0].list_id,
                          len(window.rows), row_id, kind, title_id, window.page)
    current, _, _ = details.return_focus(rows)
    if current != window:
        raise PlaylistError('selection_lost')
    return details
