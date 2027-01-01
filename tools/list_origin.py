"""Identify one movie or whole show in a guarded synthetic Video list."""
from threading import Lock

from tools.native_origin import _reference
from resources.lib.playback_events import _integer


def _page(view):
    """Validate list or page dimensions before examining the individual titles."""
    if type(view) is not dict or type(view.get('items')) is not list:
        raise ValueError
    items = view['items']
    if len(items) > 10000 or not _integer(view.get('unsupported_count')):
        raise ValueError
    fields = ('page', 'page_size', 'page_count', 'total_items')
    page = total = None
    if any(key in view for key in fields):
        page, size, pages, total = (view[key] for key in fields)
        if (not all(_integer(view[key], 1) for key in fields) or size != 20 or total > 10000
                or pages != (total + size - 1) // size or page > pages
                or len(items) != min(size, total - (page - 1) * size)):
            raise ValueError
    return page, total, items


def _fields(item):
    if type(item) is not dict or item.get('playable') is not False or item['watched'] is not None:
        raise ValueError
    kind, number, ref, canonical = item['kind'], item['trakt_id'], item['item_ref'], item['id']
    # Exact types also matter on recheck. True and 1.0 compare equal to 1.
    if type(kind) is not str or type(number) is not int or type(ref) is not str or type(canonical) is not str:
        raise ValueError
    return kind, number, ref, canonical


def _identity(item):
    row = _fields(item)
    kind, number, _, canonical = row
    if kind not in ('movie', 'show') or not _integer(number, 1) or canonical != f'trakt:{kind}:{number}':
        raise ValueError
    return row


def _snapshot(source_ref, view):
    page, total, items = _page(view)
    # Index the existing canonical strings. Two string-keyed dictionaries
    # avoid storing a separate (kind, number) key for each title.
    refs, titles, rows = {}, {}, []
    for item in items:
        row = _identity(item)
        _, _, ref, canonical = row
        if not _reference(ref) or ref in refs or canonical in titles:
            raise ValueError
        refs[ref] = titles[canonical] = None
        rows.append(row)
    return page, total, rows


class _GuardedOrigin:
    """Bind a trusted reader's source, page and explicit choice across a refresh."""

    def __init__(self, source_ref, result, index):
        try:
            if not self._valid_source(source_ref) or type(index) is not int or index < 0:
                raise ValueError
            result, snapshot = self._selection(source_ref, result)
            item = snapshot[2][index]
            guard = result['guard']
            if (item[0] != self._kind or guard() is not None or result['guard'] is not guard
                    or not self._unchanged(source_ref, result, snapshot)):
                raise ValueError
        except Exception:
            raise ValueError(self._error) from None
        self._source, self._page, self._item = source_ref, snapshot[0], item
        self._guard, self._lock = guard, Lock()
        self._library_guard = guard

    def _selection(self, source_ref, result):
        return result, self._snapshot(source_ref, result)

    def _unchanged(self, source_ref, result, snapshot):
        return snapshot == self._snapshot(source_ref, result)

    def _active(self, *, library=False):
        try:
            guard = self._guard
            check = self._library_guard if library else guard
            if guard is not None and check() is None and self._guard is guard:
                return True
        except Exception:
            self._guard = self._library_guard = None
            return False
        self._guard = self._library_guard = None
        return False

    def _library_current(self):
        """Check only the original library after an independent activity read."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            return self._active(library=True)
        finally:
            self._lock.release()

    def valid(self, *, final_check=None):
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if not self._active():
                return False
            if final_check is None:
                return True
            # The interactive view can switch profiles. The profile probe
            # can itself deselect this list. Finish on the original trusted
            # library snapshot, under the same non-reentrant reservation.
            guard = self._guard
            return final_check() is True and self._guard is guard and self._active(library=True)
        except Exception:
            return False
        finally:
            self._lock.release()

    def locate(self, source_ref, result, *, final_check=None, _folder=False):
        """Return a zero-based title index, never the previous position by default."""
        if (not self._valid_source(source_ref) or source_ref != self._source
                or not self._lock.acquire(blocking=False)):
            return None
        try:
            snapshot = self._snapshot(source_ref, result)
            if snapshot[0] != self._page:
                return None
            index = snapshot[2].index(self._item)
            guard = result['guard']
            if not self._active() or guard() is not None:
                return None
            # Both the owner probe and the local guards can pump callbacks.
            # Reject a changed projection before another check can undo it.
            if result['guard'] is not guard or not self._unchanged(source_ref, result, snapshot):
                return None
            if final_check is None:
                return index
            if final_check() is not True or not self._active() or guard() is not None:
                return None
            if (result['guard'] is not guard or not self._unchanged(source_ref, result, snapshot)
                    or final_check() is not True):
                return None
            # As in valid(), finish on the original local library snapshot.
            # Never pump an interactive view guard after the last owner check.
            if (self._active(library=True) and result['guard'] is guard
                    and self._unchanged(source_ref, result, snapshot)):
                # A tagged season return can keep this validated order.
                # Carry the exact guard too, never just the visible position.
                return (index, (guard, snapshot)) if _folder else index
        except Exception:
            return None
        finally:
            self._lock.release()
        return None


class _GuardedList(_GuardedOrigin):
    _valid_source = staticmethod(_reference)
    _snapshot = staticmethod(_snapshot)

    def _selection(self, source_ref, result):
        if type(result) is SavedListChoices:
            if source_ref != result._source or not result._same():
                raise ValueError
            return result._view, result._snapshot
        return super()._selection(source_ref, result)

    @staticmethod
    def _unchanged(source_ref, result, snapshot, *, require_title=False):
        # Ordered equality preserves uniqueness and both validated strings
        # without formatting each title ID again after every local callback.
        page, total, items = _page(result)
        previous_page, previous_total, rows = snapshot
        if page != previous_page or total != previous_total or len(items) != len(rows):
            return False
        for item, row in zip(items, rows):
            if _fields(item) != row or require_title and 'title' not in item:
                return False
        return True


class ListOrigin(_GuardedList):
    """The trusted reader supplies an unfiltered list paired with its source ref.

    Local guards check the profile and saved selection. Only a fresh list
    can establish remote membership again. Never scan other pages on return.
    """

    _kind = 'movie'
    _error = 'invalid_list_origin'

    @property
    def identity(self):
        return dict(kind='movie', trakt_id=self._item[1])


class ShowOrigin(_GuardedList):
    """An explicit whole-show list selection, without a playback identity.

    Use an unfiltered widget_list or widget_list_page result paired with its
    original source reference. Episode and history actions require a separate
    episode selection, even for shows with only one available episode.
    """

    _kind = 'show'
    _error = 'invalid_show_origin'


class SavedListChoices:
    """Reuse the validated order of one open unfiltered saved list.

    Discard on refresh. Each explicit choice checks the complete order
    before and after the original guard. Never reuse this for a fresh
    membership read or infer an episode from a whole show.
    """

    def __init__(self, source_ref, view):
        try:
            if not _reference(source_ref):
                raise ValueError
            self._source, self._view, self._guard = source_ref, view, view['guard']
            self._snapshot = _snapshot(source_ref, view)
            if self._guard() is not None or not self._same():
                raise ValueError
        except Exception:
            raise ValueError('invalid_saved_list') from None
        self._lock = Lock()

    def __reduce__(self):
        raise TypeError('private_saved_list')

    def _same(self):
        return (self._view.get('guard') is self._guard
                and _GuardedList._unchanged(self._source, self._view, self._snapshot))

    def select(self, index, *, requested):
        rows = self._snapshot[2]
        if (requested is not True or type(index) is not int or not 0 <= index < len(rows)
                or not self._lock.acquire(blocking=False)):
            return None
        try:
            origin = ListOrigin if rows[index][0] == 'movie' else ShowOrigin
            return origin(self._source, self, index)
        except ValueError:
            return None
        finally:
            self._lock.release()
