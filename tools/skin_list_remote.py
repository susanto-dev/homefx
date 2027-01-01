"""Single-threaded My List navigation over a fabricated Home catalogue."""
from dataclasses import dataclass, replace
from weakref import ref

from tools.skin_artwork import Artwork, artwork
from tools.skin_home import HomeRows
from tools.skin_list_preview import preview_list
from tools.skin_playlists import PlaylistError
from tools.skin_reference import preview_reference
from tools.skin_row_picker import _correct_range
from tools.skin_search import _FILTERS
from tools.skin_unified_search import SearchResults, _Origin
from tools.skin_view import _plain


@dataclass(frozen=True, slots=True, repr=False)
class PreviewPage:
    """Display data only. Pinning uses the remote's own verified selection."""
    header: str
    owned: bool
    cards: tuple

    def __reduce__(self):
        raise TypeError('private_page')


@dataclass(frozen=True, slots=True, repr=False, weakref_slot=True)
class ListView:
    """Replace the whole screen on each result. Focus is relative to this page."""
    state: str
    control: int = 102
    labels: tuple = ()
    focus: int | None = None
    preview: PreviewPage | None = None
    page: int = 1
    matched: bool | None = None

    def __reduce__(self):
        raise TypeError('private_page')


def _valid_query(query):
    return type(query) is str and len(query) <= 128 and query.isprintable() and bool(query.strip())


def _label(row):
    visibility = 'Private' if row.private else 'Public'
    owner = ' · Yours' if row.owned else ''
    return f'{_plain(row.name)} · {_plain(row.creator)} · {visibility}{owner}'


def _reply(prompt, verify, labels, focus):
    try:
        answer = prompt(labels, focus)
    except Exception:
        answer = None
    verify()
    return answer


def _prompt_index(prompt, verify, labels, focus):
    answer = _reply(prompt, verify, labels, focus)
    return answer if type(answer) is int and 0 <= answer < len(labels) else None


def _pick_slice(prompt, verify, label, focus, start, count):
    """One correction within the last offered group. Always confirm a replacement."""
    for attempt in range(2):
        labels = tuple(label(i) for i in range(start, min(start + 10, count)))
        slot = focus - start
        answer = _reply(prompt, verify, labels, slot if 0 <= slot < len(labels) else 0)
        if type(answer) is int and 0 <= answer < len(labels):
            return start + answer, labels
        if attempt:
            break
        start = _correct_range(answer, start, count)
        if start is None:
            break
    return None, ()


def _title_slot(cards, focus, prompt, verify):
    """Choose one of up to twenty visible cards without losing focus on Back."""
    def label(index):
        kind, _, title = cards[index]
        return f"{index + 1} · {'Movie' if kind == 'movie' else 'Series'} · {title}"

    verify()
    count = len(cards)
    start = 0
    if count > 10:
        groups = ('Titles 1–10', f'Titles 11–{count}' if count > 11 else label(10))
        group = _prompt_index(prompt, verify, groups, focus // 10)
        if group is None:
            return None
        start = group * 10
        # The last singleton was explicitly labelled in the range prompt.
        if start and count == start + 1:
            return start
    return _pick_slice(prompt, verify, label, focus, start, count)[0]


def _pick_page(total, current, prompt, verify, *, compact=False):
    """Choose a one-based page of twenty items after the caller checks access."""
    def label(index):
        return f'Page {index + 1} · {index * 20 + 1}–{min(total, (index + 1) * 20)}'

    end = (total + 19) // 20
    if end <= 1:
        return None
    start = 0
    base, stop = start, end
    while end - start > 10:
        # Local search can span 500 pages. Keep the existing ten-page
        # grouping for smaller responses and list previews.
        step = 100 if end - start > 100 else 10
        labels = tuple(label(i) if compact and i + 1 == end else f'Pages {i + 1}–{min(i + step, end)}'
                       for i in range(start, end, step))
        focus = (current - 1 - start) // step if start < current <= end else 0
        group = _prompt_index(prompt, verify, labels, focus)
        if group is None:
            return None
        start += group * step
        end = min(end, start + step)
        if step == 100:
            # A correction stays inside this hundred, even for a short tail.
            base, stop = start, end
    if compact and end == start + 1:
        return end
    index, _ = _pick_slice(prompt, verify, lambda i: label(base + i), current - base - 1,
                           start - base, stop - base)
    return None if index is None else base + index + 1


class _PreviewOrigin(_Origin):
    """Only this list may supply metadata, even for a title found elsewhere."""

    __slots__ = ()

    def read(self, rows, details=None):
        owner = self.check(rows, details)
        row = owner._entries[owner._index]
        # Within one revision a list can only disappear. Recheck its exact
        # header around every return, without rescanning its filtered page.
        visible = rows._read(lambda source: source.get(row.id))
        self.check(rows, details)
        if (visible != row or owner._kind() != _FILTERS[self.control]
                or owner._page != self.local_page or owner._query != self.query):
            raise PlaylistError('selection_lost')
        return self.display()

    def lookup(self, rows, fixture, *, page=1, browse=False):
        raise PlaylistError('invalid_search')


class ListRemote:
    """Down enters the XML filters, then the headers. Select previews one list.

    Left and Right step ten headers or one preview page. Back reopens the
    same header by ID. Reopen it in My List to return to the last preview
    position. Only an explicit pin can stage a local Home edit.
    """

    def __init__(self, rows):
        if type(rows) is not HomeRows:
            raise PlaylistError('invalid_home')
        self._rows = rows
        self._control = 102
        self._busy = False
        self._preview_only = False
        self._clear()

    @classmethod
    def for_search(cls, rows, query, control):
        """Open a preview-only search. Leaving the results ends this interaction."""
        filters = {103: 301, 401: 301, 402: 302, 403: 303}
        if type(control) is not int or control not in filters or not _valid_query(query):
            raise PlaylistError('invalid_search')
        remote = cls(rows)
        remote._preview_only = True
        remote._revision = rows.revision
        remote._query = query
        remote._control = filters[control]
        return remote

    def __reduce__(self):
        raise TypeError('noncopyable_remote')

    def _clear(self):
        if self._preview_only:
            self._rows = None
        self._reference = None
        self._query = ''
        self._revision = None
        self._return_id = self._return_preview = None
        self._entries = self._labels = ()
        self._header_control = None
        self._remaining = self._index = 0
        self._clear_preview()
        self._page = 0

    def _clear_preview(self):
        self._current = self._selected = None
        self._preview = self._cards = self._display = self._focused_view = None
        self._focus = None
        self._reset_find()

    def _reset_find(self):
        self._needle = self._matched = None
        self._first_hit = self._last_hit = self._prior_hit = ()
        self._backward = False
        self._alternate_offset = None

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

    def find(self, query):
        """Submit completed name or creator text from My List filters or headers.

        Back from the matches clears the text and returns to the same filter.
        """
        if not _valid_query(query):
            raise PlaylistError('invalid_query')
        return self._run('find', query=query)

    def find_title(self, query):
        """Focus a title in the open preview. Repeat the same text for the next hit.

        A miss retains the page and slot with matched=False. Nothing is pinned,
        opened or transmitted. Leave the preview to discard the local query.
        """
        return self._run('find_title', query=query)

    def find_next(self):
        """Advance a successful Find in this preview without another text submission."""
        return self._run('find_next')

    def find_previous(self):
        """Step back within the successful preview Find, wrapping to its last hit."""
        return self._run('find_previous')

    def pick_title(self, prompt):
        """Move within a My List preview without pinning or opening details."""
        return self._run('pick_title', prompt=prompt)

    def filter_preview(self, control):
        """Switch All, Movies or Shows inside the current My List preview.

        Keep the same list and name query. A hidden title leaves focus
        unset. An empty destination filter cannot select a different list.
        """
        return self._run('filter_preview', control=control)

    def _checked_header(self, row, previous=None):
        if self._rows.revision is not self._revision:
            return None
        visible = self._rows._read(lambda source: source.get(row.id))
        if visible is None or visible is previous or visible is row:
            return visible
        # Public references keep a detached, plain-text header.
        header = replace(visible, name=_plain(visible.name)) if self._reference is not None else visible
        return visible if header == row else None

    def _pick_title(self, prompt):
        """Focus an explicit slot on this preview. Preserve Find on cancel."""
        preview = self._preview
        row = self._entries[self._index]

        def verify():
            if preview is not self._preview or self._checked_header(row) is None:
                raise PlaylistError('selection_lost')

        slot = _title_slot(self._cards, self._focus or 0, prompt, verify)
        if slot is None:
            return False
        self._focus = slot
        self._reset_find()
        return True

    def _select_match(self, control):
        """Enter Search details only from a successful Find or explicit title choice."""
        if not self._preview_only or self._focus is None or self._matched is False:
            return None
        preview = self._preview
        row = self._entries[self._index]
        if (self._rows.revision is not self._revision or preview._revision is not self._revision
                or preview._list_id != row.id or preview._kind != _FILTERS[control]
                or preview._page != self._page):
            raise PlaylistError('selection_lost')
        items = self._rows._read(lambda source: source.preview(row.id, preview._kind, page=self._page))
        if items is None or self._matched and self._needle not in items[self._focus].title.casefold():
            raise PlaylistError('selection_lost')
        self._focused_view = None
        self._current = _PreviewOrigin(self._revision, control, self._query, self._page,
                                       items=items, session=ref(self))
        page = SearchResults(self._current, preview.cards)
        return page.select(self._rows, *preview.cards[self._focus][:2])

    def _return_match(self, page, index):
        if (page._origin is not self._current or index != self._focus
                or page.cards != self._preview.cards or page._origin.check(self._rows) is not self):
            raise PlaylistError('selection_lost')
        self._current = self._selected = None
        return self._show_preview(self._preview, self._page)

    def open_reference(self, reference):
        """Explicit synthetic input on the Public filter. Never fetch or save it."""
        return self._run('reference', query=reference)

    def pin(self, preview):
        """Accept only the currently displayed preview, once per explicit choice."""
        return self._run('pin', preview)

    def jump_menu(self, prompt):
        """Jump between matching headers or within the current preview."""
        if self._page:
            return self.pick_page(prompt)
        return self._run('pick_header', prompt=prompt)

    def pick_page(self, prompt):
        """From a preview, ask prompt(labels, focus) for a zero-based choice."""
        return self._run('pick_page', prompt=prompt)

    def _run(self, key, preview=None, *, query=None, prompt=None, control=None):
        if self._busy or self._current is not None:
            return ListView('busy')
        if self._rows is None:
            return ListView('closed')
        self._busy = True
        try:
            if key == 'pin':
                if self._preview_only or preview is None or preview is not self._display:
                    return ListView('invalid')
                self._preview.pin(self._rows)
                self._revision = self._rows.revision
                self._clear_preview()
                return ListView('pinned', self._control)
            if self._revision is not None and self._revision is not self._rows.revision:
                raise PlaylistError('stale')
            if key == 'filter_preview':
                if (self._preview_only or self._display is None or self._control not in (301, 302, 303)
                        or type(control) is not int or control not in (301, 302, 303)):
                    return ListView('invalid')
                return self._filter_preview(control)
            if key == 'pick_title':
                if (self._preview_only or self._display is None or not self._cards
                        or not callable(prompt)):
                    return ListView('invalid')
                if not self._rows._dialog_lock.acquire(blocking=False):
                    return ListView('busy')
                try:
                    self._pick_title(prompt)
                    return self._preview_view()
                finally:
                    self._rows._dialog_lock.release()
            if key in ('find_next', 'find_previous'):
                if self._display is None or not self._matched:
                    return ListView('invalid')
                return self._find_title(self._needle, previous=key == 'find_previous')
            if key == 'find_title':
                if self._display is None or not _valid_query(query):
                    return ListView('invalid')
                return self._find_title(query.strip().casefold())
            if key == 'pick_header':
                if not self._entries or not callable(prompt):
                    return ListView('invalid')
                return self._pick_header(prompt)
            if key == 'reference':
                if self._preview_only or self._control != 304 or self._entries:
                    return ListView('invalid')
                result = preview_reference(self._rows, query)
                if result.state not in ('ready', 'empty'):
                    return ListView(result.state, self._control)
                # Only a validated reference enters this transient session.
                # Keep its page choices separate from ordinary header browsing.
                self._reference = query
                self._revision = result._revision
                self._entries = (result._row,)
                return self._show_preview(result, 1)
            if key == 'pick_page':
                if self._display is None or not callable(prompt):
                    return ListView('invalid')
                return self._open(key, prompt)
            if key == 'find':
                if self._preview_only or self._control == 102 or self._page:
                    return ListView('invalid')
                self._clear()
                self._query = query
                return self._headers()
            if not self._entries:
                return self._menu(key)
            if self._page:
                if key != 'back':
                    return self._open(key)
                if self._reference is not None:
                    self._clear()
                    return ListView('filter', self._control)
                if not self._preview_only and self._display is not None and self._matched is not False:
                    # Retain coordinates only, never a Find query or old
                    # display. The same revision owns the filtered order.
                    identity = self._cards[self._focus][:2] if self._focus is not None else None
                    self._return_preview = self._entries[self._index].id, self._page, self._focus, identity
                self._page = 0
                self._clear_preview()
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
        if self._preview_only and key not in ('down', 'select'):
            self._clear()
            return ListView('filter', self._control)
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

    def _leaving_header(self):
        if self._preview_only and self._entries and not self._page:
            return self._entries[self._index].id
        return None

    def _load_headers(self):
        # Count before filtering. A withdrawal during the read may cause an
        # extra refresh on the next key, but can never bless a stale tuple.
        self._remaining = self._rows._snapshot()._remaining()
        visibility = {304: 'public', 305: 'private'}.get(self._control, 'all')
        entries = self._rows.playlists(self._query, visibility=visibility)
        if self._control == 302:
            entries = tuple(row for row in entries if row.movies)
        elif self._control == 303:
            entries = tuple(row for row in entries if row.shows)
        selected = self._entries[self._index].id if self._entries else self._return_id
        self._return_id = None
        if selected is not None:
            self._index = next((i for i, row in enumerate(entries) if row.id == selected), None)
            if self._index is None:
                raise PlaylistError('selection_lost')
        self._revision = self._rows.revision
        self._header_control = self._control
        self._entries = entries
        self._labels = ()

    def _headers(self, key=None):
        # Within one Home revision this immutable catalogue can only shrink.
        # Keep both profile probes even when the visible page hasn't changed.
        if (not self._entries or self._header_control != self._control
                or self._rows._read(lambda source: source._checked_remaining()) != self._remaining):
            self._load_headers()
        if not self._entries:
            self._clear()
            return ListView('empty', self._control)
        if self._index == 0 and key == 'up':
            self._clear()
            return ListView('filter', self._control)
        step = {'up': -1, 'down': 1, 'left': -10, 'right': 10}.get(key, 0)
        index = max(0, min(self._index + step, len(self._entries) - 1))
        page = index // 10
        if not self._labels or page != self._index // 10:
            start = page * 10
            self._labels = tuple(_label(row) for row in self._entries[start:start + 10])
        if index != self._index:
            self._return_preview = None
        self._index = index
        return self._display_headers()

    def _display_headers(self):
        page, focus = divmod(self._index, 10)
        return ListView('list', self._control, self._labels, focus, page=page + 1)

    def _pick_header(self, prompt):
        # The displayed order must survive each prompt. Never interpret
        # a reply against a shorter list, even after an unrelated removal.
        def verify():
            if (self._rows.revision is not self._revision
                    or self._rows._read(lambda source: source._checked_remaining()) != self._remaining):
                raise PlaylistError('selection_lost')

        verify()
        count = len(self._entries)
        start = 0
        if count > 10:
            groups = tuple(f'Lists {i + 1}–{min(i + 10, count)}' for i in range(0, count, 10))
            group = _prompt_index(prompt, verify, groups, self._index // 10)
            if group is None:
                return self._display_headers()
            start = group * 10
        selected, labels = _pick_slice(prompt, verify, lambda i: _label(self._entries[i]),
                                       self._index, start, count)
        if selected is not None:
            if selected != self._index:
                self._return_preview = None
            self._index = selected
            self._labels = labels
        return self._display_headers()

    def _kind(self):
        return {302: 'movie', 303: 'show'}.get(self._control, 'all')

    def _filter_preview(self, control):
        row = self._entries[self._index]
        if (control == self._control or control == 302 and not row.movies
                or control == 303 and not row.shows):
            if self._checked_header(row) is None:
                raise PlaylistError('selection_lost')
            return self._preview_view()

        focus = self._focus if self._matched is not False else None
        card = self._preview.cards[focus] if focus is not None else None
        # A title can belong to just two media filters: All and its kind.
        # Within this revision its position in either order cannot change.
        alternate = self._alternate_offset
        self._control = control
        # Only this row is visible. The page read checks its access.
        # Re-anchor the header menu by ID on Back if its filter changed.
        self._clear_preview()
        page = 1
        if card is not None and self._kind() in ('all', card[0]):
            if alternate is None:
                offset = self._rows._read(lambda source: source._preview_offset(row, self._kind(), card[:2]))
            else:
                if self._rows._read(lambda source: source.get(row.id)) is not row:
                    raise PlaylistError('selection_lost')
                offset = alternate
            self._alternate_offset = (self._page - 1) * 20 + focus
            page, self._focus = divmod(offset, 20)
            page += 1
        return self._load_preview(page)

    def _find_title(self, needle, *, previous=False):
        row = self._entries[self._index]
        if needle != self._needle:
            self._reset_find()

        def lookup(source):
            match = source._preview_previous if previous else source._preview_match
            return match(row, self._kind(), needle, self._last_hit)

        # Reversing the last step crosses the same gap in this immutable
        # order. Returning to the same hit also proves it is the only one.
        # Retain just its two offsets and still verify access on every key.
        if self._prior_hit and (previous != self._backward or self._prior_hit == self._last_hit):
            if self._checked_header(row) is None:
                raise PlaylistError('selection_lost')
            hit = self._prior_hit
        else:
            hit = self._rows._read(lookup)
        # Previous wraps in the catalogue. An empty reverse result cannot
        # belong to the unchanged row that supplied the current hit.
        if hit is None or previous and not hit:
            raise PlaylistError('selection_lost')
        # Positions are valid only within this guarded preview. At the end
        # wrap directly to the first hit without reading its prefix again.
        self._first_hit = self._first_hit or hit
        self._prior_hit = self._last_hit
        self._backward = previous
        self._last_hit = hit or self._first_hit
        self._matched = bool(self._last_hit)
        if self._matched:
            self._needle = needle
            # Find in Movies or Shows already located the mixed-list slot.
            self._alternate_offset = self._last_hit[0] if self._kind() != 'all' else None
            page, self._focus = divmod(self._last_hit[1], 20)
            if page + 1 != self._page:
                return self._load_preview(page + 1)
        return self._preview_view()

    def _open(self, key, prompt=None):
        row = self._entries[self._index]
        kind = self._kind()
        count = {'movie': row.movies, 'show': row.shows, 'all': row.movies + row.shows}[kind]
        if key == 'select' and not self._page and self._return_preview is not None:
            list_id, page, focus, identity = self._return_preview
            self._return_preview = None
            if row.id != list_id:
                raise PlaylistError('selection_lost')
            self._focus = focus
            view = self._load_preview(page)
            if focus is not None and (focus >= len(self._cards) or self._cards[focus][:2] != identity):
                raise PlaylistError('selection_lost')
            return view
        if key == 'pick_page':
            def verify():
                visible = self._rows._read(lambda source: source.get(row.id))
                if (visible is None or self._rows.revision is not self._revision
                        or self._reference is not None and (visible.private or visible.creator != row.creator)):
                    raise PlaylistError('selection_lost')

            verify()
            page = _pick_page(count, self._page, prompt, verify)
            if page is None or page == self._page:
                return self._preview_view()
        else:
            step = {'left': -1, 'right': 1}.get(key, 0)
            page = max(1, min(self._page + step, (count + 19) // 20))
        if page == self._page and self._preview is not None:
            # One immutable row within the same revision. A held arrow
            # must still notice withdrawal, but need not reopen its page.
            if self._checked_header(row) is None:
                raise PlaylistError('selection_lost')
            self._display = None
            return self._preview_view()
        if page != self._page:
            self._focus = None
            self._reset_find()
        return self._load_preview(page)

    def _load_preview(self, page):
        if self._reference is not None:
            result = preview_reference(self._rows, self._reference, self._kind(), page=page)
        else:
            result = preview_list(self._rows, self._entries[self._index].id, self._kind(), page=page)
        if result.state not in ('ready', 'empty'):
            raise PlaylistError('selection_lost')
        return self._show_preview(result, page)

    def _preview_cards(self, result):
        if self._reference is not None:
            return tuple((card.kind, card.id, card.title) for card in result.cards)
        return result.cards

    def _show_preview(self, result, page):
        self._cards = self._preview_cards(result)
        self._page = page
        self._preview = result
        self._display = None
        return self._preview_view()

    def _preview_view(self):
        # Keep the original immutable tuple for prompts, independent of
        # the caller's display. Retire a replaced display before reuse.
        owned = self._entries[self._index].owned
        if (self._display is None or self._display.cards is not self._cards
                or self._display.header is not self._preview.header or self._display.owned is not owned):
            self._display = PreviewPage(self._preview.header, owned, self._cards)
        view = ListView('preview', self._control, focus=self._focus, preview=self._display,
                        page=self._page, matched=self._matched)
        focused = self._focus is not None and self._matched is not False
        self._focused_view = view if focused else None
        return view

    def _can_decorate(self, view):
        return not self._busy and view is not None and view is self._focused_view

    def artwork(self, view, *, read, cancelled, viewport=None, featured=False):
        """Decorate only a My List title selected by Find or the title picker."""
        if self._busy:
            return Artwork('busy')
        if self._rows is None:
            return Artwork('closed')
        if not self._can_decorate(view):
            return Artwork('stale')
        if not self._rows._dialog_lock.acquire(blocking=False):
            return Artwork('busy')
        try:
            return self._preview_artwork(view, read, cancelled, viewport, featured)
        finally:
            self._rows._dialog_lock.release()

    def _preview_artwork(self, view, read, cancelled, viewport, featured):
        """My List or Search owns the dialog lock. Never use display IDs."""
        row = self._entries[self._index]

        checked = None

        def current():
            nonlocal checked
            if view is not self._focused_view:
                return False
            # Probe access after every callback. Only reuse the comparison
            # with this immutable header during this one artwork pass.
            checked = self._checked_header(row, checked)
            return checked is not None

        self._busy = True
        try:
            return artwork(self._cards, self._focus, read, cancelled, current,
                           viewport=viewport, featured=featured)
        finally:
            self._busy = False
