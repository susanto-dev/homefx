"""Return to a movie in a guarded, synthetic Development Video list."""
from threading import Lock

from tools.native_origin import _reference
from resources.lib.playback_events import _integer


def _snapshot(view):
    """Project only identities from widget_list or a single widget_list_page."""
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
    refs, titles, rows = set(), set(), []
    for item in items:
        if type(item) is not dict or item.get('playable') is not False or item['watched'] is not None:
            raise ValueError
        kind, number, ref = item['kind'], item['trakt_id'], item['item_ref']
        if (type(kind) is not str or kind not in ('movie', 'show') or not _integer(number, 1)
                or type(item['id']) is not str or item['id'] != f'trakt:{kind}:{number}'
                or not _reference(ref) or ref in refs or (kind, number) in titles):
            raise ValueError
        refs.add(ref)
        titles.add((kind, number))
        rows.append((kind, number, ref))
    return page, total, rows


class ListOrigin:
    """The trusted reader supplies an unfiltered list paired with its source ref.

    Local guards check the profile and saved selection. Only a fresh list
    can establish remote membership again. Never scan other pages on return.
    """

    def __init__(self, source_ref, result, index):
        try:
            if not _reference(source_ref) or type(index) is not int or index < 0:
                raise ValueError
            snapshot = _snapshot(result)
            item = snapshot[2][index]
            guard = result['guard']
            if (item[0] != 'movie' or guard() is not None or result['guard'] is not guard
                    or snapshot != _snapshot(result)):
                raise ValueError
        except Exception:
            raise ValueError('invalid_list_origin') from None
        self._source, self._page, self._item = source_ref, snapshot[0], item
        self._guard, self._lock = guard, Lock()

    @property
    def identity(self):
        return dict(kind='movie', trakt_id=self._item[1])

    def _active(self):
        try:
            if self._guard is not None and self._guard() is None:
                return True
        except Exception:
            self._guard = None
            return False
        self._guard = None
        return False

    def valid(self):
        if not self._lock.acquire(blocking=False):
            return False
        try:
            return self._active()
        finally:
            self._lock.release()

    def locate(self, source_ref, result, *, final_check=None):
        """Return a zero-based title index, never the previous position by default."""
        if not _reference(source_ref) or source_ref != self._source or not self._lock.acquire(blocking=False):
            return None
        try:
            snapshot = _snapshot(result)
            if snapshot[0] != self._page:
                return None
            index = snapshot[2].index(self._item)
            guard = result['guard']
            if not self._active() or guard() is not None:
                return None
            # Both the owner probe and the local guards can pump callbacks.
            # Reject a changed projection before another check can undo it.
            if result['guard'] is not guard or snapshot != _snapshot(result):
                return None
            if final_check is not None:
                if final_check() is not True or not self._active() or guard() is not None:
                    return None
                if result['guard'] is not guard or snapshot != _snapshot(result) or final_check() is not True:
                    return None
            if result['guard'] is guard and snapshot == _snapshot(result):
                return index
        except Exception:
            return None
        finally:
            self._lock.release()
        return None
