"""Name one saved Home pin for a Search result, without loading Video progress."""
from dataclasses import dataclass

from tools.skin_layout import _digest
from tools.skin_local_progress import _pin_revision
from tools.skin_playlists import PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_row_picker import _choose
from tools.skin_unified_search import SearchDetails
from tools.skin_view import _plain


@dataclass(frozen=True, slots=True, repr=False)
class _SavedPin:
    home: SavedHome
    list_id: int
    revision: int
    stamp: tuple

    def __reduce__(self):
        raise TypeError('noncopyable_pin')

    def current(self, home):
        try:
            return self.home is home and self.revision == home._revision and self.stamp == _pin_revision(home)
        except OSError:
            return False


def _preview_pin(home, selection, lists):
    """Bind the list explicitly opened before details, never the displayed labels.

    This only names a candidate. The saved progress reader independently
    checks the persisted pin, mixed page, Video grant and current checkpoint.
    """
    rows = home.rows
    preview = lists._preview
    if (selection._origin.check(rows, selection) is not lists or preview is None
            or preview._revision is not rows.revision or preview._list_id != lists._entries[lists._index].id
            or preview._page != lists._page or preview._kind != lists._kind()):
        raise PlaylistError('selection_lost')
    key = preview._list_id
    if not rows._pins.get(key):
        # No evidence read follows a hidden pin. Recheck access before
        # giving the existing preview panel back to the viewer.
        selection.card(rows)
        return None
    try:
        return _SavedPin(home, key, home._revision, _pin_revision(home))
    except OSError:
        raise PlaylistError('unavailable') from None


def choose_pin(home, selection, prompt):
    """Ask even for a single match. The selection alone grants no access.

    The first range prompt also accepts ('filter', text) to narrow by
    displayed list name or creator. Select a range again if more than ten
    remain. Back or a miss leaves the original Search details in place.
    """
    if type(home) is not SavedHome or type(selection) is not SearchDetails or not callable(prompt):
        raise PlaylistError('invalid_selection')
    rows = home.rows
    if not rows._dialog_lock.acquire(blocking=False):
        raise PlaylistError('busy')
    try:
        return _choose_pin(home, selection, prompt)
    except OSError:
        raise PlaylistError('unavailable') from None
    finally:
        rows._dialog_lock.release()


def _ranges(total):
    return tuple(f'Lists {i + 1}–{min(i + 10, total)}' for i in range(0, total, 10))


def _choose_pin(home, selection, prompt):
    rows = home.rows
    source = rows._snapshot()
    remaining = source._remaining()
    revision = home._revision
    stamp = _pin_revision(home)
    title = Title(*selection.card(rows))
    namespace, version, pins = home._store.load()
    if version != revision or namespace != home._namespace:
        raise PlaylistError('stale')
    visible = {digest for digest, shown in pins if shown}
    # Home still checks every pin for withdrawal. Header counts let us
    # skip the layout digest and title scan for lists of the other kind.
    candidates = tuple(row for row in rows.home(title.kind) if _digest(namespace, row) in visible)
    matches = rows._read(lambda catalogue: catalogue._containing_pins(candidates, title))

    def verify():
        # A catalogue can only lose rows. A refresh, even with identical
        # names, also changes the origin revision held by Search.
        if (not source.belongs_to(*home._scope) or rows._snapshot() is not source
                or not selection._retained(rows) or source._remaining() != remaining
                or home._revision != revision or _pin_revision(home) != stamp):
            raise PlaylistError('stale')

    verify()
    if not matches:
        return None
    start = 0
    if len(matches) > 10:
        try:
            reply = prompt(_ranges(len(matches)))
        except Exception:
            reply = None
        verify()
        if type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str and reply[0] == 'filter':
            text = reply[1]
            if type(text) is not str or len(text) > 128 or not text.isprintable() or not text.strip():
                return None
            needle = _plain(text.strip()).casefold()
            matches = tuple(row for row in matches if needle in _plain(row.name).casefold()
                            or needle in _plain(row.creator).casefold())
            if not matches:
                return None
            if len(matches) > 10:
                reply = _choose(_ranges(len(matches)), prompt)
                verify()
        if len(matches) > 10:
            if type(reply) is not int or not 0 <= reply * 10 < len(matches):
                return None
            start = reply * 10
    labels = tuple(f'{i}. {_plain(row.name)} · {_plain(row.creator)} · {"Private" if row.private else "Public"}'
                   for i, row in enumerate(matches[start:start + 10], start + 1))
    choice = _choose(labels, prompt)
    verify()
    return None if choice is None else _SavedPin(home, matches[start + choice].id, revision, stamp)
