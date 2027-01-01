"""Single-threaded offline remote for one transient Search interaction."""
from dataclasses import dataclass, replace
from time import monotonic_ns

from tools.skin_artwork import Artwork, artwork
from tools.skin_episodes import choose_episode
from tools.skin_folder import _visit_preview
from tools.skin_list_remote import ListRemote, _pick_page, _title_slot, _valid_query
from tools.skin_local_progress import saved_search_panel
from tools.skin_saved_pin import _preview_pin, choose_pin
from tools.skin_next import choose_next
from tools.skin_playlists import PlaylistError, _identifier
from tools.skin_saved_next import _SavedNext
from tools.skin_restart import SavedHome
from tools.skin_search import _FILTERS
from tools.skin_view import _plain
from tools.skin_search_details import SearchPanel, request_sources, search_panel
from tools.skin_source import SkinSource
from tools.skin_typing import TypingSearch


@dataclass(frozen=True, slots=True, repr=False, weakref_slot=True)
class SearchView:
    """Replace the display after each key. Card indices are zero based."""
    state: str
    query: str = ''
    control: int = 103
    source: str = ''
    page: int = 0
    cards: tuple = ()
    card: int | None = None
    panel: SearchPanel | None = None
    matched: bool | None = None

    @property
    def query_label(self):
        """Display label only. Keep query unmodified for the keyboard."""
        return _plain(self.query)

    def __reduce__(self):
        raise TypeError('noncopyable_search')


@dataclass(frozen=True, slots=True, repr=False)
class _ResponseFind:
    needle: str
    first: int | None = None
    last: int | None = None
    neighbour: int | None = None
    reverse: bool = False

    def __reduce__(self):
        raise TypeError('noncopyable_search')


class _CallbackFailed(Exception):
    pass


class SearchRemote:
    """Flush once per keyboard turn. Left and Right traverse cards and pages.

    Up reaches filters. Down from local cards reaches Search Trakt. Only
    Select there can read a fixture. Back unwinds details, the response,
    the local page and finally the input. Ignore nested keys during dialogs.
    """

    def __init__(self, rows):
        self._typing = TypingSearch(rows)
        self._rows = rows
        self._busy = False
        self._pending = self._lists = None
        self._clear()

    def __reduce__(self):
        raise TypeError('noncopyable_remote')

    @property
    def pending(self):
        return self._pending is not None

    @property
    def busy(self):
        return self._busy or self.pending

    @property
    def panel(self):
        """Replace an episode-specific display after choosing again, even on Back."""
        return self._panel

    def _clear(self):
        self._typing.cancel()
        self._clear_display()

    @property
    def lookup_wait_ns(self):
        """Last explicit Trakt reader duration in this search, including failed reads.

        None before a read or if cancelled before calling it. A new edit,
        closure or lost selection clears this aggregate. No query is logged.
        """
        return self._lookup_wait_ns

    def _clear_display(self):
        self._lookup_wait_ns = None
        self._leave_lists()
        self._state = 'input'
        self._page = self._local_card = self._card_view = None
        self._index = self._remaining = 0
        self._return_list = None
        self._find = self._local_find = None
        self._local_total = None
        self._details = self._panel = self._episode = self._saved_pin = None

    def _up_to_tab(self):
        """Only the tab host can leave input or filters directly for Search."""
        if (self._state not in ('input', 'filter') or self._details is not None
                or self._lists is not None or self._empty_lists):
            return False
        return self.close()

    def close(self):
        if self.busy:
            return False
        self._clear()
        self._state = 'closed'
        return True

    def edit(self, control, query):
        """Discard earlier cards and queue only the latest local edit."""
        if self.busy or self._state == 'closed':
            return False
        self._clear_display()
        self._typing.edit(control, query)
        return True

    def flush(self):
        return self._turn(self._flush)

    def _can_decorate(self, view):
        if view is None or self.busy:
            return False
        if self._lists is not None:
            return view is self._lists._focused_view
        return view is self._card_view

    def artwork(self, view, *, read, cancelled, viewport=None, featured=False):
        """Decorate only the latest focused title page, without repeating the search."""
        if self.busy:
            return Artwork('busy')
        if self._state == 'closed':
            return Artwork('closed')
        if not self._can_decorate(view):
            return Artwork('stale')
        page = self._page
        if not self._rows._dialog_lock.acquire(blocking=False):
            return Artwork('busy')

        def current():
            try:
                page._origin.check(self._rows)
                remaining = self._rows._read(lambda source: source._checked_remaining())
            except PlaylistError:
                return False
            return view is self._card_view and remaining == self._remaining

        self._busy = True
        try:
            if self._lists is not None:
                return self._lists._preview_artwork(view, read, cancelled, viewport, featured)
            return artwork(page.cards, self._index, read, cancelled, current,
                           viewport=viewport, featured=featured)
        finally:
            self._busy = False
            self._rows._dialog_lock.release()

    def _flush(self):
        if self._page is not None:
            return self._navigate('refresh', None)
        page = self._typing.flush()
        return self._show(page) if page is not None else SearchView('input')

    def press(self, key, *, fixture=None):
        if type(key) is not str or key not in ('up', 'down', 'left', 'right', 'select', 'back'):
            raise PlaylistError('invalid_key')
        return self._turn(self._navigate, key, fixture)

    def search_trakt(self, *, read, cancelled, show_loading=None):
        """Select Search Trakt with an injected offline read(query, control).

        Check cancelled() before and after the optional show_loading() and
        after the single read. Only False continues. A cancelled or unavailable
        view keeps the local Search Trakt action focused for an explicit retry.
        """
        return self._turn(self._search_trakt, read, cancelled, show_loading)

    def _search_trakt(self, read, cancelled, show_loading):
        if (self._state != 'search_trakt' or self._lists is not None or self._empty_lists
                or not callable(read) or not callable(cancelled)
                or show_loading is not None and not callable(show_loading)):
            return SearchView('invalid')

        self._lookup_wait_ns = None
        local = self._navigate('refresh', None)

        def lookup():
            start = monotonic_ns()
            try:
                return read(local.query, local.control)
            finally:
                self._lookup_wait_ns = monotonic_ns() - start

        def checked(callback, *args):
            try:
                return callback(*args)
            except Exception:
                raise _CallbackFailed from None
            finally:
                # Revalidate after every callback, even failures. Nested keys
                # are blocked, so no intermediate local redraw is needed.
                self._verify_page()

        try:
            if checked(cancelled) is not False:
                return replace(local, state='cancelled')
            if show_loading is not None:
                checked(show_loading)
                if checked(cancelled) is not False:
                    return replace(local, state='cancelled')
            fixture = checked(lookup)
            if checked(cancelled) is not False:
                return replace(local, state='cancelled')
        except _CallbackFailed:
            return replace(local, state='unavailable')
        if fixture is None:
            return replace(local, state='unavailable')
        projection = self._typing._projection
        try:
            return self._navigate('select', fixture)
        except PlaylistError as error:
            if error.args != ('invalid_fixture',):
                raise
            # The failed lookup retired the typing session. Only a fresh
            # origin may reuse its private page. Within this revision the
            # catalogue can only shrink, including during validation.
            count, original = projection
            original._origin.check(self._rows)
            remaining = self._rows._read(lambda source: source._checked_remaining())
            if remaining != count:
                raise PlaylistError('selection_lost') from None
            page = self._typing._publish_local(original, count)
            return replace(self._local_return(page), state='unavailable')

    def _turn(self, action, *args):
        if self.busy:
            return SearchView('busy')
        if self._state == 'closed':
            return SearchView('closed')
        self._busy = True
        try:
            return action(*args)
        except PlaylistError:
            self._clear()
            return SearchView('selection_lost')
        finally:
            self._busy = False

    def _show(self, page, state='card', index=0, *, find=None):
        if state == 'card' and not page.cards:
            state = 'search_trakt' if page.source == 'local' else 'filter'
        remaining = self._rows._snapshot()._remaining()
        if (remaining != self._remaining or page.source != 'local' or self._page is None
                or page.control != self._page.control or page.query != self._page.query):
            self._local_total = None
        if page.source == 'local' and len(page.cards) < 20:
            self._local_total = (page.page - 1) * 20 + len(page.cards)
        # The unchanged filter bar has no focused card but still belongs
        # to this exact page and slot. A filter change replaces the origin.
        # Keep a miss too, so coming back cannot silently enable Select.
        if (find is None and state in ('card', 'filter') and self._find is not None
                and self._page._origin is page._origin and self._index == index
                and (page.source != 'local' or self._remaining == remaining)):
            find = self._find
        # Down parks the local cursor while an explicit lookup has its
        # own Find. Only Up from that action can restore it. The catalogue
        # can only shrink in this revision, so any withdrawal ends reuse.
        if page.source == 'local':
            if state == 'search_trakt':
                if self._state == 'card' and self._page is page and self._find is not None:
                    self._local_find = remaining, page.page, index, self._find
            else:
                parked = self._local_find
                self._local_find = None
                if state == 'card' and self._state == 'search_trakt' and parked is not None:
                    if parked[:3] == (remaining, page.page, index):
                        find = parked[3]
                    elif parked[3].last is None:
                        # Expire the query and offsets, but a withdrawal
                        # cannot turn a miss into a selectable title.
                        find = _ResponseFind('')
        # A redraw or a held key at the edge leaves the same Search
        # selection in place. Keep only the ID for a fresh header lookup.
        if page is not self._page or state != self._state or index != self._index:
            self._return_list = None
        self._find = find
        self._page, self._state, self._index = page, state, index
        self._remaining = remaining
        self._details = self._panel = self._episode = self._saved_pin = None
        view = SearchView(state, page.query, page.control, page.source, page.page,
                          page.cards, index if state == 'card' else None,
                          matched=None if state != 'card' or find is None else find.last is not None)
        self._card_view = view if state == 'card' and view.matched is not False else None
        return view

    def _local_return(self, page):
        index = 0
        if self._local_card is not None:
            if self._local_card not in page.cards:
                raise PlaylistError('selection_lost')
            index = page.cards.index(self._local_card)
        self._local_card = None
        return self._show(page, 'search_trakt', index)

    def _restore(self, restored):
        if restored is None:
            raise PlaylistError('selection_lost')
        page, index = restored
        if self._lists is not None:
            self._details = self._panel = self._episode = self._saved_pin = None
            return self._lists._return_match(page, index)
        return self._show(page, index=index)

    def _leave_lists(self):
        if self._lists is not None:
            self._lists.close()
            self._lists = None
        self._empty_lists = False

    def matching_lists(self):
        """Explicit local list/creator search from the current local title query."""
        return self._turn(self._open_lists)

    def visit_folder(self, *, snapshot, read_list, show):
        """Explicitly visit a Home pin from the open local list preview.

        The list must also be saved in Video. Back keeps the preview page,
        Find state and original title query. No pin or source is created.
        """
        return self._turn(self._visit_folder, snapshot, read_list, show)

    def _visit_folder(self, snapshot, read_list, show):
        lists = self._lists
        if (lists is None or self._details is not None or lists._preview is None
                or not all(map(callable, (snapshot, read_list, show)))):
            return SearchView('invalid')
        preview = lists._preview
        if (preview._revision is not self._rows.revision or preview._list_id != lists._entries[lists._index].id
                or preview._kind != _FILTERS[self._page.control] or preview._page != lists._page):
            raise PlaylistError('selection_lost')
        if not self._rows._pins.get(preview._list_id):
            return SearchView('invalid')
        result = _visit_preview(self._rows, preview, snapshot, read_list, show)
        if result.state == 'busy':
            return SearchView('busy')
        if result.state != 'ready':
            raise PlaylistError('selection_lost')
        return lists._show_preview(preview, preview._page)

    def find_title(self, query):
        """Find in the active local results, preview or Trakt response without a new query.

        Repeat the same text for the next hit. A miss preserves the slot
        but disables Select until a new hit or an explicit focus change.
        """
        return self._turn(self._find_title, query, 0)

    def find_next(self):
        """Advance a successful Find in the current view without another text submission."""
        return self._turn(self._find_title, None, 1)

    def find_previous(self):
        """Return to the previous match in the same result or wrap to the last one."""
        return self._turn(self._find_title, None, -1)

    def _find_title(self, query, advance):
        if self._details is not None:
            return SearchView('invalid')
        if self._lists is None:
            if self._state != 'card' or self._empty_lists:
                return SearchView('invalid')
            if advance:
                if self._find is None or self._find.last is None:
                    return SearchView('invalid')
                # Reuse the folded text inside its original session. Folding
                # may have expanded a valid keyboard submission past 128.
                return self._find_response(self._find.needle, reverse=advance < 0)
            if not _valid_query(query):
                return SearchView('invalid')
            return self._find_response(query.strip().casefold())
        if advance:
            view = self._lists.find_previous() if advance < 0 else self._lists.find_next()
        else:
            view = self._lists.find_title(query)
        if view.state == 'invalid':
            return SearchView('invalid')
        if view.state != 'preview':
            raise PlaylistError('selection_lost')
        return view

    def _find_items(self):
        page = self._page
        if page.source == 'trakt':
            return self._verify_page()._visible
        # Reuse the typing controller's alias-aware order. Only an explicit
        # Find needs the whole result, bounded by 500 pages of 20 titles.
        if page.page == 1 and len(page.cards) < 20:
            self._verify_page()
            return page._items
        order = self._typing._order
        if order is None or not order.complete:
            page._origin.check(self._rows)
            order = self._rows._read(lambda source: source._browse_order(
                page.query, _FILTERS[page.control], 500))
            page._origin.check(self._rows)
            if self._rows._snapshot()._remaining() != self._remaining:
                raise PlaylistError('selection_lost')
            # A details return can already reflect a withdrawal while the
            # typing controller still owns the older projection. Never tie
            # a fresh order to that older count.
            if self._typing._projection[0] == self._remaining:
                self._typing._order = order
            self._local_total = len(order.titles)
        else:
            self._verify_page()
        return order.titles

    def _find_response(self, needle, *, reverse=False):
        # Verify the response even when reversing the last step. The prior
        # offset is adjacent in the opposite direction, including at wrap.
        items = self._find_items()
        previous = self._find
        if previous is not None and previous.needle != needle:
            previous = None
        if previous is not None and previous.last is None:
            return self._show(self._page, index=self._index)
        first = previous.first if previous else None
        last = previous.last if previous else None
        if (previous and previous.neighbour is not None
                and (previous.reverse != reverse or previous.neighbour == last)):
            hit = previous.neighbour
        else:
            if reverse:
                end = len(items) if last == first else last
                offsets = range(end - 1, first, -1)
            else:
                offsets = range(last + 1 if previous else 0, len(items))
            hit = next((i for i in offsets if needle in items[i].title.casefold()), first)
        if hit is None:
            return self._show(self._page, index=self._index, find=_ResponseFind(needle))
        offset, slot = divmod(hit, 20)
        page = self._page
        if offset + 1 != page.page:
            if page.source == 'local':
                page = self._typing._probe_local_page(offset + 1)
                if page is None or self._rows._snapshot()._remaining() != self._remaining:
                    raise PlaylistError('selection_lost')
            else:
                page = self._typing.jump(offset + 1)
        cursor = _ResponseFind(needle, hit if first is None else first, hit, last, reverse)
        return self._show(page, index=slot, find=cursor)

    def pick_title(self, prompt):
        """Open a visible result or preview title. Prompt receives labels and zero-based focus."""
        return self._turn(self._pick_title, prompt)

    def _pick_title(self, prompt):
        lists = self._lists
        if self._details is not None or not callable(prompt) or self._empty_lists:
            return SearchView('invalid')
        if lists is None:
            if self._state != 'card':
                return SearchView('invalid')
            slot = _title_slot(self._page.cards, self._index, prompt, self._verify_page)
            if slot is None:
                return self._show(self._page, index=self._index)
            # Confirming the focused hit is equivalent to Select. A different
            # title or an explicit recovery from a miss starts fresh.
            if slot != self._index or self._find is not None and self._find.last is None:
                self._find = None
            self._index = slot
            return self._navigate('select', None)
        if lists._preview is None or not lists._preview.cards:
            return SearchView('invalid')
        if not lists._pick_title(prompt):
            return lists._show_preview(lists._preview, lists._page)
        return self._list_key('select')

    def _open_lists(self):
        page = self._page
        if (self._empty_lists or self._lists is not None or page is None or page.source != 'local'
                or self._details is not None):
            return SearchView('invalid')
        page._origin.check(self._rows)
        self._lists = ListRemote.for_search(self._rows, page.query, page.control)
        self._lists._return_id, self._return_list = self._return_list, None
        self._card_view = None
        return self._list_key('down')

    def _list_key(self, key):
        if key == 'refresh':
            return SearchView('invalid')
        if key == 'select':
            self._details = self._lists._select_match(self._page.control)
            if self._details is not None:
                return self._display_details()
        header = self._lists._leaving_header() if key == 'back' else None
        view = self._lists.press(key)
        if view.state in ('list', 'preview'):
            return view
        self._leave_lists()
        if view.state == 'empty':
            self._empty_lists = True
            return SearchView('empty_lists')
        if view.state != 'filter':
            raise PlaylistError('selection_lost')
        return self._restore_titles(header)

    def _restore_titles(self, header=None):
        self._empty_lists = False
        # Return to the same local title. Recheck access because a
        # withdrawal can shift the index or remove the original match.
        self._page._origin.check(self._rows)
        typing = self._typing
        count, original = typing._projection
        order, mixed = typing._order, typing._all_order
        page = typing.local_page(self._page.page)
        # local_page retires the old selection token. Only the exact same
        # verified projection can retain its browsing order. A withdrawal
        # can change later aliases even when the visible cards still match.
        if count == self._remaining and typing._projection[1] is original:
            typing._order, typing._all_order = order, mixed
        if self._page.cards:
            card = self._page.cards[self._index]
            if card not in page.cards:
                raise PlaylistError('selection_lost')
            # Back never turns an unsuccessful Find into permission to
            # open the old card. A fresh Find must re-evaluate aliases.
            miss = self._find is not None and self._find.last is None
            view = self._show(page, self._state, page.cards.index(card),
                              find=_ResponseFind('') if miss else None)
        else:
            view = self._show(page, self._state)
        # A query can match list names or creators without matching a
        # title. Restore the same header ID after either local redraw.
        self._return_list = header
        return view

    def _navigate(self, key, fixture):
        if self._state == 'selection_lost':
            self._state = 'input'
            return SearchView('selection_lost')
        if self._empty_lists:
            return self._restore_titles() if key in ('back', 'up') else SearchView('empty_lists')
        if self._lists is not None and self._details is None:
            return self._list_key(key)
        page, state, index = self._page, self._state, self._index
        if page is None:
            if key == 'back':
                self._clear()
                self._state = 'closed'
            return SearchView(self._state)
        if self._details is not None:
            if key == 'back':
                return self._restore(self._details.return_focus(self._rows))
            # A key on the same details is not a new episode or pin
            # choice. Redraw without disclosing old progress.
            return self._display_details(keep_pin=True)
        if key == 'back':
            if page.source == 'trakt':
                return self._local_return(self._typing.back())
            self._clear()
            return SearchView('input')
        if state == 'card' and key == 'select':
            if self._find is not None and self._find.last is None:
                self._verify_page()
                return self._show(page, index=index)
            self._details = page.select(self._rows, *page.cards[index][:2])
            self._card_view = None
            return self._display_details()
        if state == 'search_trakt' and key == 'select':
            self._local_card = page.cards[index] if page.cards else None
            result = self._typing.search_trakt(fixture)
            return self._local_return(result) if result.source == 'local' else self._show(result)
        if key in ('left', 'right'):
            step = 1 if key == 'right' else -1
            if state == 'filter':
                return self._filter(step)
            if state == 'card':
                if 0 <= index + step < len(page.cards):
                    index += step
                elif (step < 0 and page.page > 1) or (step > 0 and len(page.cards) == 20):
                    return self._move_page(page.page + step)
        elif key == 'up':
            state = 'card' if state == 'search_trakt' and page.cards else 'filter'
        elif key == 'down' or key == 'select' and state == 'filter':
            if state == 'filter':
                state = 'card'
            elif page.source == 'local':
                state = 'search_trakt'

        self._verify_page()
        return self._show(page, state, index)

    def _verify_page(self):
        # Local membership can only shrink until the revision changes,
        # including during a probe. Trakt results belong to one session.
        remaining = self._rows._read(lambda source: source._checked_remaining())
        if self._page.source == 'local' and remaining != self._remaining:
            raise PlaylistError('selection_lost')
        return self._page._origin.check(self._rows)

    def filter_results(self, control):
        """Refilter open cards without a new query. Leave focus on the
        filter if the title is excluded or the previous Find was a miss.
        """
        return self._turn(self._filter_results, control)

    def _filter_results(self, control):
        if (self._state != 'card' or self._details is not None or self._empty_lists
                or self._lists is not None or type(control) is not int or control not in (401, 402, 403)):
            return SearchView('invalid')
        page = self._page
        kind = _FILTERS[control]
        if kind == _FILTERS[page.control]:
            return self._navigate('refresh', None)
        card = page.cards[self._index]
        keep = kind in ('all', card[0]) and (self._find is None or self._find.last is not None)
        if page.source == 'local':
            page._origin.check(self._rows)
            result = self._typing._filter_local_card(control, card if keep else None, self._remaining)
        else:
            result = self._typing._filter_response_card(control, card if keep else None)
        if not keep:
            return self._show(result, 'filter')
        return self._show(result, index=result._index(*card[:2]))

    def _filter(self, step):
        page = self._page
        control = 401 if page.control == 103 else page.control
        control = 401 + (control - 401 + step) % 3
        if page.source == 'local':
            self._typing.edit(control, page.query)
            result = self._typing.flush()
        else:
            result = self._typing.change_filter(control)
        return self._show(result, 'filter')

    def pick_page(self, prompt):
        """Choose among up to ten ranges or pages per prompt without another lookup.

        Prompt receives labels and the focused zero-based index. Back or a
        failed dialog retains the current card only after rechecking access.
        """
        return self._turn(self._pick_page, prompt)

    def jump_menu(self, prompt):
        """Include list headers when navigating the local playlist matches."""
        return self._turn(self._pick_page, prompt, True)

    def _pick_page(self, prompt, headers=False):
        if self._details is not None:
            return SearchView('invalid')
        if self._lists is not None:
            result = self._lists.jump_menu(prompt) if headers else self._lists.pick_page(prompt)
            if result.state in ('list', 'preview'):
                return result
            if result.state == 'invalid':
                return SearchView('invalid')
            raise PlaylistError('selection_lost')
        if not callable(prompt) or self._state != 'card' or self._empty_lists:
            return SearchView('invalid')
        page = self._page
        local = page.source == 'local'

        counted_order = None
        if local:
            order = self._typing._order
            if order is not None and order.complete:
                self._local_total = len(order.titles)
            if self._local_total is None:
                page._origin.check(self._rows)
                self._local_total, counted_order = self._rows._read(
                    lambda source: source._title_count(page.query, _FILTERS[page.control]))
            self._verify_page()
            total = self._local_total
        else:
            total = len(self._verify_page()._visible)
        if total <= 20:
            return self._show(page, index=self._index)
        target = _pick_page(total, page.page, prompt, self._verify_page, compact=local)
        # Each reply rechecked the original page. Keep only the count on
        # Back, and never attach a fresh order to a pre-withdrawal session.
        if (counted_order is not None and target is not None and target != page.page
                and self._typing._projection[0] == self._remaining):
            self._typing._order = counted_order
        return self._jump(target)

    def jump(self, page):
        """From a title card, jump to a one-based page. None cancels.

        Keep the same slot where possible. An absent page leaves focus
        unchanged. Use through SkinTabs.active like matching_lists.
        """
        return self._turn(self._jump, page)

    def _jump(self, target):
        if (self._state != 'card' or self._details is not None
                or self._empty_lists or self._lists is not None):
            return SearchView('invalid')
        limit = 500 if self._page.source == 'local' else 100
        if target is not None and (type(target) is not int or not 1 <= target <= limit):
            return SearchView('invalid')
        if target is None or target == self._page.page:
            return self._navigate('refresh', None)
        return self._move_page(target, keep_slot=True)

    def _move_page(self, target, *, keep_slot=False):
        page = self._page
        if page.source == 'trakt':
            result = self._typing.jump(min(100, target))
        else:
            if target > 500 or self._local_total is not None and (target - 1) * 20 >= self._local_total:
                return self._navigate('refresh', None)
            result = self._typing._probe_local_page(target)
            if self._rows._snapshot()._remaining() != self._remaining:
                raise PlaylistError('selection_lost')
            order = self._typing._order
            if order is not None and order.complete:
                self._local_total = len(order.titles)
            if result is None:
                if target == page.page + 1:
                    self._local_total = (page.page - 1) * 20 + len(page.cards)
                result = page
        if keep_slot or result.page == page.page:
            return self._show(result, index=min(self._index, len(result.cards) - 1))
        return self._show(result, index=0 if result.page > page.page else len(result.cards) - 1)

    def _successor_pin(self):
        # Only saved Next rechecks the completed episode's pin through
        # dispatch. A manual choice, even of the same episode, starts over.
        read = self._episode._read if self._episode is not None else None
        return read._chosen if type(read) is _SavedNext else None

    def _display_details(self, *, keep_pin=False):
        chosen = self._saved_pin if keep_pin else self._successor_pin()
        panel = search_panel(self._rows, self._details, episode=self._episode)
        if panel.state == 'unavailable' or chosen is not None and (
                not chosen.current(chosen.home) or not self._rows._snapshot()._retains(chosen.list_id)):
            raise PlaylistError('selection_lost')
        self._saved_pin = chosen
        self._panel = panel
        self._shows_episode = self._episode is not None
        return SearchView('details', control=self._page.control, panel=panel)

    def refresh_details(self, panel):
        """Redraw plain details. Use saved_details to refresh a bound pin."""
        if self.busy:
            return SearchView('busy')
        if panel is None or panel is not self._panel or self._saved_pin is not None:
            return SearchView('invalid')
        return self._turn(self._display_details)

    def saved_details(self, panel, home, restart, *, list_id=None, pin_prompt=None, home_scope, snapshot,
                      read_list, grant, edition, duration, as_of, read_trakt=None, use_preview=False):
        """Explicitly refresh the current details from independently authorized fixtures.

        Set use_preview=True to request the exact list already open in
        local Search. With no new selection, recheck the pin already
        chosen in these details. Never fall back to another pin on a miss.
        """
        if self.busy:
            return SearchView('busy')
        if (panel is None or panel is not self._panel or type(home) is not SavedHome
                or home.rows is not self._rows):
            return SearchView('invalid')

        if (type(use_preview) is not bool
                or pin_prompt is not None and (list_id is not None or not callable(pin_prompt))
                or use_preview and (self._lists is None or list_id is not None or pin_prompt is not None)):
            return SearchView('invalid')

        if use_preview and self._rows._dialog_lock.locked():
            return SearchView('busy')

        def refresh():
            bound = self._successor_pin()
            if bound is None and not use_preview and pin_prompt is None and list_id is None:
                bound = self._saved_pin
            chosen = bound
            key = list_id
            if bound is not None and not bound.current(home):
                raise PlaylistError('selection_lost')
            if use_preview or pin_prompt is not None:
                if self._details._kind == 'show' and self._episode is None:
                    return SearchView('invalid')
                chosen = (_preview_pin(home, self._details, self._lists) if use_preview
                          else choose_pin(home, self._details, pin_prompt))
                if chosen is None:
                    return SearchView('details', control=self._page.control, panel=panel)
                key = chosen.list_id
            if self._lists is not None and key is None and bound is None:
                return SearchView('invalid')
            if bound is not None:
                if key is not None and (not _identifier(key) or key != bound.list_id):
                    return SearchView('invalid')
                key = bound.list_id
            verified = saved_search_panel(home, self._details, restart, episode=self._episode,
                                          list_id=key, home_scope=home_scope, snapshot=snapshot,
                                          read_list=read_list, grant=grant, edition=edition,
                                          duration=duration, as_of=as_of, read_trakt=read_trakt)
            if verified.state == 'unavailable' or chosen is not None and not chosen.current(home):
                raise PlaylistError('selection_lost')
            self._saved_pin = chosen
            self._panel = verified
            self._shows_episode = self._episode is not None
            return SearchView('details', control=self._page.control, panel=verified)

        return self._turn(refresh)

    def choose_episode(self, panel, read, picker, *, season_picker=None, range_picker=None, compact=False,
                       title_query=None, episode_key=None, show_titles=False):
        """Optionally find a known episode name within this show. Selection is always explicit."""
        return self._choose(panel, choose_episode, read, picker,
                            season_picker=season_picker, range_picker=range_picker, compact=compact,
                            title_query=title_query, episode_key=episode_key, show_titles=show_titles)

    def _next_preview(self, home):
        """Resolve only the visible pin. Saved Next still verifies Video completion."""
        if self.busy or self._lists is None or self._rows._dialog_lock.locked():
            return None
        self._busy = True
        try:
            chosen = _preview_pin(home, self._details, self._lists)
            if chosen is None or self._saved_pin is not None and self._saved_pin != chosen:
                return None
            return chosen, chosen.list_id
        except PlaylistError:
            self._clear()
            return None
        finally:
            self._busy = False

    def choose_next(self, panel, read, confirm, *, show_titles=False):
        """Confirm a fresh successor for the current panel without opening sources."""
        return self._choose(panel, choose_next, read, confirm, show_titles=show_titles)

    def _choose(self, panel, choose, read, prompt, **options):
        if self.busy or panel is None or panel is not self._panel:
            return False
        self._busy = True
        try:
            self._episode = choose(self._rows, self._details, read, prompt, **options)
            # Direct preview Next can start from a plain show panel. Name the
            # confirmed episode and retain its pin before offering sources.
            if self._shows_episode or self._successor_pin() is not None:
                self._display_details()
            elif self._episode is None:
                self._details.return_focus(self._rows)
            return self._episode is not None
        except PlaylistError:
            self._clear()
            return False
        finally:
            self._busy = False

    def request_sources(self, panel, source, *, requested, picker, local=None, supplied=None,
                        cloud=None, scope=None):
        """Dispatch exclusively from the current selection, never a display ID."""
        if requested is not True:
            return 'ignored'
        if self.busy:
            return 'busy'
        if (panel is None or panel is not self._panel
                or type(source) is not SkinSource or source._rows is not self._rows):
            return 'invalid'
        self._busy = True
        try:
            status = request_sources(source, self._details, requested=requested, episode=self._episode,
                                     local=local, supplied=supplied, cloud=cloud, picker=picker, scope=scope)
            if status == 'accepted':
                self._pending = source, source._return[0]
                self._details = self._episode = self._panel = None
            elif status != 'busy':
                try:
                    if (self._panel is not panel or not self._details._retained(self._rows)
                            or self._saved_pin is not None and (
                                not self._saved_pin.current(self._saved_pin.home)
                                or not self._rows._snapshot()._retains(self._saved_pin.list_id))):
                        raise PlaylistError('selection_lost')
                    if self._episode is not None and self._episode._read is None:
                        # Only this episode was retired. Redrawing it on the
                        # next key would also lose the current Search result.
                        self._episode = None
                        if self._shows_episode:
                            self._display_details(keep_pin=True)
                            self._saved_pin = None
                except PlaylistError:
                    # Drop private labels immediately. The request returns a
                    # source status, so report the lost focus on the next key.
                    self._clear()
                    self._state = 'selection_lost'
            return status
        finally:
            self._busy = False

    def take_focus(self, callbacks):
        """Only a matching delivered terminal event consumes the pending return."""
        if self._busy or not self.pending:
            return None
        source, handle = self._pending
        if callbacks is not handle or not handle.terminal_accepted or self._rows._dialog_lock.locked():
            return None
        self._pending = self._saved_pin = None
        return self._turn(self._return_from_video, source, handle)

    def _return_from_video(self, source, handle):
        return self._restore(source.take_focus(handle))
