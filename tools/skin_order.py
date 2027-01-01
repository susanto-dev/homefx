"""Preview long-distance moves in the offline Settings editor."""
from dataclasses import dataclass

from tools.skin_playlists import PlaylistError, _identifier
from tools.skin_restart import SavedHome
from tools.skin_view import _pin_labels, _pin_page, _plain


@dataclass(frozen=True, slots=True, repr=False)
class OrderPage:
    """Up to ten (ID, label, visible, position in this scope) entries.

    Review shows the selected row and its latest swap partner at their
    draft positions, even when browsing a different page.
    """
    items: tuple
    page: int
    matches: int
    total: int
    selected: int | None
    visible_only: bool = False
    review: tuple = ()
    leading_matches: int = 0
    can_group: bool = False
    can_undo: bool = False
    can_apply: bool = False

    def __reduce__(self):
        raise TypeError('private_page')


def _preview(rows, pins, marker, prompt):
    source = rows._snapshot()
    label = _pin_labels(pins)
    visibility = {row.id: visible for row, visible in pins}
    draft = list(visibility)
    visible_only = False
    order = draft
    selected = swapped = None
    leading_matches = 0
    positions = range(len(order))
    page = 1
    previous = reselect = None
    edited = False

    def layout():
        if not visible_only:
            return order
        moved = iter(order)
        return [next(moved) if visibility[key] else key for key in draft]

    def remember():
        nonlocal previous, edited
        # Only one effective edit is reversible. The full draft includes
        # hidden positions. Filter positions are replaced, never mutated.
        previous = list(layout()), visible_only, positions, page, selected, swapped
        edited = True

    def scoped():
        return [key for key in draft if visibility[key]] if visible_only else draft

    def item(index):
        key = order[index]
        return key, label(key), visibility[key], index + 1

    while True:
        start = (page - 1) * 10
        items = tuple(item(i) for i in positions[start:start + 10])
        review = tuple(item(order.index(key)) for key in (selected, swapped) if key is not None)
        if not source.current() or rows.revision is not marker or not source._retains_all(rows._pins):
            return None
        can_group = selected is None and 0 < len(positions) < len(order)
        # Another clears the selection while keeping the reviewed draft.
        # Keep Apply available even if the next filter has no matches.
        can_apply = selected is not None or leading_matches > 0 or edited
        try:
            reply = prompt(OrderPage(items, page, len(positions), len(order), selected, visible_only, review,
                                     leading_matches, can_group, previous is not None, can_apply))
        except Exception:
            return None
        # Only an immediate correction can return to the source page.
        # Any destination navigation, edit or undo owns its own positions.
        origin, reselect = reselect, None
        pair = type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str
        if _pin_page(reply, len(positions)):
            page = reply[1]
        elif type(reply) is str and reply == 'next' and start + 10 < len(positions):
            page += 1
        elif type(reply) is str and reply == 'previous' and page > 1:
            page -= 1
        elif previous is not None and type(reply) is str and reply == 'undo':
            draft, visible_only, positions, page, selected, swapped = previous
            previous = None
            order = scoped()
            leading_matches = 0
        elif can_apply and type(reply) is str and reply == 'apply':
            return layout()
        elif leading_matches:
            if type(reply) is not str or reply != 'another':
                return None
            leading_matches = 0
        elif pair and reply[0] == 'filter':
            text = reply[1]
            if type(text) is not str or len(text) > 128 or not text.isprintable():
                return None
            needle = _plain(text.strip()).casefold()
            positions = [i for i, key in enumerate(order) if not needle or needle in label(key).casefold()]
            page = 1
        elif selected is not None:
            if type(reply) is str and reply == 'another':
                selected = swapped = None
                if origin is not None:
                    positions, page = origin
                continue
            if pair and reply[0] == 'swap':
                target = reply[1]
                if not _identifier(target) or target == selected or not any(row[0] == target for row in items):
                    return None
                left, right = order.index(selected), order.index(target)
                remember()
                order[left], order[right] = target, selected
                swapped = target
                # Return to the destination in the full scope for review.
                # Filtered indices refer to the order before the exchange.
                positions = range(len(order))
                page = right // 10 + 1
                continue
            if type(reply) is str and reply in ('first', 'last'):
                position = 1 if reply == 'first' else len(order)
            elif pair and reply[0] == 'position' and type(reply[1]) is int and 1 <= reply[1] <= len(order):
                position = reply[1]
            else:
                return None
            if order[position - 1] != selected:
                remember()
            swapped = None
            order.remove(selected)
            order.insert(position - 1, selected)
            positions = range(len(order))
            page = (position - 1) // 10 + 1
        elif can_group and type(reply) is str and reply == 'matches_first':
            # Stable partition of the current draft, including earlier moves.
            # layout() puts visible pins back into the same visible slots.
            matched = {order[i] for i in positions}
            if set(order[:len(matched)]) != matched:
                remember()
            order.sort(key=lambda key: key not in matched)
            leading_matches = len(matched)
            positions = range(len(order))
            page = 1
        elif _identifier(reply) and any(row[0] == reply for row in items):
            if len(positions) < len(order):
                reselect = positions, page
            selected = reply
            positions = range(len(order))
            page = order.index(selected) // 10 + 1
        elif type(reply) is str and reply in ('visible_only', 'all_pins'):
            draft = layout()
            visible_only = reply == 'visible_only'
            order = scoped()
            positions = range(len(order))
            page = 1
        else:
            return None


def _stage(rows, prompt):
    pins = rows.settings()
    if not pins:
        return 'empty'
    marker = rows.revision
    order = _preview(rows, pins, marker, prompt)
    # Even cancellation may mask a profile change or a withdrawn hidden pin.
    rows.settings()
    if rows.revision is not marker:
        return 'stale'
    if order is None:
        return 'cancelled'
    if order == list(rows._pins):
        return 'unchanged'
    # Commit the exact preview without another probe that could shift positions.
    rows._pins = {key: rows._pins[key] for key in order}
    rows._revision = object()
    return 'changed'


def edit_order(editor, prompt):
    """Filter or page to a pin, then reply with its displayed ID.

    Use ('filter', text) and ('page', n) to locate either pin by label.
    Filtering keeps a selected pin in review. A move clears the filter.
    Before selecting, 'matches_first' brings a filtered subset to the
    front in draft order. Review the full scope with leading_matches
    rows grouped first. Use 'apply' to stage or 'another' to continue.
    Preview 'first', 'last' or ('position', n) counting from one across
    all pins by default. Before selection, 'visible_only' limits moves
    to visible slots and 'all_pins' restores absolute positions. With
    a row selected, locate a second row and reply ('swap', displayed_id)
    to exchange just those two positions. Check both in review. Reply
    'another' to select another row. Immediately after a filtered pick,
    this returns to the same matches and page without retyping.
    When can_undo is true, 'undo' restores
    the draft and menu before the last effective move, swap or group.
    When can_apply is true, 'apply' stages the whole preview, including
    after 'another' without selecting a new pin. Back or invalid input
    cancels. Only a separate editor.save() persists it.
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
