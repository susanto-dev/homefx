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


def choose_pin(home, selection, prompt):
    """Ask even for a single match. The selection alone grants no access."""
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
    candidates = tuple(row for row in rows.home() if _digest(namespace, row) in visible)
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
        groups = tuple(f'Lists {i + 1}–{min(i + 10, len(matches))}' for i in range(0, len(matches), 10))
        group = _choose(groups, prompt)
        verify()
        if group is None:
            return None
        start = group * 10
    labels = tuple(f'{i}. {_plain(row.name)} · {_plain(row.creator)} · {"Private" if row.private else "Public"}'
                   for i, row in enumerate(matches[start:start + 10], start + 1))
    choice = _choose(labels, prompt)
    verify()
    return None if choice is None else _SavedPin(home, matches[start + choice].id, revision, stamp)
