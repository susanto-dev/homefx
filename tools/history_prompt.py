"""Viewer choices for a private, offline correction. No service calls or saved labels."""
from tools.history_correction import _plan, _utc


def _when(stamp):
    return stamp.replace(tzinfo=None).isoformat(sep=' ') + ' UTC'


def describe(intent, *, retry=False):
    """Explain the exact title, viewing and effect before any recording."""
    title = f'{intent.kind.capitalize()} #{intent.trakt_id}'
    stamp = _when(intent.watched_at)
    if intent.operation == 'mark_watched':
        return f'Mark {title} watched at {stamp}?'
    action = 'Undo latest viewing' if intent.operation == 'undo_latest' else 'Remove selected viewing'
    question = f'{action} #{intent.viewing_id} for {title} at {stamp}?'
    if retry:
        question = 'The previous removal is still unconfirmed. Try again?\n' + question
    effect = ('Other viewings remain, so this title will stay watched.' if intent.stays_watched
              else 'This removes the only viewing of this title.')
    return question + '\n' + effect


def choose_correction(session, pick, confirm, watched_at):
    """Inside HistoryRestart.prompt only. A picker returns an index or -1 for Back."""
    view, plays = session._view, session._plays
    if plays is None or not _utc(watched_at):
        return 'invalid'

    def fresh():
        return (session._sole() is True and session._reload() == plays
                and session._sole() is True and session._account())

    def select(heading, labels):
        answer = pick(heading, tuple(labels))
        if type(answer) is not int or not -1 <= answer < len(labels):
            raise ValueError('invalid_selection')
        return answer

    try:
        if not fresh():
            return 'blocked'
        actions = []
        heading = f'{view.kind.capitalize()} #{view.trakt_id}'
        if _plan(view, plays, 'mark_watched', None, watched_at):
            actions.append(('Mark watched', 'mark_watched'))
        if plays:
            if _plan(view, plays, 'undo_latest', None, None):
                actions.append(('Undo latest viewing', 'undo_latest'))
            else:
                heading += ' — Latest viewings share a timestamp. Choose a specific viewing to remove.'
            actions.append(('Remove selected viewing', 'remove_selected'))
        index = select(heading, [label for label, _ in actions])
        if index == -1:
            return 'cancelled'
        operation = actions[index][1]
        target = None
        if operation == 'remove_selected':
            if not fresh():
                return 'blocked'
            # Use the ID only to make tied rows stable, never to infer recency.
            rows = sorted(plays.items(), key=lambda pair: (pair[1], pair[0]), reverse=True)
            index = select('Remove one viewing', [f'{_when(stamp)} — #{key}' for key, stamp in rows])
            if index == -1:
                return 'cancelled'
            target = rows[index][0]
        if not fresh():
            return 'blocked'
    except Exception:
        return 'blocked'
    return session.choose(operation, lambda intent: confirm(describe(intent)), viewing_id=target,
                          watched_at=watched_at if operation == 'mark_watched' else None)
