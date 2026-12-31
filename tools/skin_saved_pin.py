"""Name one saved Home pin for a Search result, without loading Video progress."""
from dataclasses import dataclass

from tools.skin_layout import _digest
from tools.skin_local_progress import _pin_revision
from tools.skin_playlists import PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_row_picker import _pick_header
from tools.skin_unified_search import SearchDetails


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


def saved_preview_visible(home, chosen):
    """Verify the chosen preview is persisted before a local recording request.

    This does not authorize progress. Startup and stop still need their own
    membership, edition, account, grant and journal checks.
    """
    try:
        headers = home.rows._window_headers('all', chosen.list_id, 1)
        if not headers or headers[0].id != chosen.list_id:
            return False
        namespace, version, pins = home._store.load()
        return (namespace == home._namespace and version == chosen.revision
                and [_digest(namespace, headers[0]), True] in pins and chosen.current(home))
    except (OSError, PlaylistError):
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
    selected = _pick_header(matches, prompt, verify, saved=True)
    return None if selected is None else _SavedPin(home, selected.id, revision, stamp)
