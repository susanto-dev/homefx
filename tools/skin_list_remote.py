"""Single-threaded My List navigation over a fabricated Home catalogue."""
from dataclasses import dataclass

from tools.skin_home import HomeRows
from tools.skin_list_preview import preview_list
from tools.skin_playlists import PlaylistError
from tools.skin_view import _plain


@dataclass(frozen=True, slots=True, repr=False)
class PreviewPage:
    """Display data only. Pinning uses the remote's own verified selection."""
    header: str
    owned: bool
    cards: tuple

    def __reduce__(self):
        raise TypeError('private_page')


@dataclass(frozen=True, slots=True, repr=False)
class ListView:
    """Replace the whole screen on each result. Focus is relative to this page."""
    state: str
    control: int = 102
    labels: tuple = ()
    focus: int | None = None
    preview: PreviewPage | None = None
    page: int = 1

    def __reduce__(self):
        raise TypeError('private_page')


def _label(row):
    visibility = 'Private' if row.private else 'Public'
    owner = ' · Yours' if row.owned else ''
    return f'{_plain(row.name)} · {_plain(row.creator)} · {visibility}{owner}'


class ListRemote:
    """Down enters the XML filters, then the headers. Select previews one list.

    Left and Right step ten headers or one preview page. Back reopens the
    same header by ID. Only an explicit pin can stage a local Home edit.
    """

    def __init__(self, rows):
        if type(rows) is not HomeRows:
            raise PlaylistError('invalid_home')
        self._rows = rows
        self._control = 102
        self._busy = False
        self._clear()

    def __reduce__(self):
        raise TypeError('noncopyable_remote')

    def _clear(self):
        self._revision = self._selected = None
        self._preview = self._display = None
        self._page = 0

    @property
    def pending(self):
        return self._busy

    def close(self):
        if self._busy:
            return False
        self._clear()
        self._rows = None
        return True

    def press(self, key):
        if type(key) is not str or key not in ('up', 'down', 'left', 'right', 'select', 'back'):
            raise PlaylistError('invalid_key')
        return self._run(key)

    def pin(self, preview):
        """Accept only the currently displayed preview, once per explicit choice."""
        return self._run('pin', preview)

    def _run(self, key, preview=None):
        if self._busy:
            return ListView('busy')
        if self._rows is None:
            return ListView('closed')
        self._busy = True
        try:
            if key == 'pin':
                if preview is None or preview is not self._display:
                    return ListView('invalid')
                self._preview.pin(self._rows)
                self._revision = self._rows.revision
                self._preview = self._display = None
                return ListView('pinned', self._control)
            if self._selected is None:
                return self._menu(key)
            if self._revision is not self._rows.revision:
                raise PlaylistError('stale')
            if self._page:
                if key != 'back':
                    return self._open(key)
                self._page = 0
                self._preview = self._display = None
                return self._headers()
            if key == 'select':
                return self._open(key)
            if key == 'back':
                self._clear()
                return ListView('filter', self._control)
            return self._headers(key)
        except PlaylistError:
            self._clear()
            return ListView('selection_lost', self._control)
        finally:
            self._busy = False

    def _menu(self, key):
        if self._control == 102:
            if key in ('left', 'right'):
                self._clear()
                self._rows = None
                return ListView('tab', 101 if key == 'left' else 103)
            if key not in ('down', 'select'):
                return ListView('tab')
            self._control = 301
        elif key in ('back', 'up'):
            self._control = 102
            return ListView('tab')
        elif key in ('down', 'select'):
            return self._headers()
        else:
            step = 1 if key == 'right' else -1
            self._control = 301 + (self._control - 301 + step) % 5
        return ListView('filter', self._control)

    def _headers(self, key=None):
        visibility = {304: 'public', 305: 'private'}.get(self._control, 'all')
        entries = self._rows.playlists(visibility=visibility)
        if self._control == 302:
            entries = tuple(row for row in entries if row.movies)
        elif self._control == 303:
            entries = tuple(row for row in entries if row.shows)
        index = 0
        if self._selected is not None:
            index = next((i for i, row in enumerate(entries) if row.id == self._selected.id), None)
            if index is None:
                raise PlaylistError('selection_lost')
            if index == 0 and key == 'up':
                self._clear()
                return ListView('filter', self._control)
            step = {'up': -1, 'down': 1, 'left': -10, 'right': 10}.get(key, 0)
            index = max(0, min(index + step, len(entries) - 1))
        if not entries:
            return ListView('empty', self._control)
        self._revision = self._rows.revision
        self._selected = entries[index]
        start = index // 10 * 10
        labels = tuple(_label(row) for row in entries[start:start + 10])
        return ListView('list', self._control, labels, index - start, page=index // 10 + 1)

    def _open(self, key):
        row = self._selected
        kind = {302: 'movie', 303: 'show'}.get(self._control, 'all')
        count = {'movie': row.movies, 'show': row.shows, 'all': row.movies + row.shows}[kind]
        step = {'left': -1, 'right': 1}.get(key, 0)
        page = max(1, min(self._page + step, (count + 19) // 20))
        result = preview_list(self._rows, row.id, kind, page=page)
        if result.state not in ('ready', 'empty'):
            raise PlaylistError('selection_lost')
        self._page = page
        self._preview = result
        self._display = PreviewPage(result.header, row.owned, result.cards)
        return ListView('preview', self._control, preview=self._display, page=page)
