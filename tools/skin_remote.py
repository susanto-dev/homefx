"""Single-threaded remote rehearsal for pinned Home rows. No Kodi input or playback."""
from dataclasses import dataclass

from tools.skin_details import CardDetails
from tools.skin_home import HomeRows
from tools.skin_panel import DetailsPanel, details_panel
from tools.skin_playlists import PlaylistError
from tools.skin_view import HomeWindow, VisibleRow, home_window


@dataclass(frozen=True, slots=True, repr=False)
class RemoteView:
    """Replace the whole display after each key. Row and card are zero based."""
    state: str
    control: int = 101
    window: HomeWindow | None = None
    row: int | None = None
    card: int | None = None
    panel: DetailsPanel | None = None


@dataclass(frozen=True, slots=True, repr=False)
class _Focus:
    details: CardDetails
    row: int
    card: int


class HomeRemote:
    """Keep one visible window. Store only coordinates for earlier rows.

    Down enters mixed rows directly. Select on Home or Up above the first
    row reaches filters. Back from cards returns to Home. Left and Right on the
    tab hand control to the surrounding tab bar and end this interaction.
    """

    def __init__(self, rows):
        if type(rows) is not HomeRows:
            raise PlaylistError('invalid_home')
        self._rows = rows
        self._control = 101
        self._trail = []
        self._window = None
        self._details = False
        self._busy = False

    def __reduce__(self):
        raise TypeError('noncopyable_remote')

    def press(self, key):
        """Only Select on a focused card opens its details."""
        if self._busy:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        if type(key) is not str or key not in ('up', 'down', 'left', 'right', 'select', 'back'):
            raise PlaylistError('invalid_key')
        self._busy = True
        try:
            # Only displaying cards can retain a window for the next key.
            window, self._window = self._window, None
            if not self._trail:
                return self._menu(key)
            # A known withdrawal can shift another pin into this window.
            # Veto it before requesting cards. Fresh reads still check access.
            if not self._rows._snapshot()._retains_all(self._rows._pins):
                raise PlaylistError('selection_lost')
            if self._details and key == 'back':
                self._details = False
                return self._restore()
            if self._details or key == 'select':
                return self._panel()
            if key == 'back':
                self._trail.clear()
                self._control = 101
                return RemoteView('tab')
            if key == 'up' and len(self._trail) == 1:
                self._trail.pop()
                return RemoteView('filter', self._control)
            return self._move(key, window)
        except PlaylistError:
            self._trail.clear()
            self._details = False
            self._control = 101
            return RemoteView('selection_lost')
        finally:
            self._busy = False

    def _menu(self, key):
        if key == 'down':
            if self._control == 101:
                self._control = 201
            window = home_window(self._rows, self._control)
            if window.state != 'ready':
                return RemoteView(window.state, self._control)
            return self._focus(window)
        if self._control == 101:
            if key == 'select':
                self._control = 201
                return RemoteView('filter', self._control)
            if key in ('left', 'right'):
                self._rows = None
                return RemoteView('tab', 104 if key == 'left' else 102)
            return RemoteView('tab')
        if key in ('up', 'back'):
            self._control = 101
            return RemoteView('tab')
        if key in ('left', 'right'):
            step = 1 if key == 'right' else -1
            self._control = 201 + (self._control - 201 + step) % 3
        return RemoteView('filter', self._control)

    def _focus(self, window, row=0, card=0):
        if window.state != 'ready' or window.revision is not self._rows.revision:
            raise PlaylistError('selection_lost')
        item = window.rows[row]
        kind, title_id, _ = item.cards[card]
        details = CardDetails(window.revision, window.control, window.rows[0].list_id,
                              len(window.rows), item.list_id, kind, title_id, window.page)
        self._trail.append(_Focus(details, row, card))
        return self._display(window)

    def _display(self, window):
        self._window = window
        focus = self._trail[-1]
        # Only share immutable tuples with the caller. Display objects
        # must never supply coordinates or labels for a later key.
        rows = tuple(VisibleRow(row.list_id, row.heading, row.cards) for row in window.rows)
        view = HomeWindow(window.state, rows, window.next_id, window.revision, window.control, window.page)
        return RemoteView('card', self._control, view, focus.row, focus.card)

    def _restore(self):
        focus = self._trail[-1]
        window, row, card = focus.details.return_focus(self._rows)
        if (row, card) != (focus.row, focus.card):
            raise PlaylistError('selection_lost')
        return self._display(window)

    def _panel(self):
        # The panel itself reopens this exact card under the profile guard.
        panel = details_panel(self._rows, self._trail[-1].details)
        if panel.state == 'unavailable':
            raise PlaylistError('selection_lost')
        self._details = True
        return RemoteView('details', self._control, panel=panel)

    def _move(self, key, window):
        focus = self._trail[-1]
        row, card = focus.row, focus.card
        if key == 'up':
            self._trail.pop()
            if row == 0:
                return self._restore()

        # The catalogue can only lose lists. A refresh or edit changes the
        # revision. Recheck every pin after both profile probes, which can
        # themselves trigger withdrawals or edits.
        if window.revision is not self._rows.revision:
            raise PlaylistError('selection_lost')
        self._rows._read(lambda source: source._checked_remaining())
        if not self._rows._snapshot()._retains_all(self._rows._pins):
            raise PlaylistError('selection_lost')
        if key == 'up':
            return self._display(window)

        item = window.rows[row]
        if key == 'down':
            if row + 1 < len(window.rows):
                return self._focus(window, row + 1)
            if window.next_id is not None:
                following = home_window(self._rows, self._control, first=window.next_id)
                if following.revision is not window.revision:
                    raise PlaylistError('selection_lost')
                return self._focus(following)
            return self._display(window)

        step = 1 if key == 'right' else -1
        target = card + step
        if 0 <= target < len(item.cards):
            self._trail.pop()
            return self._focus(window, row, target)
        if ((step < 0 and window.page > 1)
                or (step > 0 and len(item.cards) == 20 and window.page < 100)):
            other = home_window(self._rows, self._control, first=item.list_id, count=1, page=window.page + step)
            # An exactly full final page can still have no continuation.
            # Revalidate the original card before keeping focus there.
            if step > 0 and other.state == 'selection_lost':
                return self._restore()
            if other.revision is not window.revision:
                raise PlaylistError('selection_lost')
            self._trail.pop()
            return self._focus(other, card=0 if step > 0 else len(other.rows[0].cards) - 1)
        return self._display(window)
