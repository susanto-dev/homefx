"""Jump directly from a Home filter to a visible pinned row."""
from tools.skin_playlists import PlaylistError
from tools.skin_view import _plain, home_window


def _choose(labels, prompt):
    try:
        answer = prompt(labels)
    except Exception:
        return None
    return answer if type(answer) is int and 0 <= answer < len(labels) else None


def pick_window(rows, control, prompt):
    """Offer up to ten groups and ten labels. Only open the selected row."""
    kind = {202: 'movie', 203: 'show'}.get(control, 'all')
    headers = rows.home(kind)
    if not headers:
        return None
    marker = rows.revision

    def verify():
        rows._read(lambda source: source._checked_remaining())
        if rows.revision is not marker or not rows._snapshot()._retains_all(rows._pins):
            raise PlaylistError('selection_lost')

    start = 0
    if len(headers) > 10:
        groups = tuple(f'Rows {i + 1}–{min(i + 10, len(headers))}' for i in range(0, len(headers), 10))
        group = _choose(groups, prompt)
        verify()
        if group is None:
            return None
        start = group * 10
    labels = tuple(f'{pos}. {_plain(row.name)} · {_plain(row.creator)}'
                   for pos, row in enumerate(headers[start:start + 10], start + 1))
    index = _choose(labels, prompt)
    verify()
    if index is None:
        return None
    window = home_window(rows, control, first=headers[start + index].id, count=1)
    if window.revision is not marker:
        raise PlaylistError('selection_lost')
    return window
