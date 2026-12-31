"""Transient, remote-friendly selection of Home pins from a saved editor."""
from dataclasses import dataclass

from tools.skin_playlists import _identifier
from tools.skin_restart import SavedHome
from tools.skin_view import _plain


@dataclass(frozen=True, slots=True, repr=False)
class PinPage:
    """The current ten labels, their checked states, and totals across pages."""
    items: tuple
    page: int
    matches: int
    selected: int
    can_edit_matches: bool = False

    def __reduce__(self):
        raise TypeError('private_page')


def edit_visible(editor, prompt):
    """Run a synchronous fixture picker. Discard every page after the prompt.

    Start with existing checks. Reply with a visible list ID to toggle,
    ('filter', text) for a new local match, previous/next, clear/all for
    the whole layout, or apply to stage. With a nonblank filter and hits,
    only_matches replaces the selection with all matching pins across pages,
    and hide_matches unchecks those pins. Back, None or errors cancel.
    Only editor.save() persists the staged layout.
    """
    if type(editor) is not SavedHome or not callable(prompt):
        return 'invalid'

    def choose(options):
        rows = editor.rows
        revision = rows.revision
        catalogue = rows._snapshot()
        chosen = {key for key, _, visible in options if visible}
        matches = options
        needle = ''
        page = 1
        while True:
            if (not catalogue.current() or rows.revision is not revision
                    or not catalogue._retains_all(rows._pins)):
                return None
            start = (page - 1) * 10
            items = tuple((key, label, key in chosen) for key, label, _ in matches[start:start + 10])
            can_edit_matches = bool(needle and matches)
            reply = prompt(PinPage(items, page, len(matches), len(chosen), can_edit_matches))
            if type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str and reply[0] == 'filter':
                text = reply[1]
                if type(text) is not str or len(text) > 128 or not text.isprintable():
                    return None
                needle = _plain(text.strip()).casefold()
                matches = tuple(row for row in options if needle in row[1].casefold())
                page = 1
            elif _identifier(reply) and any(key == reply for key, _, _ in items):
                chosen.symmetric_difference_update((reply,))
            elif type(reply) is not str:
                return None
            elif reply == 'apply':
                return tuple(key for key, _, _ in options if key in chosen)
            elif reply == 'clear':
                chosen.clear()
            elif reply == 'all':
                chosen = {key for key, _, _ in options}
            elif can_edit_matches and reply == 'only_matches':
                chosen = {key for key, _, _ in matches}
            elif can_edit_matches and reply == 'hide_matches':
                chosen.difference_update(key for key, _, _ in matches)
            elif reply == 'next' and start + 10 < len(matches):
                page += 1
            elif reply == 'previous' and page > 1:
                page -= 1
            else:
                return None

    return editor.choose_visible(choose)
