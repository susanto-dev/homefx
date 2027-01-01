"""One transient Search tab over a local catalogue and explicit Trakt fixtures.

Discard the whole view on error or exit. No query history, network or Kodi
calls. Only search_trakt examines a fixture, never typing, focus or Back.
"""
from dataclasses import dataclass, field
from weakref import ReferenceType

from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistError, Title, _identifier
from tools.skin_search import _FILTERS, _matches
from tools.skin_view import _plain


def _trakt_page(fixture, query, control, page):
    """Validate the hidden tail. A browsing session requests all matches once."""
    needle, kind = query.strip().casefold(), _FILTERS[control]
    skip = 0 if page is None else (page - 1) * 20
    limit = len(fixture) if page is None else 20
    seen, selected = set(), []
    for item in fixture:
        if type(item) is not Title or (item.kind, item.id) in seen:
            raise PlaylistError('invalid_fixture')
        seen.add((item.kind, item.id))
        if (len(selected) == limit or kind != 'all' and item.kind != kind
                or needle not in item.title.casefold()):
            continue
        if skip:
            skip -= 1
        else:
            selected.append(item)
    return tuple(selected)


@dataclass(frozen=True, slots=True, repr=False)
class _Origin:
    revision: object
    control: int
    query: str
    local_page: int
    trakt_page: int = 0
    items: tuple = ()
    local_control: int | None = None
    session: ReferenceType | None = field(default=None, compare=False)

    def __reduce__(self):
        raise TypeError('noncopyable_search')

    def check(self, rows, details=None):
        """A page or panel must not retain the whole response or outlive its owner."""
        if type(rows) is not HomeRows or rows.revision is not self.revision:
            raise PlaylistError('stale')
        if self.session is None:
            return None
        owner = self.session()
        if (owner is None or owner._busy or owner._current is not self
                or details is not None and owner._selected is not details):
            raise PlaylistError('stale')
        return owner

    def lookup(self, rows, fixture, *, page=1, browse=False):
        self.check(rows)
        if self.trakt_page:
            raise PlaylistError('invalid_search')
        if (type(fixture) is not tuple or len(fixture) > 2000
                or type(page) is not int or not 1 <= page <= 100):
            raise PlaylistError('invalid_fixture')
        control = 401 if browse else self.control
        items = None

        def project():
            # A local withdrawal can repeat the projection during a profile
            # check. The public fixture does not depend on local membership.
            nonlocal items
            if items is None:
                items = _trakt_page(fixture, self.query, control, None if browse else page)
            return items

        return rows._read(lambda source: source._read(project))

    def trakt_result(self, control, page, items, *, session=None):
        return _Origin(self.revision, control, self.query, self.local_page, page, items,
                       self.control, session).display()

    def read(self, rows, details=None):
        if not self.trakt_page:
            self.check(rows, details)
            return local_search(rows, self.control, self.query, page=self.local_page)
        self._check_response(rows, details)
        return self.display()

    def _check_response(self, rows, details):
        owner = self.check(rows, details)
        # Public metadata is fixed for this rehearsal, the active profile isn't.
        # A profile probe can pump another selection, page change or exit.
        selected = owner._selected if owner is not None else None
        rows._read(lambda source: source._checked_remaining())
        self.check(rows)
        if owner is not None and owner._selected is not selected:
            raise PlaylistError('stale')

    def _response_card(self, index, item):
        owner = self.session() if type(self) is _Origin and self.trakt_page and self.session is not None else None
        if owner is None or owner._current is not self:
            # First display, or a standalone response with no session.
            return item.kind, item.id, _plain(item.title)
        if len(self.items) != len(owner._response_labels):
            raise PlaylistError('selection_lost')
        raw, card = owner._response_labels[index]
        if (type(item) is not Title or item.title is not raw
                or item.kind is not card[0] or item.id is not card[1]):
            raise PlaylistError('selection_lost')
        return card

    def display(self):
        cards = tuple(self._response_card(i, item) for i, item in enumerate(self.items))
        return SearchResults(self, cards, self.items)


@dataclass(frozen=True, slots=True, repr=False)
class SearchResults:
    _origin: _Origin
    cards: tuple
    _items: tuple = field(default=(), compare=False)

    def __reduce__(self):
        raise TypeError('noncopyable_search')

    @property
    def query(self):
        return self._origin.query

    @property
    def control(self):
        return self._origin.control

    @property
    def page(self):
        return self._origin.trakt_page or self._origin.local_page

    @property
    def source(self):
        return 'trakt' if self._origin.trakt_page else 'local'

    def search_trakt(self, rows, fixture, *, page=1):
        """Explicit lookup from local results, including a miss. None cancels."""
        origin = self._origin
        if fixture is None and not origin.trakt_page:
            return origin.read(rows)
        items = origin.lookup(rows, fixture, page=page)
        return origin.trakt_result(self.control, page, items)

    def back(self, rows):
        """Leave Trakt for the fresh local page or end a local search."""
        if not self._origin.trakt_page:
            return None
        owner = self._origin.check(rows)
        if owner is not None:
            return owner._back_from_page(rows)
        return local_search(rows, self._origin.local_control, self.query, page=self._origin.local_page)

    def select(self, rows, kind, title_id):
        """Open an exact visible result only after rechecking the original page."""
        if type(kind) is not str or kind not in ('show', 'movie') or not _identifier(title_id):
            raise PlaylistError('selection_lost')
        if (type(self.cards) is not tuple or not 1 <= len(self.cards) <= 20
                or not all(type(card) is tuple and len(card) == 3 and type(card[0]) is str
                           and _identifier(card[1]) and type(card[2]) is str for card in self.cards)):
            raise PlaylistError('selection_lost')
        current = self._origin.read(rows)
        if current.cards != self.cards:
            raise PlaylistError('selection_lost')
        label = current.cards[current._index(kind, title_id)][2]
        details = SearchDetails(self._origin, kind, title_id, label, rows._snapshot()._remaining())
        owner = self._origin.check(rows)
        if owner is not None:
            owner._selected = details
        return details

    def _index(self, kind, title_id):
        for index, card in enumerate(self.cards):
            if card[:2] == (kind, title_id):
                return index
        raise PlaylistError('selection_lost')


@dataclass(frozen=True, slots=True, repr=False)
class SearchDetails:
    _origin: _Origin
    _kind: str
    _title_id: int
    _label: str
    _remaining: int

    def __reduce__(self):
        raise TypeError('noncopyable_details')

    @property
    def _revision(self):
        return self._origin.revision

    def _retained(self, rows):
        """Local veto after a final callback. A list withdrawal can reorder local matches."""
        try:
            self._origin.check(rows, self)
        except PlaylistError:
            return False
        catalogue = rows._snapshot()
        return (catalogue._retains_all({})
                and (bool(self._origin.trakt_page) or catalogue._remaining() == self._remaining))

    def _check_identity(self):
        if type(self._kind) is not str or not _identifier(self._title_id):
            raise PlaylistError('selection_lost')

    def _check_label(self, label):
        if type(self._label) is not str or label != self._label:
            raise PlaylistError('selection_lost')

    def return_focus(self, rows):
        """Back to this query, filter, source, page and exact title or fail closed."""
        self._check_identity()
        result = self._origin.read(rows, self)
        index = result._index(self._kind, self._title_id)
        self._check_label(result.cards[index][2])
        return result, index

    def _focused_item(self, rows):
        """Recheck the page, but format only the visible standalone local title."""
        origin = self._origin
        if type(origin) is not _Origin or origin.session is not None or origin.trakt_page:
            # Typed searches, list previews and responses have their own
            # page and selection lifetime checks.
            result, index = self.return_focus(rows)
            return result.cards[index], result._items[index]
        self._check_identity()
        origin.check(rows, self)
        pairs = _matches(rows, origin.control, origin.query, origin.local_page, memberships=False)
        for item, _ in pairs:
            if item.kind == self._kind and item.id == self._title_id:
                label = _plain(item.title)
                self._check_label(label)
                return (item.kind, item.id, label), item
        raise PlaylistError('selection_lost')

    def card(self, rows):
        if self._origin.trakt_page:
            # Source grants need only the selected identity. Recheck the
            # response and its owner every time, but leave neighbouring
            # labels for a full return to the page.
            self._check_identity()
            self._origin._check_response(rows, self)
            for index, item in enumerate(self._origin.items):
                if item.kind == self._kind and item.id == self._title_id:
                    card = self._origin._response_card(index, item)
                    self._check_label(card[2])
                    return card
            raise PlaylistError('selection_lost')
        return self._focused_item(rows)[0]


def local_search(rows, control, query, *, page=1):
    """Type locally. Cancel or submit blank input to exit without a profile read."""
    if query is None or type(query) is str and len(query) <= 128 and query.isprintable() and not query.strip():
        return None
    items = tuple(item for item, _ in _matches(rows, control, query, page, memberships=False))
    return _local_result(rows, control, query, page, items)


def _local_result(rows, control, query, page, items):
    cards = tuple((item.kind, item.id, _plain(item.title)) for item in items)
    return SearchResults(_Origin(rows.revision, control, query, page), cards, items)
