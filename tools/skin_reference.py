"""Explicit public playlist previews against one synthetic catalogue, never a URL fetch."""
from dataclasses import dataclass
import re

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, Title, _identifier
from tools.skin_view import _plain


# A deliberately narrow fixture format, not a general Trakt URL parser.
_REFERENCE = re.compile(r'https://trakt\.tv/users/([A-Za-z0-9_-]{1,128})/lists/([1-9][0-9]{0,18})')


@dataclass(frozen=True, slots=True, repr=False)
class ReferencePreview:
    state: str
    header: str = ''
    cards: tuple[Title, ...] = ()


    _revision: object = None
    _list_id: int | None = None
    _creator: str = ''

    def pin(self, rows):
        """Apply the explicit local action only to the exact previewed snapshot."""
        if type(rows) is not HomeRows or rows.revision is not self._revision:
            raise PlaylistError('stale')
        summary = rows._read(lambda source: source.get(self._list_id))
        if summary is None or summary.private or summary.creator != self._creator:
            raise PlaylistError('unavailable')
        # pin() also guards against a refresh during its own lookup.
        rows.pin(self._list_id)


def preview_reference(rows, reference, kind='all', *, page=1):
    """Preview one page on explicit input. Repeat validation on every page.

    The reference neither grants access nor pins the row. Discard the whole
    presentation on refresh. A later pin must recheck the current catalogue.
    """
    invalid = ReferencePreview('invalid')
    if (type(rows) is not HomeRows or type(reference) is not str
            or type(kind) is not str or kind not in ('all', 'movie', 'show')
            or type(page) is not int or not 1 <= page <= 100):
        return invalid
    match = _REFERENCE.fullmatch(reference)
    if match is None:
        return invalid
    creator, number = match.groups()
    list_id = int(number)
    if creator.lower() == 'me' or not _identifier(list_id):
        return invalid

    unavailable = ReferencePreview('unavailable')
    try:
        revision = rows.revision
        row = rows._read(lambda source: source.get(list_id))
        if row is None or row.private or row.creator != creator:
            return unavailable
        # A catalogue is immutable except for revocation and expiry. The
        # guarded preview discards cards if either happens during projection.
        items = rows._read(lambda source: source.preview(list_id, kind, page=page))
    except PlaylistError:
        return unavailable
    if items is None or revision is not rows.revision:
        return unavailable
    header = f'{_plain(row.name)} · {row.creator} · Public'
    cards = tuple(Title(item.kind, item.id, _plain(item.title)) for item in items)
    return ReferencePreview('ready' if cards else 'empty', header, cards, revision, list_id, creator)
