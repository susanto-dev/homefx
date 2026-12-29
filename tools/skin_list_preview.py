"""Offline preview of an accessible My List or local playlist search result."""
from dataclasses import dataclass

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, _identifier
from tools.skin_view import _plain


@dataclass(frozen=True, slots=True, repr=False)
class ListPreview:
    state: str
    header: str = ''
    cards: tuple = ()
    _revision: object = None
    _list_id: int | None = None
    _kind: str = 'all'
    _page: int = 1

    def pin(self, rows):
        """Apply an explicit local edit to the exact list and view just inspected."""
        if (type(rows) is not HomeRows or rows.revision is not self._revision
                or self.state not in ('ready', 'empty')):
            raise PlaylistError('stale')
        if preview_list(rows, self._list_id, self._kind, page=self._page) != self:
            raise PlaylistError('unavailable')
        # HomeRows rechecks access and revision inside the pin lookup as well.
        rows.pin(self._list_id)


def preview_list(rows, list_id, kind='all', *, page=1):
    """Filter before paging without changing pins, including hidden rows.

    A local selection can preview an owned private list. Public references
    must still use preview_reference, which separately validates the creator.
    """
    if (type(rows) is not HomeRows or not _identifier(list_id)
            or type(kind) is not str or kind not in ('all', 'movie', 'show')
            or type(page) is not int or not 1 <= page <= 100):
        return ListPreview('invalid')
    revision = rows.revision
    try:
        items = rows._read(lambda source: source.preview(list_id, kind, page=page))
        if items is None:
            return ListPreview('unavailable')
        cards = tuple((item.kind, item.id, _plain(item.title)) for item in items)
        # Recheck visibility after preparing the cards. Even the heading must
        # disappear if this row was withdrawn during the page read.
        row = rows._read(lambda source: source.get(list_id))
    except PlaylistError:
        return ListPreview('unavailable')
    if row is None or rows.revision is not revision:
        return ListPreview('unavailable')
    visibility = 'Private' if row.private else 'Public'
    header = f'{_plain(row.name)} · {_plain(row.creator)} · {visibility}'
    return ListPreview('ready' if cards else 'empty', header, cards, revision, list_id, kind, page)
