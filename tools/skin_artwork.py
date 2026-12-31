"""Bounded offline artwork rehearsal. Slots contain synthetic swatches only."""
from collections.abc import Callable
from dataclasses import dataclass

from tools.skin_playlists import _identifier


@dataclass(frozen=True, slots=True, repr=False, eq=False, weakref_slot=True)
class SwatchSnapshot:
    """Opt into overlap reuse for one stable synthetic palette in SkinTabs.

    Keep this wrapper only while successful colors are fixed. Replace it
    when the fixture changes. Use an ordinary reader for changing colors.
    """
    read: Callable

    def __post_init__(self):
        if not callable(self.read):
            raise TypeError('invalid_reader')

    def __call__(self, kind, key):
        return self.read(kind, key)

    def __reduce__(self):
        raise TypeError('private_swatches')


@dataclass(frozen=True, slots=True, repr=False)
class _Viewport:
    first: int
    count: int
    limit: int
    previous: tuple = ()


@dataclass(frozen=True, slots=True, repr=False)
class PosterRow:
    """Display labels and palette indices only. Focus is relative to this strip."""
    posters: tuple
    focus: int

    @property
    def featured(self):
        return self.posters[self.focus]

    def __reduce__(self):
        raise TypeError('private_row')


@dataclass(frozen=True, slots=True, repr=False)
class Artwork:
    """Align with the current visible cards only. None keeps the placeholder."""
    state: str
    slots: tuple = ()
    row: PosterRow | None = None

    def __reduce__(self):
        raise TypeError('private_artwork')


def artwork(cards, index, read, cancelled, current, *, viewport=None, featured=False):
    """Read the focused card first, then neighbours. Never retain another page.

    A fixture yields a small palette index, never a path, URL or image.
    Verify the current presentation after each callback, even on a miss.
    """
    stale = Artwork('stale')
    if (type(cards) is not tuple or not 1 <= len(cards) <= 20
            or type(index) is not int or not 0 <= index < len(cards)
            or type(featured) is not bool or not callable(cancelled) or not callable(current)
            or not callable(read) and not (featured and read is None)):
        return stale
    first, end, limit = 0, len(cards), len(cards)
    previous = ()
    if type(viewport) is _Viewport:
        if (type(read) is SwatchSnapshot and type(viewport.previous) is tuple
                and len(viewport.previous) == len(cards)):
            previous = viewport.previous
        limit = viewport.limit
        if type(limit) is not int or not 0 <= limit <= 20:
            return stale
        viewport = (viewport.first, viewport.count)
    if viewport is not None:
        if (type(viewport) is not tuple or len(viewport) != 2
                or any(type(value) is not int for value in viewport)):
            return stale
        first, count = viewport
        if not 1 <= count <= 20 or not 0 <= first <= index < first + count:
            return stale
        end = min(end, first + count)
    for card in cards:
        if (type(card) is not tuple or len(card) != 3 or type(card[0]) is not str
                or card[0] not in ('movie', 'show') or not _identifier(card[1])
                or featured and type(card[2]) is not str):
            return stale
    slots = [None] * len(cards)
    results = {}
    try:
        if current() is not True:
            return stale
        positions = range(first, end) if read is not None and limit else ()
        for position in sorted(positions, key=lambda n: abs(n - index)):
            key = cards[position][:2]
            if key not in results:
                # A miss spends a read too. Keep every caption in the strip.
                if len(results) >= limit:
                    continue
                stop = cancelled()
                if current() is not True:
                    return stale
                if stop is not False:
                    return Artwork('cancelled')
                # A reused slot still takes its normal place in the Display
                # allowance and the cancellation sequence. Retry misses.
                value = previous[position] if previous else None
                if value is None:
                    try:
                        value = read(*key)
                    except Exception:
                        value = None
                    if current() is not True:
                        return stale
                results[key] = value if type(value) is int and 1 <= value <= 255 else None
            slots[position] = results[key]
        stop = cancelled()
        if current() is not True:
            return stale
        if stop is not False:
            return Artwork('cancelled')
        row = None
        if featured:
            posters = tuple((cards[i][2], 'Movie' if cards[i][0] == 'movie' else 'Series', slots[i])
                            for i in range(first, end))
            row = PosterRow(posters, index - first)
        return Artwork('ready', tuple(slots), row)
    except Exception:
        return stale
