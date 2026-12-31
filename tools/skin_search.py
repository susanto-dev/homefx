"""Local Search and My List navigation over one synthetic catalogue."""
from dataclasses import dataclass

from tools.skin_home import HomeRows
from tools.skin_list_preview import preview_list
from tools.skin_playlists import PlaylistError, _identifier
from tools.skin_view import PlaylistView, _plain


def open_playlist(rows, view, *, page=1):
    """Only open a still-current My List or Search result."""
    if (type(view) is not PlaylistView or view.state != 'ready'
            or type(rows) is not HomeRows or rows.revision is not view.revision
            or view.control not in (304, 305, 103, 401, 402, 403)):
        raise PlaylistError('stale')
    kind = {402: 'movie', 403: 'show'}.get(view.control, 'all')
    return preview_list(rows, view.selected_id, kind, page=page)


@dataclass(frozen=True, slots=True, repr=False)
class SearchPage:
    cards: tuple
    _revision: object
    _control: int
    _query: str
    _page: int

    def __reduce__(self):
        raise TypeError('noncopyable_search')

    def containing(self, rows, kind, title_id):
        """Recheck the exact result before listing its current playlists."""
        return tuple((row.id, _plain(row.name), _plain(row.creator),
                      'Private' if row.private else 'Public') for row in self._memberships(rows, kind, title_id))

    def _memberships(self, rows, kind, title_id):
        # A preview needs IDs only. Format labels just for a displayed
        # chooser, never the other lists containing the selected title.
        if (type(rows) is not HomeRows or rows.revision is not self._revision
                or type(kind) is not str or not _identifier(title_id)):
            raise PlaylistError('stale')
        pairs = _matches(rows, self._control, self._query, self._page)
        for item, summaries in pairs:
            if (item.kind, item.id) != (kind, title_id):
                continue
            if (kind, title_id, _plain(item.title)) not in self.cards:
                break
            return summaries
        raise PlaylistError('selection_lost')

    def preview(self, rows, kind, title_id, list_id, *, page=1):
        """Preview an explicitly selected containing list from its requested page."""
        if not _identifier(list_id) or not any(row.id == list_id for row in self._memberships(rows, kind, title_id)):
            raise PlaylistError('selection_lost')
        catalogue = rows._snapshot()
        remaining = catalogue._remaining()
        preview = preview_list(rows, list_id, _FILTERS[self._control], page=page)
        # A different row may have supplied the matching alias or determined
        # this page's ordering. Repeat the search only after a withdrawal.
        if preview.state in ('ready', 'empty') and catalogue._remaining() != remaining:
            if not any(row.id == list_id for row in self._memberships(rows, kind, title_id)):
                raise PlaylistError('selection_lost')
        return preview


_FILTERS = {103: 'all', 401: 'all', 402: 'movie', 403: 'show'}


def _matches(rows, control, query, page, *, memberships=True):
    if type(rows) is not HomeRows or type(control) is not int or control not in _FILTERS:
        raise PlaylistError('invalid_search')
    return rows._read(lambda source: source.search_titles(query, _FILTERS[control], page=page, memberships=memberships))


def title_search(rows, control, query, *, page=1):
    """Return one transient page. Discard it on navigation or any access failure."""
    pairs = _matches(rows, control, query, page)
    cards = tuple((item.kind, item.id, _plain(item.title)) for item, _ in pairs)
    return SearchPage(cards, rows.revision, control, query, page)
