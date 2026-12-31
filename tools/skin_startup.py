"""Present one R9C decision on a local recording from Home or Search."""
from dataclasses import dataclass

from tools.skin_resume import resume_local


@dataclass(frozen=True, slots=True, repr=False)
class StartupMenu:
    """Display only. No default row, account, file path or edition identifier."""
    heading: str
    rows: tuple[str, ...]
    comparison: tuple[str, ...]


_ORIGIN = {'local': 'Local', 'trakt': 'Trakt', 'current': 'Current video',
           'trakt_completion': 'Trakt completion'}


def _time(seconds):
    # Rounding can hide the difference that triggered a duration review.
    if seconds != int(seconds):
        return f'{seconds} seconds'
    minutes, remainder = divmod(int(seconds), 60)
    return f'{minutes}:{remainder:02}'


def _activity(origin, stamp):
    when = stamp.isoformat(sep=' ').removesuffix('+00:00') + ' UTC' if stamp else 'time unknown'
    return f'{_ORIGIN[origin]} · {when}'


def _menu(choice, times):
    comparison = []
    for origin, edition, duration in choice.media:
        line = f'{_ORIGIN[origin]} · {_time(duration)}'
        if origin != 'current':
            line += f' · {edition} edition'
        comparison.append(line)

    rows = []
    for origin, position in choice.options:
        evidence = tuple(_activity(side, stamp) for side, stamp in times if origin in (side, 'both'))
        rows.append(' · '.join((f'Resume at {_time(position)}', *evidence)))
    heading = 'Check edition and duration' if comparison else 'Choose a starting position'
    return StartupMenu(heading, (*rows, 'Start from beginning', 'Cancel'), tuple(comparison))


def _answer(choice, actions, times, picker):
    answer = picker(_menu(choice, times))
    if type(answer) is int:
        if answer == -1:
            return 'cancel'
        index = answer - len(choice.options)
        if 0 <= index < len(actions):
            return actions[index]
        return answer
    # Never accept internal action strings from a display.
    return answer if type(answer) is tuple else None


def choose_startup(source, callbacks, *, started_ns, as_of, read, picker, confirm=None):
    """Present a separate picker after AV start. Never seek or synthesize a sample.

    Return a row index or -1 for Back. For a media comparison, confirm(menu,
    index) must return True to accept a resume row or False to cancel.
    A single dialog without this callback must return ('confirm', index)
    for an explicitly confirmed resume row.
    """
    if not callable(picker) or confirm is not None and not callable(confirm):
        return 'stale', None

    def prompt(choice, actions, times):
        return _answer(choice, actions, times, picker)

    def review(choice, times, index):
        return confirm(_menu(choice, times), index)

    return resume_local(source, callbacks, started_ns=started_ns, as_of=as_of, read=read, prompt=prompt,
                        confirm=review if confirm is not None else None)
