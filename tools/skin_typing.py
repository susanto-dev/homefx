"""Coalesce text edits for the offline Search tab on one UI thread."""
from dataclasses import replace
from weakref import ref

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError
from tools.skin_search import _FILTERS
from tools.skin_search_session import SearchSession, _focused_page
from tools.skin_unified_search import _Origin, _local_result, local_search


class _TypedOrigin(_Origin):
    """Keep a local details return tied to the edit that produced its cards."""

    __slots__ = ()

    def read(self, rows, details=None):
        owner = self.check(rows, details)
        previous = owner._selected
        # A catalogue cannot gain or replace a list. If both profile
        # probes keep every row, the already projected page is exact.
        # A withdrawal can change aliases or order, so read it afresh.
        count, result = owner._projection
        remaining = rows._read(lambda source: source._checked_remaining())
        if remaining != count:
            self.check(rows, details)
            owner._order = owner._all_order = None
            result = super().read(rows, details)
        # Local membership checks can pump another edit or a cancellation.
        self.check(rows, details)
        if owner._selected is not previous:
            raise PlaylistError('stale')
        if remaining != count and rows._snapshot()._remaining() == remaining:
            # Reuse the newly verified private page for later card probes
            # and Back. A shorter query may now reveal different neighbours.
            owner._prefix_length = None
            owner._projection = owner._session._projection = remaining, result
        return replace(result, _origin=self)

    def lookup(self, rows, fixture, *, page=1, browse=False):
        # Only the controller can tie a response to the next keyboard edit.
        raise PlaylistError('invalid_search')


class _TypedSession(SearchSession):
    """Route result-level Back through the current keyboard interaction."""

    __slots__ = ('_tab', '_projection')

    def __init__(self, local, tab):
        super().__init__(local)
        self._tab = ref(tab)
        self._projection = tab._projection

    def close(self):
        self._projection = None
        super().close()

    def _read_local(self, rows):
        # Only the controller has an independently held local page. Never
        # trust cards passed to a standalone SearchSession for this shortcut.
        local = self._local
        local.check(rows)
        count, page = self._projection
        if count == rows._snapshot()._remaining():
            remaining = rows._read(lambda source: source._checked_remaining())
            if self._local is None:
                raise PlaylistError('stale')
            if remaining == count:
                return page
        return local.read(rows)

    def _back_from_page(self, rows):
        tab = self._tab()
        if tab is None or tab._session is not self or rows is not tab._rows:
            raise PlaylistError('stale')
        return tab.back()


def _refine(previous, pending, control, query, prefix_length):
    """A narrower literal cannot add matches, even after a miss.

    Track only the length of a prefix that produced the same first page.
    Backspace can return as far as that prefix without losing any cards.
    A dropped name might have a later alias, or another card might move
    into the page. Either requires a fresh search.
    """
    if previous is not None:
        count, page = previous
        if page.page != 1 or page.control != control:
            return None
        text, items = page.query, page._items
    elif pending is not None and pending[0] == control and pending[3] is not None:
        # More than one edit can arrive before the next idle turn. Only
        # carry forward a proof that survived every intervening edit.
        _, text, _, (count, items, prefix_length) = pending
    else:
        return None
    needle = query.strip().casefold()
    proven = text.strip().casefold()[:prefix_length]
    if proven in needle and all(needle in item.title.casefold() for item in items):
        # A prepended word can move the proven text away from the start.
        # In that case the next correction must keep the full new literal.
        return count, items, len(proven) if needle.startswith(proven) else None
    return None


class TypingSearch:
    """Queue edits, then flush once per UI turn. Each edit clears the screen.

    Render only returned pages. Use this controller for Search Trakt, browsing
    its response and Back. Exit with cancel and discard all displayed snapshots
    on error. No timer, background worker or saved text.
    """

    def __init__(self, rows):
        if type(rows) is not HomeRows:
            raise PlaylistError('invalid_search')
        self._rows = rows
        self._revision = rows.revision
        self._pending = self._session = self._prefix_length = None
        self._current = self._selected = self._projection = self._order = self._all_order = None
        self._busy = False

    def __reduce__(self):
        raise TypeError('noncopyable_search')

    def cancel(self):
        if self._session is not None:
            self._session.close()
        self._pending = self._session = self._prefix_length = None
        self._current = self._selected = self._projection = self._order = self._all_order = None

    def edit(self, control, query):
        """Replace the single queued input. Blank text and keyboard exit clear it."""
        previous, pending, length = self._projection, self._pending, self._prefix_length
        self.cancel()
        if query is None:
            return
        if (type(query) is not str or len(query) > 128 or not query.isprintable()
                or type(control) is not int or control not in _FILTERS):
            raise PlaylistError('invalid_search')
        if query.strip():
            self._pending = (control, query, 1, _refine(previous, pending, control, query, length))

    def local_page(self, page):
        """Move through local results while keeping the current text and filter."""
        current = self._current
        if current is None or type(page) is not int or not 1 <= page <= 500:
            raise PlaylistError('invalid_search')
        current.check(self._rows)
        if page == current.local_page:
            # Returning from a list preview. Retire the old selection even
            # if the original, immutable local page is still accurate.
            count, result = self._projection
            self._busy = True
            try:
                remaining = self._rows._read(lambda source: source._checked_remaining())
            except PlaylistError:
                if current is self._current:
                    self.cancel()
                raise
            finally:
                self._busy = False
            current.check(self._rows)
            if remaining == count:
                self.cancel()
                return self._publish_local(result, count)
        self.cancel()
        self._pending = (current.control, current.query, page, None)
        return self.flush()

    def _probe_local_page(self, page):
        """Keep the current local origin on a miss. The remote checks withdrawals."""
        current = self._current
        current.check(self._rows)
        self._busy = True
        try:
            order = self._order
            count = self._projection[0] if order is not None else self._rows._snapshot()._remaining()
            # Jumping straight to the catalogue limit already requires a
            # full scan. Retain its order for Find, unlike early first jumps.
            if order is None and (count <= 1 or page == 1 or (current.local_page == 1 and page < 500)):
                result = local_search(self._rows, current.control, current.query, page=page)
            else:
                if order is None or not order.complete and len(order.titles) < page * 20:
                    order = self._rows._read(lambda source: source._browse_order(
                        current.query, _FILTERS[current.control], page))
                else:
                    self._rows._read(lambda source: source._checked_remaining())
            if current is not self._current or self._rows._snapshot()._remaining() != count:
                raise PlaylistError('stale')
            if order is not None:
                items = order.titles[(page - 1) * 20:page * 20]
                result = _local_result(self._rows, current.control, current.query, page, items)
            if not result.cards:
                return None
            all_order = self._all_order
            self.cancel()
            self._order, self._all_order = order, all_order
            return self._publish_local(result, count)
        finally:
            self._busy = False

    def _filter_local_card(self, control, card, count):
        """Reuse an already complete mixed order only within this literal search."""
        current = self._current
        current.check(self._rows)
        kind = _FILTERS[control]
        mixed = self._order if _FILTERS[current.control] == 'all' else self._all_order
        if mixed is not None and mixed.complete and self._projection[0] == count:
            # Movie and show identities are disjoint. Filtering the final
            # alias-aware order preserves first appearance and matching name.
            self._rows._read(lambda source: source._checked_remaining())
            order = mixed if kind == 'all' else replace(
                mixed, titles=tuple(item for item in mixed.titles if item.kind == kind))
        elif card is None:
            # An excluded title needs just the first page. Never expand an
            # incomplete prefix just to support a possible later switch.
            self.edit(control, current.query)
            result = self.flush()
            if result is None or self._rows._snapshot()._remaining() != count:
                raise PlaylistError('stale')
            return result
        else:
            mixed = None
            limit = 500 if kind == 'all' else current.local_page
            order = self._rows._read(lambda source: source._browse_order(current.query, kind, limit))
        current.check(self._rows)
        if self._rows._snapshot()._remaining() != count:
            raise PlaylistError('stale')
        page = _focused_page(order.titles, card) if card is not None else 1
        result = _local_result(self._rows, control, current.query, page, order.titles[(page - 1) * 20:page * 20])
        self.cancel()
        self._order = order
        self._all_order = mixed if kind != 'all' else None
        return self._publish_local(result, count)

    def _publish_local(self, result, count, *, prefix_length=None):
        self._prefix_length = prefix_length
        self._projection = count, result
        # Keep the original local query for Back. The displayed page has
        # a shorter lifetime and expires as soon as focus leaves local search.
        self._session = _TypedSession(result, self)
        self._current = _TypedOrigin(self._revision, result.control, result.query,
                                     result.page, session=ref(self))
        return replace(result, _origin=self._current)

    def flush(self):
        """Issue at most one local search. Input during probes waits for the next turn."""
        pending = self._pending
        if pending is None or self._busy:
            return None
        if self._rows.revision is not self._revision:
            self.cancel()
            raise PlaylistError('stale')
        self._busy = True
        try:
            count = self._rows._snapshot()._remaining()
            control, query, page, prefix = pending
            result = prefix_length = None
            if prefix is not None and prefix[0] == count:
                # The snapshot only shrinks. A withdrawal in either probe
                # requires a fresh projection under its own access checks.
                remaining = self._rows._read(lambda source: source._checked_remaining())
                if pending is not self._pending:
                    return None
                if remaining == count:
                    result = _local_result(self._rows, control, query, page, prefix[1])
                    prefix_length = prefix[2]
            if result is None:
                result = local_search(self._rows, control, query, page=page)
            if pending is not self._pending:
                return None
            self._pending = None
            return self._publish_local(result, count, prefix_length=prefix_length)
        except PlaylistError:
            self.cancel()
            raise
        finally:
            self._busy = False

    def search_trakt(self, fixture):
        """Only a completed local page can start one explicit fixture lookup."""
        if self._busy or self._current is None:
            raise PlaylistError('invalid_search')
        self._current = self._selected = self._projection = self._order = self._all_order = None
        self._prefix_length = None
        return self._browse(SearchSession.search_trakt, fixture)

    def jump(self, page):
        return self._browse(SearchSession.jump, page)

    def next_page(self):
        return self._browse(SearchSession.next_page)

    def previous_page(self):
        return self._browse(SearchSession.previous_page)

    def change_filter(self, control):
        """Filter the current fixture response. For local edits use edit."""
        return self._browse(SearchSession.change_filter, control)

    def _filter_response_card(self, control, card):
        """Use only the titles already in the explicit response."""
        return self._browse(SearchSession._move, control, 1, card)

    def back(self):
        """Leave the synthetic response for fresh local matches, or exit Search."""
        if self._busy or self._current is not None or self._session is None:
            self.cancel()
            return None
        return self._browse(SearchSession.back)

    def _browse(self, action, *args):
        session = self._session
        if self._busy or self._current is not None or session is None:
            raise PlaylistError('invalid_search')
        self._busy = True
        try:
            count = self._rows._snapshot()._remaining()
            result = action(session, self._rows, *args)
            return self._publish_local(result, count) if result.source == 'local' else result
        except PlaylistError:
            # A nested edit closes this session. Preserve the newer queued text.
            if session is self._session:
                self.cancel()
            raise
        finally:
            self._busy = False
