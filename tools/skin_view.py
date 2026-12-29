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


def _plain(value):
    # Avoid Kodi formatting and info-label syntax in user-provided names.
    return value.translate(str.maketrans({'[': '(', ']': ')', '$': '＄'}))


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
    return PlaylistView('ready', labels, index, entries[index].id)
