"""Review and stage local Home pin removals in the offline Settings editor."""
from dataclasses import dataclass

from tools.skin_playlists import PlaylistError, _identifier
from tools.skin_restart import SavedHome
from tools.skin_view import _pin_labels, _pin_page, _plain


@dataclass(frozen=True, slots=True, repr=False)
class UnpinPage:
    """Up to ten (ID, label, visible, checked) entries and the overall checked count."""
    items: tuple
    page: int
    matches: int
    selected: int
    reviewing: bool
    hidden_only: bool = False

    def __reduce__(self):
        raise TypeError('private_page')


def _choose(rows, pins, marker, prompt):
    source = rows._snapshot()
    label = _pin_labels(pins)
    options = tuple((row.id, visible) for row, visible in pins)
    chosen = set()
    hidden_only = False
    needle = ''

    def filtered():
        return tuple(item for item in options if (not hidden_only or not item[1])
                     and (not needle or needle in label(item[0]).casefold()))

    matches = options
    page = 1
    return_to = None
    while True:
        start = (page - 1) * 10
        items = tuple((key, label(key), visible, key in chosen) for key, visible in matches[start:start + 10])
        if not source.current() or rows.revision is not marker or not source._retains_all(rows._pins):
            return None
        try:
            reviewing = return_to is not None
            reply = prompt(UnpinPage(items, page, len(matches), len(chosen), reviewing,
                                     hidden_only and not reviewing))
        except Exception:
            return None
        if type(reply) is str and reply == 'next' and start + 10 < len(matches):
            page += 1
        elif type(reply) is str and reply == 'previous' and page > 1:
            page -= 1
        elif return_to is not None:
            if type(reply) is str and reply == 'apply' and start + 10 >= len(matches):
                return chosen
            if (type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str and reply[0] == 'keep'
                    and _identifier(reply[1]) and any(item[0] == reply[1] for item in items)):
                # Only subtract a displayed removal. A changed selection needs
                # a complete new review, even when we were on the last page.
                chosen.remove(reply[1])
                if chosen:
                    matches = tuple(item for item in matches if item[0] in chosen)
                    page = 1
                else:
                    matches, page = return_to
                    return_to = None
                continue
            if type(reply) is not str or reply != 'edit':
                return None
            matches, page = return_to
            return_to = None
        elif type(reply) is str and reply in ('hidden_only', 'all_pins'):
            hidden_only = reply == 'hidden_only'
            matches, page = filtered(), 1
        elif type(reply) is str and reply in ('check_page', 'clear_page') and items:
            change = chosen.update if reply == 'check_page' else chosen.difference_update
            change(item[0] for item in items)
        elif _pin_page(reply, len(matches)):
            page = reply[1]
        elif _identifier(reply) and any(item[0] == reply for item in items):
            chosen.symmetric_difference_update((reply,))
        elif type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str and reply[0] == 'filter':
            text = reply[1]
            if type(text) is not str or len(text) > 128 or not text.isprintable():
                return None
            needle = _plain(text.strip()).casefold()
            matches, page = filtered(), 1
        elif type(reply) is str and reply == 'review' and chosen:
            return_to = matches, page
            matches = tuple(item for item in options if item[0] in chosen)
            page = 1
        else:
            return None


def _stage(rows, prompt):
    pins = rows.settings()
    if not pins:
        return 'empty'
    marker = rows.revision
    chosen = _choose(rows, pins, marker, prompt)
    # Recheck every pin, including hidden ones, even on cancellation.
    rows.settings()
    if rows.revision is not marker:
        return 'stale'
    if chosen is None:
        return 'cancelled'
    # Repeated unpin calls could pump profile changes between removals.
    rows._pins = {key: visible for key, visible in rows._pins.items() if key not in chosen}
    rows._revision = object()
    return 'changed'


def edit_unpin(editor, prompt):
    """Toggle displayed IDs across ('filter', text), 'next' and 'previous'.

    'hidden_only' limits the current filter to hidden pins. 'all_pins'
    restores visible pins too. Neither changes any checks. Review always
    includes all selected pins, regardless of the current filter.
    ('page', n) jumps within matches before review. Review stays sequential.
    'check_page' and 'clear_page' affect only the displayed selection
    page, never other matches. Neither is available during review.
    'review' shows every checked pin in Home order. 'edit' resumes selection.
    ('keep', id) in review drops a visible removal and restarts review
    or restores the previous selection page if nothing is left to remove.
    'apply' on the last review page stages removal. Back or invalid input
    cancels. Only a separate editor.save() persists the change.
    """
    if type(editor) is not SavedHome or not callable(prompt):
        return 'invalid'
    if not editor.rows._dialog_lock.acquire(blocking=False):
        return 'busy'
    try:
        with editor._editing():
            return _stage(editor.rows, prompt)
    except PlaylistError as error:
        return 'busy' if error.args == ('busy',) else 'stale'
    finally:
        editor.rows._dialog_lock.release()
