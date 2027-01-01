"""Jump directly from a Home filter to a visible pinned row."""
from tools.skin_playlists import PlaylistError
from tools.skin_view import _plain, home_window


def _reply(labels, prompt):
    try:
        return prompt(labels)
    except Exception:
        return None


def _correct_range(reply, start, count):
    """Return the start of a different offered ten-row range, including zero."""
    if (count <= 10 or type(reply) is not tuple or len(reply) != 2 or type(reply[0]) is not str
            or reply[0] != 'range' or type(reply[1]) is not int):
        return None
    offset = reply[1] * 10
    return offset if 0 <= offset < count and offset != start else None


def _pick_header(matches, prompt, verify, *, saved=False):
    """Allow one ('filter', text) reply on the range menu or its first label page.

    On the first label page, ('range', index) can switch once to another
    group from the most recent range menu. Filtering here instead spends
    that correction. Always confirm even one match.
    """
    def ask(labels):
        reply = _reply(labels, prompt)
        verify()
        return reply

    def ranges(total):
        group = 'Lists' if saved else 'Rows'
        return tuple(f'{group} {i + 1}–{min(i + 10, total)}' for i in range(0, total, 10))

    def label(i, row):
        text = f'{i}. {_plain(row.name)} · {_plain(row.creator)}'
        if saved:
            text += ' · Private' if row.private else ' · Public'
        return text

    def choose(offset):
        return ask(tuple(label(i, row) for i, row in enumerate(matches[offset:offset + 10], offset + 1)))

    def filter_reply(reply):
        return type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str and reply[0] == 'filter'

    def narrow(text):
        if type(text) is not str or len(text) > 128 or not text.isprintable() or not text.strip():
            return ()
        needle = _plain(text.strip()).casefold()
        return tuple(row for row in matches if needle in _plain(row.name).casefold()
                     or needle in _plain(row.creator).casefold())

    def page(group):
        if type(group) is not int or not 0 <= group * 10 < len(matches):
            return 0, None
        start = group * 10
        return start, choose(start)

    def pick_group():
        return ask(ranges(len(matches))) if len(matches) > 10 else 0

    reply = pick_group()
    filtered = filter_reply(reply)
    if filtered:
        matches = narrow(reply[1])
        reply = pick_group()
    start, choice = page(reply)
    if not filtered and len(matches) > 10 and filter_reply(choice):
        # Search the entire visible set, never just the mistaken page.
        matches = narrow(choice[1])
        start, choice = page(pick_group())
    else:
        replacement = _correct_range(choice, start, len(matches))
        if replacement is not None:
            start = replacement
            choice = choose(start)
    if type(choice) is not int or not 0 <= choice < min(10, len(matches) - start):
        return None
    return matches[start + choice]


def pick_window(rows, control, prompt):
    """Offer up to ten groups and ten labels. Only open the selected row."""
    kind = {202: 'movie', 203: 'show'}.get(control, 'all')
    headers = rows.home(kind)
    if not headers:
        return None
    marker = rows.revision

    def verify():
        rows._read(lambda source: source._checked_remaining())
        if rows.revision is not marker or not rows._snapshot()._retains_all(rows._pins):
            raise PlaylistError('selection_lost')

    selected = _pick_header(headers, prompt, verify)
    if selected is None:
        return None
    window = home_window(rows, control, first=selected.id, count=1)
    if window.revision is not marker:
        raise PlaylistError('selection_lost')
    return window
