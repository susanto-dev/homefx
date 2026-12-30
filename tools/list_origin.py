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


def _identity(item):
    if type(item) is not dict or item.get('playable') is not False or item['watched'] is not None:
        raise ValueError
    kind, number, ref = item['kind'], item['trakt_id'], item['item_ref']
    if (type(kind) is not str or kind not in ('movie', 'show') or not _integer(number, 1)
            or type(item['id']) is not str or item['id'] != f'trakt:{kind}:{number}'
            or type(ref) is not str):
        raise ValueError
    return kind, number, ref


def _snapshot(source_ref, view):
    page, total, items = _page(view)
    refs, titles, rows = set(), set(), []
    for item in items:
        kind, number, ref = _identity(item)
        if not _reference(ref) or ref in refs or (kind, number) in titles:
            raise ValueError
        refs.add(ref)
        titles.add((kind, number))
        rows.append((kind, number, ref))
    return page, total, rows


class _GuardedOrigin:
    """Bind a trusted reader's source, page and explicit choice across a refresh."""

    def __init__(self, source_ref, result, index):
        try:
            if not self._valid_source(source_ref) or type(index) is not int or index < 0:
                raise ValueError
            snapshot = self._snapshot(source_ref, result)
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

    def locate(self, source_ref, result, *, final_check=None):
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
                return index
        except Exception:
            return None
        finally:
            self._lock.release()
        return None


class _GuardedList(_GuardedOrigin):
    _valid_source = staticmethod(_reference)
    _snapshot = staticmethod(_snapshot)

    @staticmethod
    def _unchanged(source_ref, result, snapshot):
        # Equality to a validated projection proves uniqueness and reference
        # format without rebuilding two indexes after each local callback.
        page, total, items = _page(result)
        previous_page, previous_total, rows = snapshot
        return (page == previous_page and total == previous_total and len(items) == len(rows)
                and all(_identity(item) == row for item, row in zip(items, rows)))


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
