"""Pure range navigation for synthetic Home, Search and Video episode choices."""


def _range_label(first, last):
    start = f'S{first[0]}E{first[1]}'
    return start if first == last else f'{start}–S{last[0]}E{last[1]}'


def _narrow(selected, picker, limit, label, current):
    """Narrow by story order, using actual endpoints even with gaps."""
    return _narrow_pages(selected, picker, limit, label, current)[0]


def _range_width(size, limit):
    width = limit
    while size > 10 * width:
        width *= 10
    return width


def _episode_target(answer):
    if (type(answer) is tuple and len(answer) == 2 and type(answer[0]) is str and answer[0] == 'episode'
            and type(answer[1]) is int and 1 <= answer[1] <= 10000):
        return answer[1]
    return None


def _narrow_pages(selected, picker, limit, label, current, correct_parent=False, find_number=None):
    """Keep one previous range menu for an optional in-place Video correction."""
    parent = None
    corrected = False
    while len(selected) > limit:
        width = _range_width(len(selected), limit)
        labels = tuple(label(selected[i], selected[min(i + width, len(selected)) - 1])
                       for i in range(0, len(selected), width))
        index = picker(labels)
        if find_number is not None and not corrected:
            target = _episode_target(index)
            if target is not None:
                # Jump within the original matches, even from a nested range.
                # The single result still needs an explicit confirmation.
                return (find_number(target) if current() else ()), (), None
        if parent is not None and type(index) is tuple:
            replacement = _replacement_page(index, *parent)
            if not replacement or not current():
                return (), (), None
            selected = replacement
            parent = None
            corrected = True
            continue
        if type(index) is not int or not 0 <= index < len(labels):
            return (), (), None
        # Check the original scope each time. Insertions can shift every range.
        if not current():
            return (), (), None
        page = selected[index * width:(index + 1) * width]
        if width == limit or correct_parent and len(page) <= limit:
            # A short tail can go straight from hundreds or thousands to
            # episode labels. Keep its actual parent for the same correction.
            # A parent correction also spends the final page correction.
            return (page, (), None) if corrected else (page, selected, index)
        if correct_parent and not corrected:
            parent = selected, index, width
        selected = page
    return selected, (), None


def _replacement_page(answer, siblings, page, width=10):
    """Accept only another range from the immediately preceding menu."""
    if (type(answer) is tuple and len(answer) == 2 and type(answer[0]) is str and answer[0] == 'range'
            and type(answer[1]) is int and answer[1] != page and 0 <= answer[1] * width < len(siblings)):
        start = answer[1] * width
        return siblings[start:start + width]
    return ()


def _candidate(row):
    title = row.get('title')
    if (row.get('title_unknown', False) is False and type(title) is str
            and 1 <= len(title) <= 256):
        return title
    return None


def _match(title, needle):
    if title is not None and title.isprintable() and (not needle or needle in title.casefold()):
        return title
    return None


def pick_by_number(view, picker, current, select, *, title_query=None, episode_number=None, show_titles=False):
    """Show aired numbers in story order, retaining their original folder positions.

    Narrow by name or exact number only in this open season. Check every
    ordered identity, airing and match across dialogs. Titles are labels,
    never the authority for selecting a row. With show_titles enabled
    only the displayed rows need names for number browsing. From a nested
    range or episode menu, ('range', index) can switch once to another
    range in the preceding menu. From a range menu or an exact-number
    confirmation, ('episode', number) can instead jump once within the
    current season and title filter. Confirm the replacement separately.
    """
    if type(show_titles) is not bool:
        return None
    if episode_number is not None and (type(episode_number) is not int or not 1 <= episode_number <= 10000
                                       or title_query is not None):
        return None
    if title_query is not None and (type(title_query) is not str or len(title_query) > 128
                                    or not title_query.isprintable() or not title_query.strip()):
        return None
    if not current():
        return None
    needle = title_query.strip().casefold() if title_query is not None else None

    rows = view['items']
    available = bytes(row['release_status'] == 'aired' for row in rows)
    names = None
    if needle is not None:
        # Retain immutable inputs only for this dialog. Reusing the row itself
        # would miss in-place corrections while a menu is open.
        inputs = tuple(_candidate(row) if available[i] else None for i, row in enumerate(rows))
        names = tuple(_match(title, needle) for title in inputs)

    def unchanged():
        current_rows = view['items']
        if len(current_rows) != len(available):
            return False
        for i, row in enumerate(current_rows):
            if (row['release_status'] == 'aired') != available[i]:
                return False
            if names is not None and available[i]:
                # A renamed hit or newly matching sibling changes the menu.
                # Corrections to other non-matches remain harmless.
                title = _candidate(row)
                if title is not inputs[i] and _match(title, needle) != names[i]:
                    return False
        return True

    def find_number(number):
        for i, row in enumerate(view['items']):
            if row['episode'] == number and available[i] and (names is None or names[i] is not None):
                return (i,)
        return ()

    def ordered_slots():
        # The guarded folder already verifies one season and unique episode
        # numbers. Sort only positions, leaving the progress order untouched.
        if episode_number is not None:
            return find_number(episode_number)
        slots = [i for i, row in enumerate(rows)
                 if available[i] and (names is None or names[i] is not None)]
        slots.sort(key=lambda i: rows[i]['episode'])
        return slots

    def retained():
        return current() and unchanged()

    def coordinates(slot):
        row = view['items'][slot]
        return row['season'], row['episode']

    def span(first, last):
        return _range_label(coordinates(first), coordinates(last))

    choices, siblings, page = _narrow_pages(ordered_slots(), picker, 10, span, retained, True, find_number)
    if not choices:
        return None

    def displayed_names():
        if names is not None:
            return tuple(names[slot] for slot in choices)
        if not show_titles:
            return (None,) * len(choices)
        return tuple(_match(_candidate(view['items'][slot]), '') for slot in choices)

    def label(slot, name):
        season, episode = coordinates(slot)
        number = f'S{season}E{episode}'
        if name is None:
            return number
        plain = name.replace('[', '(').replace(']', ')').replace('$', '＄')
        return f'{number} · {plain}'

    def prompt():
        shown = displayed_names()
        return shown, picker(tuple(label(slot, name) for slot, name in zip(choices, shown)))

    shown, index = prompt()
    replacement = _replacement_page(index, siblings, page, _range_width(len(siblings), 10))
    target = _episode_target(index) if episode_number is not None else None
    if replacement or target is not None and target != episode_number:
        if not retained() or displayed_names() != shown:
            return None
        if target is not None:
            replacement = find_number(target)
        # A full sibling of a short tail still needs bounded range menus.
        # The correction has already been spent, even on a nested page.
        choices = _narrow(replacement, picker, 10, span, retained) if len(replacement) > 10 else replacement
        if not choices:
            return None
        shown, index = prompt()
    if (type(index) is not int or not 0 <= index < len(choices)
            or not retained() or displayed_names() != shown):
        return None
    episode = select(choices[index])
    return episode if episode is not None and unchanged() and displayed_names() == shown else None
