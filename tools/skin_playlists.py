"""Synthetic Trakt playlist discovery for an offline skin rehearsal only."""
from dataclasses import dataclass
from itertools import chain
import re
from threading import Lock


class PlaylistError(ValueError):
    """Fixed diagnostics without names, account identifiers or query text."""


def _identifier(value):
    return type(value) is int and 1 <= value < 2 ** 63


def _account(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value) is not None


def _scope(account, generation):
    return _account(account) and type(generation) is int and 0 <= generation < 2 ** 63


def _name(value):
    return type(value) is str and 1 <= len(value) <= 256 and value.isprintable() and bool(value.strip())


@dataclass(frozen=True, slots=True, repr=False)
class ListingInfo:
    """Optional public metadata supplied by a synthetic list, never a source grant."""
    overview: str = ''
    rating: float | None = None
    votes: int | None = None


@dataclass(frozen=True, slots=True, repr=False)
class Title:
    kind: str
    id: int
    title: str
    info: ListingInfo | None = None

    def __post_init__(self):
        if (type(self.kind) is not str or self.kind not in ('movie', 'show')
                or not _identifier(self.id) or not _name(self.title)):
            raise PlaylistError('invalid_title')


@dataclass(frozen=True, slots=True, repr=False)
class Playlist:
    id: int
    name: str
    creator: str
    private: bool
    items: tuple

    def __post_init__(self):
        if (not _identifier(self.id) or not _name(self.name) or not _account(self.creator)
                or type(self.private) is not bool or type(self.items) is not tuple
                or len(self.items) > 2000 or any(type(item) is not Title for item in self.items)
                or len({(item.kind, item.id) for item in self.items}) != len(self.items)):
            raise PlaylistError('invalid_playlist')


@dataclass(frozen=True, slots=True, repr=False)
class Summary:
    id: int
    name: str
    creator: str
    private: bool
    owned: bool
    movies: int
    shows: int


@dataclass(frozen=True, slots=True, repr=False)
class _BrowseOrder:
    titles: tuple
    complete: bool

    def __reduce__(self):
        raise TypeError('private_search')


class _FilteredPages:
    """Walk a mixed row once, only as far as its requested pages require."""

    __slots__ = ('_rest', '_groups')

    def __init__(self, items):
        self._rest = iter(items)
        self._groups = {'movie': [], 'show': []}

    def __reduce__(self):
        raise TypeError('private_preview')

    def page(self, kind, start, end):
        selected = self._groups[kind]
        if len(selected) < end:
            for item in self._rest:
                self._groups[item.kind].append(item)
                if len(selected) == end:
                    break
        return tuple(selected[start:end])


class PlaylistCatalogue:
    """One bounded, memory-only snapshot. Supply (account, generation) on each probe.

    Creator is a fabricated account identifier, never a display-name ownership
    guess. A foreign private list is absent even from the stored snapshot.
    Revocation removes an entry for this snapshot. Rebuild from fresh fixtures
    after a profile switch or to restore access. Previously displayed values
    cannot confer access, so look up each pin again when opening it.
    """

    def __init__(self, account, generation, playlists, current):
        if (not _scope(account, generation) or not callable(current)
                or type(playlists) not in (tuple, list) or len(playlists) > 100):
            raise PlaylistError('invalid_catalogue')
        self._scope = (account, generation)
        self._probe = current
        self._lock = Lock()
        self._rows = {}
        self._filtered = {}
        self._expired = False
        seen, total = set(), 0
        for row in tuple(playlists):
            if type(row) is not Playlist or row.id in seen:
                raise PlaylistError('invalid_catalogue')
            seen.add(row.id)
            total += len(row.items)
            if total > 10000:
                raise PlaylistError('invalid_catalogue')
            owned = row.creator == account
            if owned or not row.private:
                movies = sum(item.kind == 'movie' for item in row.items)
                summary = Summary(row.id, row.name, row.creator, row.private, owned,
                                  movies, len(row.items) - movies)
                self._rows[row.id] = summary, row.items

    def __reduce__(self):
        raise TypeError('noncopyable_catalogue')

    def current(self):
        try:
            scope = self._probe()
            valid = type(scope) is tuple and len(scope) == 2 and _scope(*scope) and scope == self._scope
        except Exception:
            valid = False
        with self._lock:
            if not valid:
                self._expired = True
                self._rows.clear()
                self._filtered.clear()
            return not self._expired

    def belongs_to(self, account, generation):
        return _scope(account, generation) and (account, generation) == self._scope and self.current()

    def revoke(self, id):
        """Simulate withdrawal, revealing neither prior membership nor ownership."""
        if not _identifier(id):
            raise PlaylistError('invalid_identifier')
        with self._lock:
            self._rows.pop(id, None)
            self._filtered.pop(id, None)

    def _remaining(self):
        """Local change detector only. A snapshot can lose rows but never gain them."""
        with self._lock:
            return len(self._rows)

    def _checked_remaining(self):
        """Recheck the profile and count after preparing a visible window."""
        return self._read(lambda: len(self._rows))

    def _retains(self, list_id):
        """Final local veto only, after an access check that may pump revocations."""
        with self._lock:
            return not self._expired and list_id in self._rows

    def _retains_all(self, pins):
        """Check a prepared layout under one local lock, including hidden rows."""
        with self._lock:
            return not self._expired and pins.keys() <= self._rows.keys()

    def _read(self, project):
        # Never hold a lock across the account probe. A callback may revoke
        # access while a page is being prepared. Discard that snapshot.
        if not self.current():
            raise PlaylistError('stale')
        with self._lock:
            count = len(self._rows)
            result = project()
        if not self.current():
            raise PlaylistError('stale')
        with self._lock:
            if self._expired:
                raise PlaylistError('stale')
            # Rows can only disappear. Re-project locally, never fetch again.
            return project() if count != len(self._rows) else result

    def _matching_headers(self, keys, key_for):
        """Project saved headers only. key_for is a pure local layout key."""
        # Reuse the parsed keys instead of retaining a second set of digests.
        matched = dict.fromkeys(keys)
        scanned = False

        def project():
            nonlocal scanned
            if scanned:
                # The closing profile check can only remove rows.
                for key, row in matched.items():
                    if row is not None and row.id not in self._rows:
                        matched[key] = None
                return matched
            scanned = True
            missing = len(keys)
            for row, _ in self._rows.values():
                key = key_for(row)
                if key in matched:
                    matched[key] = row
                    missing -= 1
                    if not missing:
                        break
            return matched

        return self._read(project)

    def _pin_headers(self, pins, candidate):
        """Read only configured rows and an optional new pin under one account guard."""
        def project():
            available = {key: self._rows[key][0] for key in pins if key in self._rows}
            if candidate in self._rows:
                available[candidate] = self._rows[candidate][0]
            return available

        return self._read(project)

    def _home_headers(self, pins, kind, first=None, limit=None):
        """Resolve ordered pins under one guard. Hidden pins still need a withdrawal check."""
        def project():
            headers, missing = [], []
            skipped = False
            for key, visible in pins.items():
                if key not in self._rows:
                    missing.append(key)
                elif visible and (limit is None or len(headers) < limit):
                    if first is not None and skipped and not headers and key != first:
                        continue
                    row = self._rows[key][0]
                    if (kind != 'movie' and row.shows) or (kind != 'show' and row.movies):
                        if first is not None and not headers and key != first:
                            skipped = True
                        else:
                            headers.append(row)
            # Distinguish an expired selection from a genuinely empty tab.
            if skipped and not headers:
                return None, missing
            return tuple(headers), missing

        return self._read(project)

    def find(self, query=''):
        """Literal name or creator search in the fixture's original order."""
        if type(query) is not str or len(query) > 128 or not query.isprintable() or (query and not query.strip()):
            raise PlaylistError('invalid_query')
        needle = query.strip().casefold()
        return self._read(lambda: tuple(row for row, _ in self._rows.values()
                                        if needle in row.name.casefold() or needle in row.creator.casefold()))

    def _title_matches(self, needle, kind, stop=None):
        """Return matching names and whether this pass exhausted the catalogue."""
        # Index matching names only. An earlier nonmatching alias can
        # still determine the title's place in the result.
        # Separate maps reuse the original integer IDs even when a
        # movie and a show have the same number.
        movies, shows = {}, {}
        matches = {'movie': movies, 'show': shows}
        prefix = stop is not None
        for _, items in self._rows.values():
            can_fill = prefix and len(movies) + len(shows) + len(items) >= stop
            for item in items:
                if kind != 'all' and kind != item.kind:
                    continue
                if needle in item.title.casefold():
                    matches[item.kind].setdefault(item.id, item)
                    if can_fill and len(movies) + len(shows) == stop:
                        return matches, False
                else:
                    # A possible later alias forces a complete scan. Its
                    # result is reusable even if it fills the prefix exactly.
                    can_fill = prefix = False
        return matches, True

    def _title_count(self, query, kind):
        """Count the local matches and supply a bounded order for very large jumps."""
        needle = query.strip().casefold()

        def project():
            matches, _ = self._title_matches(needle, kind)
            count = len(matches['movie']) + len(matches['show'])
            # Beyond one list's capacity, reuse this complete match pass
            # rather than rebuild it for the destination. No memberships.
            if count > 2000:
                titles = self._ordered_titles(matches, count)
                return count, _BrowseOrder(titles, True)
            return count, None

        return self._read(project)

    def search_titles(self, query, kind='all', *, page=1, memberships=True):
        """Return up to 20 unique titles, optionally skipping playlist collection.

        Keep the first appearance of each identity as its sort key. If lists
        use different names for one title, display the first matching name.
        """
        if (type(query) is not str or not 1 <= len(query) <= 128 or not query.isprintable()
                or not query.strip() or type(kind) is not str or kind not in ('all', 'movie', 'show')
                or type(page) is not int or not 1 <= page <= 500 or type(memberships) is not bool):
            raise PlaylistError('invalid_search')
        needle = query.strip().casefold()

        def project():
            matches, _ = self._title_matches(needle, kind, page * 20)
            skip = (page - 1) * 20
            count = len(matches['movie']) + len(matches['show'])
            if count <= skip:
                return ()

            if not memberships:
                return self._cards_only(matches, skip, min(20, count - skip))

            # Consume each matching identity at its first appearance.
            # Keep collecting memberships even after the page is full.
            selected = []
            by_kind = {'movie': {}, 'show': {}}
            for summary, items in self._rows.values():
                for item in items:
                    if skip:
                        if matches[item.kind].pop(item.id, None) is not None:
                            skip -= 1
                        continue
                    lists = by_kind[item.kind].get(item.id)
                    if lists is not None:
                        lists.append(summary)
                    elif len(selected) < 20:
                        title = matches[item.kind].pop(item.id, None)
                        if title is not None:
                            by_kind[item.kind][item.id] = lists = [summary]
                            selected.append((title, lists))
            return tuple((title, tuple(lists)) for title, lists in selected)

        return self._read(project)

    def _browse_order(self, query, kind, page):
        """Return title references only, for one active multi-list Search turn.

        Grow the dense prefix geometrically so early browsing need not
        inspect a whole catalogue. _title_matches must still follow aliases
        to the end when a nonmatching name precedes a matching one.
        """
        needle = query.strip().casefold()

        def project():
            limit = 2 * page * 20
            matches, complete = self._title_matches(needle, kind, limit)
            count = len(matches['movie']) + len(matches['show'])
            titles = self._ordered_titles(matches, count) if count else ()
            return _BrowseOrder(titles, complete)

        return self._read(project)

    def _ordered_titles(self, matches, count):
        # If every visible entry produced a distinct match, there cannot
        # be a missing title or a later alias. Release both identity maps
        # before collecting the references in their original mixed order.
        if count > 2000 and count == sum(len(items) for _, items in self._rows.values()):
            matches.clear()
            return tuple(chain.from_iterable(items for _, items in self._rows.values()))
        return self._cards_only(matches, 0, count, titles_only=True)

    def _cards_only(self, matches, skip, limit, *, titles_only=False):
        """Keep first appearance order even for a later matching alias."""
        selected = []
        for _, items in self._rows.values():
            for item in items:
                title = matches[item.kind].pop(item.id, None)
                if title is None:
                    continue
                if skip:
                    skip -= 1
                    continue
                selected.append(title if titles_only else (title, ()))
                if len(selected) == limit:
                    return tuple(selected)
        raise PlaylistError('invalid_catalogue')

    def get(self, id):
        if not _identifier(id):
            raise PlaylistError('invalid_identifier')
        return self._read(lambda: self._rows[id][0] if id in self._rows else None)

    def _containing_pins(self, headers, title):
        """One guarded pass over candidate pins, in Home order. No page projection."""
        def project():
            matching = []
            for row in headers:
                entry = self._rows.get(row.id)
                if entry is None or entry[0] is not row:
                    raise PlaylistError('selection_lost')
                if any(item.kind == title.kind and item.id == title.id for item in entry[1]):
                    matching.append(row)
            return tuple(matching)

        return self._read(project)

    def _containing_page(self, list_id, title):
        """Locate a Search hit in the original mixed list, independent of result order."""
        if not _identifier(list_id) or type(title) is not Title:
            raise PlaylistError('invalid_selection')

        def project():
            if list_id in self._rows:
                items = self._rows[list_id][1]
                for index, item in enumerate(items):
                    if item.kind == title.kind and item.id == title.id:
                        start = index // 20 * 20
                        return index // 20 + 1, tuple((t.kind, t.id) for t in items[start:start + 20])
            raise PlaylistError('selection_lost')

        return self._read(project)

    def _preview_offset(self, row, kind, identity):
        """Find one exact title in a new My List media filter without projecting pages."""
        def project():
            entry = self._rows.get(row.id)
            if entry is not None and entry[0] is row:
                index = 0
                for item in entry[1]:
                    if kind == 'all' or item.kind == kind:
                        if (item.kind, item.id) == identity:
                            return index
                        index += 1
            raise PlaylistError('selection_lost')

        return self._read(project)

    def _preview_match(self, row, kind, needle, after):
        """Return raw and filtered offsets for the next hit, or () at the end.

        The remote keeps positions only for one query in an immutable row.
        Return None on withdrawal, even when the caller is about to wrap.
        """
        def project():
            entry = self._rows.get(row.id)
            if entry is None or entry[0].creator != row.creator or entry[0].private != row.private:
                return None
            items = entry[1]
            previous, index = after or (-1, -1)
            for offset in range(previous + 1, len(items)):
                item = items[offset]
                if kind != 'all' and item.kind != kind:
                    continue
                index += 1
                if needle in item.title.casefold():
                    return offset, index
            return ()

        return self._read(project)

    def _preview_previous(self, row, kind, needle, before):
        """Walk back from one verified hit, wrapping within the same guarded row."""
        def project():
            entry = self._rows.get(row.id)
            if entry is None or entry[0].creator != row.creator or entry[0].private != row.private:
                return None
            header, items = entry
            total = {'movie': header.movies, 'show': header.shows, 'all': len(items)}[kind]
            offset, slot = before
            # The saved offsets and header counts let both halves start at
            # the correct filtered index. Visit the original hit last.
            for start, stop, index in ((offset, 0, slot), (len(items), offset, total)):
                for position in range(start - 1, stop - 1, -1):
                    item = items[position]
                    if kind != 'all' and item.kind != kind:
                        continue
                    index -= 1
                    if needle in item.title.casefold():
                        return position, index
            return ()

        return self._read(project)

    def preview(self, id, kind='all', *, page=1):
        """Return up to 20 titles after filtering. None means no accessible list."""
        if (not _identifier(id) or type(kind) is not str or kind not in ('all', 'movie', 'show')
                or type(page) is not int or not 1 <= page <= 100):
            raise PlaylistError('invalid_preview')

        def project():
            if id not in self._rows:
                return None
            row, items = self._rows[id]
            start = (page - 1) * 20
            if kind == 'all':
                return items[start:start + 20]
            total = row.movies if kind == 'movie' else row.shows
            if start >= total:
                return ()
            if total == len(items):
                return items[start:start + 20]
            # Only immutable mixed rows need an index. Both filters share
            # one pass and at most one extra reference per catalogue item.
            if id not in self._filtered:
                self._filtered[id] = _FilteredPages(items)
            return self._filtered[id].page(kind, start, min(start + 20, total))

        return self._read(project)
