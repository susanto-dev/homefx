"""Identify a nonplayable Continue item across offline widget refreshes."""
import re
import sys
from pathlib import Path

_ADDON = str(Path(__file__).resolve().parents[1] / 'addons/plugin.video.homefx')
if _ADDON not in sys.path:
    sys.path.insert(0, _ADDON)
from resources.lib.playback import _metadata
from resources.lib.playback_events import _integer


_REFERENCE = re.compile('[a-f0-9]{64}')


def _reference(value):
    return type(value) is str and _REFERENCE.fullmatch(value) is not None


def _items(result):
    if type(result) is not dict or type(result.get('items')) is not list or len(result['items']) > 50:
        raise ValueError
    return result['items']


def _fields(row):
    """Read only exact scalar types so equal-looking replacements cannot pass."""
    if type(row) is not dict or row.get('playable') is not False:
        raise ValueError
    ref, kind, number = row['item_ref'], row['kind'], row['trakt_id']
    if type(ref) is not str or type(kind) is not str or not _integer(number, 1):
        raise ValueError
    if 'id' in row and (type(row['id']) is not str or row['id'] != f'trakt:{kind}:{number}'):
        raise ValueError
    if kind == 'episode':
        show = row['show_trakt_id']
        if (type(show) is not int or type(row['season']) is not int or type(row['episode']) is not int
                or 'show_id' in row and (type(row['show_id']) is not int or row['show_id'] != show)):
            raise ValueError
    return ref, kind, number


def _rows(result):
    refs, titles, episodes, rows = set(), set(), set(), []
    for row in _items(result):
        ref, kind, number = _fields(row)
        if not _reference(ref) or ref in refs or (kind, number) in titles:
            raise ValueError
        refs.add(ref)
        titles.add((kind, number))
        if kind == 'episode':
            show = row['show_trakt_id']
            identity = dict(kind=kind, show_trakt_id=show, season=row['season'], episode=row['episode'])
        else:
            identity = dict(kind=kind, trakt_id=number)
        identity = _metadata(identity)
        if kind == 'episode':
            coordinates = show, identity['season'], identity['episode']
            if coordinates in episodes:
                raise ValueError
            episodes.add(coordinates)
        rows.append((ref, number, identity))
    return rows


def _unchanged(result, rows):
    """Exact ordered equality preserves validated IDs, ranges and uniqueness.

    Compare every row again after each guard. Keep progress and display
    changes independent of identity, without rebuilding three indexes.
    """
    items = _items(result)
    if len(items) != len(rows):
        return False
    for row, (previous_ref, previous_number, identity) in zip(items, rows):
        ref, kind, number = _fields(row)
        if ref != previous_ref or number != previous_number or kind != identity['kind']:
            return False
        if kind == 'episode' and (row['show_trakt_id'] != identity['show_trakt_id']
                                  or row['season'] != identity['season'] or row['episode'] != identity['episode']):
            return False
    return True


class _ContinueSnapshot:
    """The validated order of one refresh, handed directly to a returned folder."""

    __slots__ = ('rows', 'guard')

    def __init__(self, result):
        self.rows = _rows(result)
        self.guard = result['guard']

    def __reduce__(self):
        raise TypeError('private_continue_folder')

    def same(self, result):
        return result.get('guard') is self.guard and _unchanged(result, self.rows)


class ContinueOrigin:
    """Keep private feed references and identity, never the original display position."""

    def __init__(self, source_ref, result, index):
        try:
            if not _reference(source_ref) or type(index) is not int or index < 0:
                raise ValueError
            rows = _rows(result)
            item = rows[index]
            guard = result['guard']
            if guard() is not None or result['guard'] is not guard or not _unchanged(result, rows):
                raise ValueError
        except Exception:  # noqa: BLE001 - never expose private view or guard details
            raise ValueError('invalid_continue_origin') from None
        self._source, self._item, self._guard = source_ref, item, guard
        self._library_guard = guard

    def _library_current(self):
        """Validate the original feed without invoking an interactive view."""
        try:
            return self._guard is not None and self._library_guard() is None
        except Exception:
            return False

    @property
    def identity(self):
        return self._item[2].copy()

    def valid(self, *, final_check=None):
        """Keep the original feed current across a recorder or owner check."""
        try:
            guard = self._guard
            if guard() is not None:
                return False
            return (final_check is None or final_check() is True
                    and self._guard is guard and self._library_current())
        except Exception:  # noqa: BLE001 - expired or unavailable widget
            return False

    def locate(self, source_ref, result, *, final_check=None, _folder=False):
        """Require two valid views. The optional read-only ownership check may run twice."""
        if not _reference(source_ref) or source_ref != self._source:
            return None
        try:
            snapshot = _ContinueSnapshot(result)
            index = snapshot.rows.index(self._item)
            guard = snapshot.guard
            if guard() is not None or not self.valid():
                return None
            # An ownership probe can invalidate either view without changing
            # its rows or guard object. Recheck locally before returning focus.
            if final_check is not None:
                if final_check() is not True or not self.valid() or guard() is not None:
                    return None
                # The view checks can also pump shutdown or a profile switch.
                # Reject changed rows before a second ownership probe could
                # undo a reorder. This bounded check cannot lock both stores.
                if not snapshot.same(result) or final_check() is not True:
                    return None
            if snapshot.same(result):
                return (index, snapshot) if _folder else index
        except Exception:  # noqa: BLE001 - missing item, invalid view or failed guard
            return None
        return None
