"""Bounded offline artwork rehearsal. Slots contain synthetic swatches only."""
from dataclasses import dataclass

from tools.skin_playlists import _identifier


@dataclass(frozen=True, slots=True, repr=False)
class Artwork:
    """Align with the current visible cards only. None keeps the placeholder."""
    state: str
    slots: tuple = ()

    def __reduce__(self):
        raise TypeError('private_artwork')


def artwork(cards, index, read, cancelled, current, *, viewport=None):
    """Read the focused card first, then neighbours. Never retain another page.

    A fixture yields a small palette index, never a path, URL or image.
    Verify the current presentation after each callback, even on a miss.
    """
    stale = Artwork('stale')
    if (type(cards) is not tuple or not 1 <= len(cards) <= 20
            or type(index) is not int or not 0 <= index < len(cards)
            or not all(callable(fn) for fn in (read, cancelled, current))):
        return stale
    first, end = 0, len(cards)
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
                or card[0] not in ('movie', 'show') or not _identifier(card[1])):
            return stale
    slots = [None] * len(cards)
    results = {}
    try:
        if current() is not True:
            return stale
        for position in sorted(range(first, end), key=lambda n: abs(n - index)):
            key = cards[position][:2]
            if key not in results:
                stop = cancelled()
                if current() is not True:
                    return stale
                if stop is not False:
                    return Artwork('cancelled')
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
        return Artwork('ready', tuple(slots)) if stop is False else Artwork('cancelled')
    except Exception:
        return stale
