"""Single-threaded remote rehearsal for pinned Home rows. No Kodi input or playback."""
from dataclasses import dataclass, replace

from tools.skin_artwork import Artwork, artwork
from tools.skin_details import CardDetails
from tools.skin_episodes import choose_episode
from tools.skin_folder import visit_folder
from tools.skin_home import HomeRows
from tools.skin_list_remote import _pick_page, _title_slot, _valid_query
from tools.skin_local_progress import saved_episode_progress, saved_movie_progress
from tools.skin_next import choose_next
from tools.skin_panel import DetailsPanel, details_panel
from tools.skin_playlists import PlaylistError
from tools.skin_restart import SavedHome
from tools.skin_row_picker import pick_window
from tools.skin_source import SkinSource
from tools.skin_view import HomeWindow, VisibleRow, home_window, playlist_view


@dataclass(frozen=True, slots=True, repr=False, weakref_slot=True)
class RemoteView:
    """Replace the whole display after each key. Row and card are zero based."""
    state: str
    control: int = 101
    window: HomeWindow | None = None
    row: int | None = None
    card: int | None = None
    panel: DetailsPanel | None = None
    series: bool = False
    episode: str = ''
    matched: bool | None = None

    @property
    def episode_title(self):
        return self.panel.episode_title if self.panel is not None else ''

    @property
    def actions(self):
        if self.panel is None:
            return ()
        actions = ('Choose episode',) if self.series else ()
        if not self.series or self.episode:
            actions += ('Choose personal source',)
        return actions


@dataclass(frozen=True, slots=True, repr=False)
class _Focus:
    details: CardDetails
    row: int
    card: int
    # An excluded title leaves a private page anchor for vertical
    # navigation, never a card that can be opened or decorated.
    selected: bool = True
    # A focused title occurs in All and in exactly one media filter.
    alternate: int | None = None


@dataclass(frozen=True, slots=True, repr=False)
class _RowFind:
    needle: str
    first: tuple
    last: tuple

    def __reduce__(self):
        raise TypeError('private_search')


class HomeRemote:
    """Keep one visible window. Store only coordinates for other visited rows.

    Down enters mixed rows directly. Select on Home or Up above the first
    row reaches filters. Back from cards returns to Home. Left and Right on the
    tab hand control to the surrounding tab bar and end this interaction.
    """

    def __init__(self, rows):
        if type(rows) is not HomeRows:
            raise PlaylistError('invalid_home')
        self._rows = rows
        self._control = 101
        self._report_loss = False
        self._find = None
        self._return_row = None
        self._trail = []
        self._below = []
        self._view = self._window = None
        self._close_panel()
        self._pending = None
        self._busy = False

    def __reduce__(self):
        raise TypeError('noncopyable_remote')

    def close(self):
        """Retire an inactive section without abandoning a pending recording."""
        if self._busy or self._pending is not None:
            return False
        self._close_panel()
        self._view = self._window = self._rows = None
        self._find = None
        self._return_row = None
        self._trail.clear()
        self._below.clear()
        return True

    def press(self, key):
        """Only Select on a focused card opens its details."""
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        if type(key) is not str or key not in ('up', 'down', 'left', 'right', 'select', 'back'):
            raise PlaylistError('invalid_key')
        self._busy = True
        try:
            if self._report_loss:
                self._report_loss = False
                return RemoteView('selection_lost')
            # Only displaying cards can retain a window for the next key.
            self._view = None
            window, self._window = self._window, None
            if not self._trail:
                return self._menu(key)
            # A known withdrawal can shift another pin into this window.
            # Veto it before requesting cards. Fresh reads still check access.
            if not self._rows._snapshot()._retains_all(self._rows._pins):
                raise PlaylistError('selection_lost')
            if self._details and key == 'back':
                self._close_panel()
                return self._restore()
            if key == 'select' and self._unselected():
                self._check_window(window)
                return self._display(window)
            if self._details or key == 'select':
                return self._panel()
            if key == 'back':
                self._find = None
                self._trail.clear()
                self._below.clear()
                self._control = 101
                return RemoteView('tab')
            if key == 'up' and len(self._trail) == 1:
                # Retain coordinates only. A failed Find must not turn
                # the underlying title into a selection on return.
                self._return_row = replace(self._trail[-1], selected=not self._unselected())
                self._find = None
                self._trail.pop()
                self._below.clear()
                return RemoteView('filter', self._control)
            return self._move(key, window)
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False

    @property
    def panel(self):
        """Use the current token for refresh_details after choosing or declining an episode."""
        return self._details

    def _close_panel(self):
        self._details = None
        self._title = None
        self._description = None
        self._shows_episode = False
        self._episode = None

    def _lost(self):
        self._close_panel()
        self._view = self._window = None
        self._find = None
        self._return_row = None
        self._trail.clear()
        self._below.clear()
        self._control = 101
        return RemoteView('selection_lost')

    def artwork(self, view, *, read, cancelled, viewport=None, featured=False):
        """Request placeholders only for the latest display's focused row."""
        if self._busy or self._pending is not None:
            return Artwork('busy')
        rows = self._rows
        if rows is None:
            return Artwork('closed')
        window = self._window
        if window is None or self._unselected() or view is not self._view:
            return Artwork('stale')
        if not rows._dialog_lock.acquire(blocking=False):
            return Artwork('busy')

        def current():
            if view is not self._view or window.revision is not rows.revision:
                return False
            try:
                rows._read(lambda source: source._checked_remaining())
                # Either profile probe can withdraw even a hidden pin.
                return rows._snapshot()._retains_all(rows._pins)
            except PlaylistError:
                return False

        self._busy = True
        try:
            # Display objects establish identity only. Never read targets from them.
            focus = self._trail[-1]
            cards = window.rows[focus.row].cards
            return artwork(cards, focus.card, read, cancelled, current,
                           viewport=viewport, featured=featured)
        finally:
            self._busy = False
            rows._dialog_lock.release()

    def visit_folder(self, *, snapshot, read_list, show):
        """Show the focused card's saved Video folder until Back, then replace the screen."""
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        if self._window is None or self._unselected() or not all(map(callable, (snapshot, read_list, show))):
            return RemoteView('invalid')
        if self._rows._dialog_lock.locked():
            return RemoteView('busy')
        self._busy = True
        try:
            details = self._trail[-1].details
            selection = playlist_view(self._rows, details._control, previous=details._row_id)
            if selection.state != 'ready' or selection.revision is not details._revision:
                return self._lost()
            back = visit_folder(self._rows, selection, page=details._page, snapshot=snapshot,
                                read_list=read_list, show=show)
            if back.state == 'busy':
                return RemoteView('busy')
            if back.state != 'ready' or back.revision is not details._revision:
                return self._lost()
            # The folder just checked Video access and every pin. With the
            # same immutable revision the private window still has this card.
            return self._display(self._window)
        finally:
            self._busy = False

    def saved_details(self, panel, home, restart, *, home_scope, snapshot, read_list, grant,
                      edition, duration, as_of, read_trakt=None):
        """Refresh only this pin's current movie or explicitly chosen episode."""
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if (panel is None or panel is not self._details or type(home) is not SavedHome
                or home.rows is not self._rows):
            return RemoteView('invalid')
        details = self._trail[-1].details
        if details._kind == 'show' and self._episode is None:
            return RemoteView('invalid')
        self._busy = True
        try:
            options = dict(home_scope=home_scope, snapshot=snapshot, read_list=read_list, grant=grant,
                           edition=edition, duration=duration, as_of=as_of, read_trakt=read_trakt)
            if details._kind == 'movie':
                view = saved_movie_progress(home, details, restart, **options)
            else:
                view = saved_episode_progress(home, details, restart, episode=self._episode, **options)
            if view.state == 'unavailable':
                return self._lost()
            self._details = DetailsPanel(view.state, self._title, view.label, self._description)
            return self._detail_view()
        finally:
            self._busy = False

    def refresh_details(self, panel):
        """Replace this panel after a choice without dispatching a remote key or a source."""
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if panel is None or panel is not self._details:
            return RemoteView('invalid')
        self._busy = True
        try:
            return self._panel()
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False

    def choose_episode(self, panel, read, picker, *, season_picker=None, range_picker=None, compact=False,
                       title_query=None, episode_key=None, show_titles=False):
        """Choose an aired episode for this panel only. Back clears an earlier choice."""
        return self._choose(panel, choose_episode, read, picker,
                            season_picker=season_picker, range_picker=range_picker, compact=compact,
                            title_query=title_query, episode_key=episode_key, show_titles=show_titles)

    def choose_next(self, panel, read, confirm, *, show_titles=False):
        """Confirm a fresh successor for the current panel without opening sources."""
        return self._choose(panel, choose_next, read, confirm, show_titles=show_titles)

    def _choose(self, panel, choose, read, prompt, **options):
        if self._busy or panel is None or panel is not self._details:
            return False
        self._busy = True
        try:
            details = self._trail[-1].details
            episode = choose(self._rows, details, read, prompt, **options)
            self._episode = episode
            if self._shows_episode:
                # Even a decline retires the previous episode and its label.
                self._panel()
            elif episode is None:
                details.return_focus(self._rows)
            return self._episode is not None
        except PlaylistError:
            self._lost()
            # The boolean picker cannot itself deliver a navigation state.
            self._report_loss = True
            return False
        finally:
            self._busy = False

    def request_sources(self, panel, source, *, requested, picker, local=None, supplied=None,
                        cloud=None, scope=None):
        """Only the current panel can enter Video. Never take an ID from display data."""
        if requested is not True:
            return 'ignored'
        if self._busy or self._pending is not None:
            return 'busy'
        if (panel is None or panel is not self._details
                or type(source) is not SkinSource or source._rows is not self._rows):
            return 'invalid'
        details = self._trail[-1].details
        identity = self._episode
        if details._kind == 'movie':
            identity = dict(kind='movie', trakt_id=details._title_id)
        elif identity is None:
            return 'invalid'
        self._busy = True
        try:
            status = source.discover(details, identity, requested=requested, local=local,
                                     supplied=supplied, cloud=cloud, picker=picker, scope=scope)
            if status == 'accepted':
                self._pending = source, source._return[0]
                self._close_panel()
            else:
                # The picker can observe a corrected episode or a withdrawn
                # pin. Ordinary Back keeps a valid choice available for retry.
                try:
                    if (self._rows.revision is not details._revision
                            or not self._rows._snapshot()._retains_all(self._rows._pins)):
                        raise PlaylistError('selection_lost')
                    if self._episode is not None and self._episode._read is None:
                        self._episode = None
                        if self._shows_episode:
                            self._panel()
                except PlaylistError:
                    self._lost()
                    self._report_loss = True
            return status
        finally:
            self._busy = False

    def take_focus(self, callbacks):
        """Consume a delivered stop once. Unrelated or early callbacks leave focus alone."""
        if self._busy or self._pending is None:
            return None
        source, handle = self._pending
        if callbacks is not handle or not handle.terminal_accepted or self._rows._dialog_lock.locked():
            return None
        self._busy = True
        try:
            self._pending = None
            restored = source.take_focus(handle)
            if restored is None:
                return self._lost()
            return self._restore(restored)
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False

    def _unselected(self):
        return not self._trail[-1].selected or self._find is not None and not self._find.last

    def filter_row(self, control):
        """Switch All, Movies or Shows on the current pin without opening a title.

        An excluded title leaves the filtered pin awaiting a choice. If the pin
        itself has no titles in this filter, retain the original screen.
        """
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        window = self._window
        if window is None or type(control) is not int or control not in (201, 202, 203):
            return RemoteView('invalid')
        if self._rows._dialog_lock.locked():
            return RemoteView('busy')
        self._busy = True
        try:
            focus = self._trail[-1]
            key = window.rows[focus.row].list_id
            header = self._row_header(window, key)
            if (control == self._control or control == 202 and not header.movies
                    or control == 203 and not header.shows):
                return self._display(window)

            kind = {202: 'movie', 203: 'show'}.get(control, 'all')
            identity = window.rows[focus.row].cards[focus.card][:2]
            selected = not self._unselected() and kind in ('all', identity[0])
            offset = 0
            alternate = None
            if selected:
                if focus.alternate is None:
                    offset = self._rows._read(lambda source: source._preview_offset(header, kind, identity))
                else:
                    # Keep the same live access checks on the return trip.
                    if self._row_header(window, key) is not header:
                        raise PlaylistError('selection_lost')
                    offset = focus.alternate
                if not self._rows._snapshot()._retains_all(self._rows._pins):
                    raise PlaylistError('selection_lost')
                alternate = (window.page - 1) * 20 + focus.card
            page, slot = divmod(offset, 20)
            self._control = control
            target = self._row_page(window, key, page + 1)
            # Other rows' coordinates belong to the old media filter.
            self._trail.clear()
            self._below.clear()
            if selected and (slot >= len(target.rows[0].cards) or target.rows[0].cards[slot][:2] != identity):
                raise PlaylistError('selection_lost')
            self._remember(target, 0, slot, selected=selected, alternate=alternate)
            return self._display(target)
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False

    def find_title(self, query):
        """Focus a literal match in the current filtered pin. Repeat to advance and wrap."""
        return self._find_title(query)

    def find_next(self):
        """Advance a successful Find in this row without reopening the keyboard."""
        return self._find_title(None, step=1)

    def find_previous(self):
        """Return to the preceding hit in this row, wrapping from first to last."""
        return self._find_title(None, step=-1)

    def _find_title(self, query, *, step=0):
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        window = self._window
        if window is None:
            return RemoteView('invalid')
        previous = self._find
        if step:
            if previous is None or not previous.last:
                return RemoteView('invalid')
            needle = previous.needle
        elif _valid_query(query):
            needle = query.strip().casefold()
        else:
            return RemoteView('invalid')
        if self._rows._dialog_lock.locked():
            return RemoteView('busy')
        self._busy = True
        try:
            focus = self._trail[-1]
            key = window.rows[focus.row].list_id
            if previous is None or previous.needle != needle:
                previous = _RowFind(needle, (), ())
            header = self._row_header(window, key)
            kind = {202: 'movie', 203: 'show'}.get(self._control, 'all')

            def locate(source):
                match = source._preview_previous if step < 0 else source._preview_match
                return match(header, kind, needle, previous.last)

            hit = self._rows._read(locate)
            if hit is None or not self._rows._snapshot()._retains_all(self._rows._pins):
                raise PlaylistError('selection_lost')
            found = _RowFind(needle, previous.first or hit, hit or previous.first)
            if found.last:
                offset, slot = divmod(found.last[1], 20)
                row = focus.row
                if offset + 1 != window.page:
                    window = self._row_page(window, key, offset + 1)
                    row = 0
                self._trail.pop()
                self._remember(window, row, slot, alternate=found.last[0] if kind != 'all' else None)
            self._find = found
            return self._display(window)
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False

    def _row_header(self, window, key):
        header = self._rows._read(lambda source: source.get(key))
        if (header is None or self._rows.revision is not window.revision
                or not self._rows._snapshot()._retains_all(self._rows._pins)):
            raise PlaylistError('selection_lost')
        return header

    def _row_size(self, header):
        return {202: header.movies, 203: header.shows}.get(self._control, header.movies + header.shows)

    def _row_page(self, window, key, page):
        target = home_window(self._rows, self._control, first=key, count=1, page=page)
        if (target.state != 'ready' or target.revision is not window.revision
                or target.rows[0].list_id != key or not self._rows._snapshot()._retains_all(self._rows._pins)):
            raise PlaylistError('selection_lost')
        return target

    def pick_page(self, prompt):
        """Jump inside the focused pin without requesting intervening pages."""
        return self._pick_in_row(prompt, title=False)

    def pick_title(self, prompt):
        """Choose a visible title on this row. Open details only on an explicit reply."""
        return self._pick_in_row(prompt, title=True)

    def _pick_in_row(self, prompt, *, title):
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        if not callable(prompt) or self._window is None or not self._trail or self._details is not None:
            return RemoteView('invalid')
        if not self._rows._dialog_lock.acquire(blocking=False):
            return RemoteView('busy')
        self._busy = True
        try:
            window = self._window
            focus = self._trail[-1]
            key = window.rows[focus.row].list_id

            def verify():
                return self._row_header(window, key)

            if title:
                slot = _title_slot(window.rows[focus.row].cards, focus.card, prompt,
                                   lambda: self._check_window(window))
                if slot is None:
                    return self._display(window)
                self._view = self._window = None
                # Confirming the focused hit is equivalent to Select. A
                # miss or filter exclusion still requires a fresh focus.
                if slot != focus.card or self._unselected():
                    self._trail.pop()
                    self._remember(window, focus.row, slot)
                return self._panel()

            header = verify()
            count = self._row_size(header)
            page = _pick_page(count, window.page, prompt, verify, compact=True)
            if page is None or page == window.page:
                return self._display(window)
            target = self._row_page(window, key, page)
            self._trail.pop()
            return self._focus(target, card=min(focus.card, len(target.rows[0].cards) - 1),
                               selected=focus.selected)
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False
            self._rows._dialog_lock.release()

    def pick_row(self, prompt):
        """From a Home filter choose a visible row without visiting earlier cards."""
        if self._busy or self._pending is not None:
            return RemoteView('busy')
        if self._rows is None:
            return RemoteView('closed')
        if self._trail or self._control == 101 or not callable(prompt):
            return RemoteView('invalid')
        if not self._rows._dialog_lock.acquire(blocking=False):
            return RemoteView('busy')
        self._busy = True
        try:
            window = pick_window(self._rows, self._control, prompt)
            if window is None:
                return RemoteView('filter', self._control)
            self._return_row = None
            return self._focus(window)
        except PlaylistError:
            return self._lost()
        finally:
            self._busy = False
            self._rows._dialog_lock.release()

    def _menu(self, key):
        previous = self._return_row
        if key != 'select':
            self._return_row = None
        if key == 'down':
            if previous is not None:
                if not self._rows._snapshot()._retains_all(self._rows._pins):
                    raise PlaylistError('selection_lost')
                self._trail.append(previous)
                restored = self._restore()
                if not self._rows._snapshot()._retains_all(self._rows._pins):
                    raise PlaylistError('selection_lost')
                return restored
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

    def _focus(self, window, row=0, card=0, *, selected=True):
        self._remember(window, row, card, selected=selected)
        return self._display(window)

    def _remember(self, window, row, card, *, selected=True, alternate=None):
        if window.state != 'ready' or window.revision is not self._rows.revision:
            raise PlaylistError('selection_lost')
        item = window.rows[row]
        kind, title_id, _ = item.cards[card]
        details = CardDetails(window.revision, window.control, window.rows[0].list_id,
                              len(window.rows), item.list_id, kind, title_id, window.page)
        self._find = None
        self._trail.append(_Focus(details, row, card, selected, alternate))

    def _display(self, window):
        self._window = window
        focus = self._trail[-1]
        # Only share immutable tuples with the caller. Display objects
        # must never supply coordinates or labels for a later key.
        rows = tuple(VisibleRow(row.list_id, row.heading, row.cards) for row in window.rows)
        view = HomeWindow(window.state, rows, window.next_id, window.revision, window.control, window.page)
        shown = RemoteView('card', self._control, view, focus.row, focus.card if focus.selected else None,
                           matched=None if self._find is None else bool(self._find.last))
        self._view = None if self._unselected() else shown
        return shown

    def _restore(self, restored=None):
        focus = self._trail[-1]
        window, row, card = restored if restored is not None else focus.details.return_focus(self._rows)
        if (row, card) != (focus.row, focus.card):
            raise PlaylistError('selection_lost')
        return self._display(window)

    def _panel(self):
        details = self._trail[-1].details
        panel = None

        def project():
            nonlocal panel
            panel = details_panel(self._rows, details)
            return panel.state != 'unavailable'

        if self._episode is not None:
            # A profile probe during the redraw can also withdraw the series.
            if self._episode.identity(self._rows, details, final_check=project) is None:
                raise PlaylistError('selection_lost')
        elif not project():
            raise PlaylistError('selection_lost')
        self._details = panel
        # Saved refresh revalidates this immutable catalogue revision. Never
        # copy labels back from the caller's display object.
        self._title = panel.title
        self._description = panel.description
        return self._detail_view()

    def _detail_view(self):
        # Both ordinary and saved details just verified this exact choice.
        self._shows_episode = self._episode is not None
        label = ''
        if self._shows_episode:
            season, number = self._episode._episode[:2]
            label = f'S{season}E{number}'
            name = self._episode._title_label()
            if name:
                self._details = replace(self._details, episode_title=name)
        return RemoteView('details', self._control, panel=self._details,
                          series=self._trail[-1].details._kind == 'show', episode=label)

    def _check_window(self, window):
        # The catalogue can only lose lists. A refresh or edit changes the
        # revision. Recheck every pin after both profile probes, which can
        # themselves trigger withdrawals or edits.
        if window.revision is not self._rows.revision:
            raise PlaylistError('selection_lost')
        self._rows._read(lambda source: source._checked_remaining())
        if not self._rows._snapshot()._retains_all(self._rows._pins):
            raise PlaylistError('selection_lost')

    def _move(self, key, window):
        focus = self._trail[-1]
        row, card = focus.row, focus.card
        revisit = key == 'up' or (key == 'down' and bool(self._below))
        if revisit:
            self._find = None
            if key == 'up':
                self._below.append(self._trail.pop())
            else:
                self._trail.append(self._below.pop())
            # Paging either row can split a previously shared window.
            # Only reuse a window with the exact saved bounds and page.
            target = self._trail[-1].details
            if (target._first != window.rows[0].list_id or target._count != len(window.rows)
                    or target._page != window.page):
                return self._restore()

        # At a full right edge check the same live pins and revision,
        # but ask for the focused header instead of just a membership count.
        # Never open a nonexistent page and then rebuild the visible rows.
        if key == 'right' and focus.selected and card == 19:
            header = self._row_header(window, window.rows[row].list_id)
            if self._row_size(header) <= window.page * 20:
                return self._display(window)
        else:
            self._check_window(window)
        if revisit:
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
        target = card + step if focus.selected else (0 if step > 0 else len(item.cards) - 1)
        if 0 <= target < len(item.cards):
            self._trail.pop()
            return self._focus(window, row, target)
        if ((step < 0 and window.page > 1)
                or (step > 0 and len(item.cards) == 20 and window.page < 100)):
            other = self._row_page(window, item.list_id, window.page + step)
            self._trail.pop()
            return self._focus(other, card=0 if step > 0 else len(other.rows[0].cards) - 1)
        return self._display(window)
