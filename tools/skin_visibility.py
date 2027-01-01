"""Transient, remote-friendly selection of Home pins from a saved editor."""
from dataclasses import dataclass
from itertools import islice

from tools.skin_playlists import _identifier
from tools.skin_restart import SavedHome
from tools.skin_view import _pin_labels, _pin_page, _plain


@dataclass(frozen=True, slots=True, repr=False)
class PinPage:
    """The current ten labels, their checked states, and totals across pages."""
    items: tuple
    page: int
    matches: int
    selected: int
    can_edit_matches: bool = False
    can_trim: bool = False
    composition: str = 'all'
    checked_only: bool = False
    artwork_limit: int | None = None
    home_summary: str = ''
    checked_matches: int = 0
    can_undo: bool = False
    can_return_filter: bool = False

    def __reduce__(self):
        raise TypeError('private_page')


def _home_summary(pins, chosen):
    """Project the default All window from detached headers in saved order."""
    rows = cards = 0
    for row, _ in pins:
        if row.id in chosen and (size := row.movies + row.shows):
            rows += 1
            if rows <= 2:
                cards += min(size, 20)
    if not rows:
        return 'Home is empty'
    opening = f'Home opens with {cards} {"title" if cards == 1 else "titles"}'
    if rows == 1:
        return opening + ' in 1 row'
    later = f' · {rows - 2} more {"row" if rows == 3 else "rows"} on demand' if rows > 2 else ''
    return opening + ' in 2 rows' + later


def _composition(movies, shows):
    if movies and shows:
        return 'mixed'
    if movies:
        return 'movies_only'
    return 'series_only' if shows else 'empty'


def edit_visible(editor, prompt):
    """Edit pins alone without offering tab-specific artwork settings."""
    return edit_display(editor, prompt, None)[0]


def edit_display(editor, prompt, artwork_limit):
    """Run a synchronous fixture picker. Discard every page after the prompt.

    Start with existing checks. Reply with a visible list ID to toggle,
    ('filter', text) for a new local match, previous/next, clear/all for
    the whole layout, or apply to stage. Combine text with ('composition',
    'mixed'/'movies_only'/'series_only'/'all'). Empty pins remain under all.
    With a filter and hits, only_matches replaces the checked set, show_matches
    adds the matches and hide_matches subtracts them across all pages.
    Use keep_matches to narrow the current checks without restoring hidden
    pins. Preview the resulting count in checked_matches before choosing it.
    ('keep_first_checked', n) keeps the first n matching checks across
    all pages in Home order. Count checked pins, including empty lists,
    up to checked_matches. This does not limit future additions.
    'checked_only' reviews just staged rows, 'all_pins' returns to
    the last full-layout page in this dialog. Both clear text and composition.
    The full order is fixed while the profile and all pins remain available.
    From checked_only, return_filter restores the prior filtered page
    when can_return_filter is true. All pins or a new filter forgets it.
    Outside both filters, ('keep_through',
    checked_id) hides later rows in Home order. Back, None or errors cancel.
    ('page', n) jumps within current matches, counting from one.
    On a nonempty page, show_page or hide_page changes only its displayed
    pins. A checked-only page can refill after hiding the displayed rows.
    With a session limit, ('artwork', count) previews a new read cap
    in the same dialog, preserving the active page, filter and checks.
    'undo' restores only the last changed set of checks while can_undo
    is true. Navigation, filtering and artwork changes do not consume it.
    Only editor.save() persists the staged layout. Artwork is session-only.
    """
    if artwork_limit is not None and (type(artwork_limit) is not int or not 0 <= artwork_limit <= 20):
        return 'invalid', None
    if type(editor) is not SavedHome or not callable(prompt):
        return 'invalid', artwork_limit

    pending = artwork_limit

    def choose(pins):
        nonlocal pending
        label = _pin_labels(pins)
        options = tuple(row.id for row, _ in pins)
        groups = {'all': options}
        rows = editor.rows
        revision = rows.revision
        catalogue = rows._snapshot()
        chosen = frozenset(row.id for row, visible in pins if visible)
        previous = None
        summarized = counted = checked_rows = None
        saved_filter = None
        matches = options
        checked_only = False
        needle = ''
        composition = 'all'
        page = full_page = 1
        while True:
            if (not catalogue.current() or rows.revision is not revision
                    or not catalogue._retains_all(rows._pins)):
                return None
            # The headers are fixed for this review. Page moves and artwork
            # changes still check access above but do not change the draft.
            if chosen is not summarized:
                summary = _home_summary(pins, chosen)
                summarized = chosen
                counted = checked_rows = None
            if checked_only:
                if checked_rows is None:
                    checked_rows = tuple(key for key in options if key in chosen)
                matches = checked_rows
                page = min(page, max(1, (len(matches) + 9) // 10))
            start = (page - 1) * 10
            items = tuple((key, label(key), key in chosen) for key in matches[start:start + 10])
            filtered = bool(needle) or composition != 'all'
            if not checked_only and not filtered:
                full_page = page
            can_edit_matches = filtered and bool(matches)
            can_trim = not filtered and any(checked for _, _, checked in items)
            if counted is not matches:
                checked_matches = sum(key in chosen for key in matches) if filtered else len(chosen)
                counted = matches
            reply = prompt(PinPage(items, page, len(matches), len(chosen), can_edit_matches, can_trim, composition,
                                   checked_only, pending, summary, checked_matches,
                                   can_undo=previous is not None, can_return_filter=saved_filter is not None))
            if type(reply) is str and reply == 'undo' and previous is not None:
                chosen, previous = previous, None
                continue
            before = chosen
            pair = type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str
            if pair and reply[0] == 'artwork' and artwork_limit is not None:
                if type(reply[1]) is not int or not 0 <= reply[1] <= 20:
                    return None
                pending = reply[1]
            elif type(reply) is str and reply == 'return_filter' and saved_filter is not None:
                needle, composition, matches, page = saved_filter
                saved_filter = None
                checked_only = False
            elif type(reply) is str and reply in ('checked_only', 'all_pins'):
                if reply == 'all_pins':
                    saved_filter = None
                elif filtered:
                    saved_filter = needle, composition, matches, page
                checked_only = reply == 'checked_only'
                needle, composition, matches = '', 'all', options
                page = 1 if checked_only else full_page
            elif pair and reply[0] in ('filter', 'composition'):
                checked_only = False
                saved_filter = None
                text = reply[1]
                if type(text) is not str or len(text) > 128 or not text.isprintable():
                    return None
                if reply[0] == 'filter':
                    needle = _plain(text.strip()).casefold()
                elif text in ('mixed', 'movies_only', 'series_only', 'all'):
                    composition = text
                else:
                    return None
                # Composition is fixed for this dialog, even when checks change.
                # Partition only on the first request for a narrower group.
                if composition not in groups:
                    groups.update(mixed=[], movies_only=[], series_only=[], empty=[])
                    for row, _ in pins:
                        groups[_composition(row.movies, row.shows)].append(row.id)
                matches = groups[composition]
                if needle:
                    matches = tuple(key for key in matches if needle in label(key).casefold())
                page = 1
            elif pair and reply[0] == 'keep_first_checked':
                limit = reply[1]
                if type(limit) is not int or not 1 <= limit <= checked_matches:
                    return None
                checked = (key for key in matches if key in chosen)
                chosen = frozenset(islice(checked, limit))
            elif can_trim and pair and reply[0] == 'keep_through' and _identifier(reply[1]):
                # Resolve only a displayed, checked row. Never bring back
                # earlier hidden pins or store a rule for future additions.
                end = next((i for i, (key, _, checked) in enumerate(items, start + 1)
                            if checked and key == reply[1]), None)
                if end is None:
                    return None
                chosen = chosen.difference(matches[end:])
            elif _pin_page(reply, len(matches)):
                page = reply[1]
            elif _identifier(reply) and any(key == reply for key, _, _ in items):
                chosen = chosen.symmetric_difference((reply,))
            elif type(reply) is not str:
                return None
            elif reply == 'apply':
                return tuple(key for key in options if key in chosen)
            elif items and reply == 'show_page':
                chosen = chosen.union(key for key, _, _ in items)
            elif items and reply == 'hide_page':
                chosen = chosen.difference(key for key, _, _ in items)
            elif reply == 'clear':
                chosen = frozenset()
            elif reply == 'all':
                chosen = frozenset(options)
            elif can_edit_matches and reply == 'only_matches':
                chosen = frozenset(matches)
            elif can_edit_matches and reply == 'keep_matches':
                chosen = chosen.intersection(matches)
            elif can_edit_matches and reply == 'show_matches':
                chosen = chosen.union(matches)
            elif can_edit_matches and reply == 'hide_matches':
                chosen = chosen.difference(matches)
            elif reply == 'next' and start + 10 < len(matches):
                page += 1
            elif reply == 'previous' and page > 1:
                page -= 1
            else:
                return None

            if chosen != before:
                previous = before

    state = editor._select_pins(choose)
    if state not in ('changed', 'unchanged'):
        return state, artwork_limit
    return ('changed' if pending != artwork_limit else state), pending
