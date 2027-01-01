"""Offline presentation adapter for playlist sections in skin/1080i/Home.xml.

Run synchronously on one simulated UI thread. Replace the whole view on
each focus change. No Kodi calls, stored labels or live account access.
"""
from dataclasses import dataclass

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, _identifier


@dataclass(frozen=True, repr=False)
class PlaylistView:
    state: str
    labels: tuple = ()
    focus: int | None = None
    selected_id: int | None = None
    revision: object = None
    control: int | None = None


def _plain(value):
    # Avoid Kodi formatting and info-label syntax in user-provided names.
    # Literal replacements leave ordinary titles alone and avoid a table
    # lookup for each Unicode character in a full poster window.
    return value.replace('[', '(').replace(']', ')').replace('$', '＄')


def _pin_label(row):
    return f"{_plain(row.name)} · {_plain(row.creator)} · {'Private' if row.private else 'Public'}"


def _pin_labels(pins):
    """Format each needed Settings label once within one guarded dialog."""
    headers = {row.id: row for row, _ in pins}
    labels = {}

    def label(key):
        if key not in labels:
            labels[key] = _pin_label(headers[key])
        return labels[key]

    return label


def playlist_view(rows, control, *, query='', previous=None):
    """Map a focus ID to headers. Never open a neighbour on lost focus."""
    if (type(rows) is not HomeRows or type(control) is not int
            or previous is not None and not _identifier(previous)
            or type(query) is not str or query and control not in (103, 401, 402, 403)):
        return PlaylistView('invalid')
    try:
        if control in (101, 201, 202, 203):
            entries = rows.home({202: 'movie', 203: 'show'}.get(control, 'all'))
        elif control in (304, 305):
            entries = rows.playlists(visibility='public' if control == 304 else 'private')
        elif control in (103, 401, 402, 403):
            entries = tuple(row for row in rows.playlists(query)
                            if (control != 402 or row.movies) and (control != 403 or row.shows))
        else:
            return PlaylistView('invalid')
    except PlaylistError:
        return PlaylistView('unavailable')
    if not entries:
        return PlaylistView('empty')
    labels = tuple(
        f"{_plain(row.name)} · {_plain(row.creator)} · {'Private' if row.private else 'Public'}"
        f" · {row.movies} movies · {row.shows} series"
        for row in entries
    )
    index = next((i for i, row in enumerate(entries) if row.id == previous), None)
    if previous is None:
        index = 0
    if index is None:
        return PlaylistView('selection_lost', labels)
    return PlaylistView('ready', labels, index, entries[index].id, rows.revision, control)


@dataclass(frozen=True, repr=False)
class VisibleRow:
    list_id: int
    heading: str
    cards: tuple


@dataclass(frozen=True, repr=False)
class HomeWindow:
    state: str
    rows: tuple = ()
    next_id: int | None = None
    revision: object = None
    control: int | None = None
    page: int = 1


def home_window(rows, control, *, first=None, count=2, page=1):
    """Prepare first pages or a later page of one explicit row. Discard the whole screen on drift.

    first is a list ID, not a position. The caller replaces all previous
    rows even on failure. This local prototype has no background worker.
    """
    window, _ = _home_window(rows, control, first=first, count=count, page=page)
    return window


def _home_window(rows, control, *, first, count, page, selected=None, only_row=None):
    """For internal checks, only_row projects one row while checking the full window."""
    if (type(rows) is not HomeRows or type(control) is not int or control not in (101, 201, 202, 203)
            or type(page) is not int or not 1 <= page <= 100
            or first is not None and not _identifier(first) or type(count) is not int or not 1 <= count <= 4
            or page > 1 and (first is None or count != 1)):
        return HomeWindow('invalid'), None
    kind = {202: 'movie', 203: 'show'}.get(control, 'all')
    try:
        remaining = rows._snapshot()._remaining()
        headers = rows._window_headers(kind, first, count + 1)
        if headers is None:
            return HomeWindow('selection_lost'), None
        if not headers:
            return HomeWindow('empty'), None
        revision = rows.revision
        visible = []
        info = None
        for header in headers[:count]:
            if only_row is not None and header.id != only_row:
                # A different row cannot supply this card. Recheck its original
                # header under the same two profile probes without opening cards.
                if rows._read(lambda source: source.get(header.id)) is not header or rows.revision is not revision:
                    return HomeWindow('unavailable'), None
                continue
            items = rows.open_row(header.id, kind, page=page)
            if rows.revision is not revision:
                return HomeWindow('unavailable'), None
            if page > 1 and not items:
                return HomeWindow('selection_lost'), None
            matches = None
            if selected is not None and selected[0] == header.id:
                matches = tuple(item for item in items if (item.kind, item.id) == selected[1:])
                info = matches[0].info if len(matches) == 1 else None
            if matches is not None and only_row is not None:
                # A detail or player check needs just this card. Keep
                # duplicate detection and the final layout probes intact.
                items, label = matches, ''
            else:
                visibility = 'Private' if header.private else 'Public'
                label = f'{_plain(header.name)} · {_plain(header.creator)} · {visibility}'
            cards = tuple((item.kind, item.id, _plain(item.title)) for item in items)
            visible.append(VisibleRow(header.id, label, cards))
        # A catalogue can only lose rows. Repeat the header scan on a
        # withdrawal, including one pumped by the final profile check.
        changed = rows._read(lambda source: source._checked_remaining()) != remaining
        if (changed and rows._window_headers(kind, first, count + 1) != headers) or rows.revision is not revision:
            return HomeWindow('unavailable'), None
    except PlaylistError:
        return HomeWindow('unavailable'), None
    end = min(count, len(headers))
    return HomeWindow('ready', tuple(visible), headers[end].id if end < len(headers) else None,
                      revision, control, page), info


def _pin_page(reply, count):
    """One-based Settings page within the current filter, ten rows per page."""
    return (type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str
            and reply[0] == 'page' and type(reply[1]) is int and 1 <= reply[1] <= (count + 9) // 10)
