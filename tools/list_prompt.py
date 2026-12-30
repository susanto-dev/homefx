"""Private synthetic list picker. No routing, transport or persisted display text."""
from dataclasses import replace

from tools.list_recovery import ListChange, ListRef, Membership, WATCHLIST


def _label(destination):
    if destination == WATCHLIST:
        return 'Watchlist'
    name = destination.name.replace('[', '(').replace(']', ')')
    return f'Owned list #{destination.trakt_id} — {name}'


def _action(change):
    title = f'{change.kind} #{change.trakt_id}'
    return f'Add {title} to' if change.operation == 'add' else f'Remove {title} from'


def describe(change, *, retry=False):
    question = f'{_action(change)} {_label(change.destination)}?'
    return 'The earlier change is still unconfirmed. Try again?\n' + question if retry else question


def choose_destination(session, generation, kind, trakt_id, operation, read_lists, pick, confirm):
    """Inside RestartRecovery.prompt. Read membership only for the chosen destination."""
    if session._pending is not None:
        return 'pending'
    base = ListChange(generation, WATCHLIST, trakt_id, operation, kind)
    if not base.valid():
        return 'invalid'
    if not session._same_account(base):
        return 'stale'
    try:
        refs = read_lists(generation)
        if type(refs) not in (tuple, list):
            return 'unavailable'
        choices = [base]
        seen = set()
        for ref in refs:
            if type(ref) is not ListRef:
                return 'unavailable'
            if ref.writable is False:
                continue
            choice = replace(base, destination=ref)
            if not choice.valid() or ref.trakt_id in seen:
                return 'unavailable'
            seen.add(ref.trakt_id)
            choices.append(choice)
        if not session._same_account(base):
            return 'stale'
        index = pick(_action(base), tuple(_label(choice.destination) for choice in choices))
        if type(index) is not int or not -1 <= index < len(choices):
            return 'invalid'
        if index == -1:
            return 'cancelled'
        if not session._same_account(base):
            return 'stale'
        change = choices[index]
        membership = session._membership(change)
        if not session._same_account(change):
            return 'stale'
        if type(membership) is not Membership or not membership.matches(change):
            return 'blocked'
        if membership.present == (operation == 'add'):
            return 'already_present' if membership.present else 'already_absent'
        # Only the same owned list ID may carry a refreshed name.
        change = replace(change, destination=membership.destination)
    except Exception:
        return 'unavailable'
    return session.choose(change, lambda intent: confirm(describe(intent)))
