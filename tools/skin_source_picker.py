"""Offline Source Selection for the two recording targets in SkinSource."""
from dataclasses import dataclass

from tools.skin_source import SkinSource, _RetryGroup, _SourceRange
from tools.source_discovery import _FINISH


@dataclass(frozen=True, slots=True)
class SourceMenu:
    """Display text only. Retry labels have their own zero-based indices."""
    choices: tuple[str, ...]
    notices: tuple[str, ...]
    wait: str
    ranges: bool = False
    retries: tuple[str, ...] = ()
    finish: str | None = None
    other_ranges: tuple[str, ...] = ()


_GROUPS = {'local': 'local media', 'supplied': 'supplied links', 'cloud': 'RD Cloud'}
_PLAYABLE = {('local', 'local'): 'Local file', ('supplied', 'direct'): 'Supplied link'}
_UNSUPPORTED = {
    ('supplied', 'host'): 'Supplied host links',
    ('supplied', 'cloud'): 'Supplied RD Cloud links',
    ('cloud', 'cloud'): 'RD Cloud items',
}


def _duration(ns):
    if 0 < ns < 1_000_000:
        return '<1 ms'
    return f'{ns // 1_000_000} ms'


def _wait(timing):
    if timing.total_ns is None:
        return 'Source check time unavailable'
    elapsed = _duration(timing.total_ns)
    total = f'Sources checked in {elapsed}'
    if timing.first_match_ns is None:
        return total
    first = _duration(timing.first_match_ns)
    return total if first == elapsed else f'First match in {first} · {total}'


def _range_label(items):
    return f'{items[0]} – {items[-1]}' if len(items) > 1 else items[0]


def source_picker(source, prompt, *, compact=False, retry_groups=(), _previous=None, _skipped=()):
    """Pass as picker to this SkinSource or its HomeRemote request.

    Compact menus offer up to ten visible choices at a time. Even a
    single last item needs explicit selection after its range opens.
    Return a zero-based visible choice from each SourceMenu prompt or
    -1/None for Back. When offered, ('retry', index) opens a single
    fresh check of one failed group. Never reuse the earlier choices.
    Reply 'finish' when menu.finish is offered to complete skipped checks.
    On the first compact page, ('range', index) switches once to a
    zero-based entry in other_ranges without repeating the readers.
    Back still cancels. A replacement page requires a fresh choice.
    No external search or resolution is installed on this recording path.
    """
    if type(source) is not SkinSource or not callable(prompt) or type(compact) is not bool:
        raise ValueError('invalid_source_picker')

    def pick(labels, unknown, can_search):
        if can_search is not False:
            raise ValueError('unsupported_search')
        choices, positions, unsupported = [], [], {}
        numbers = dict.fromkeys(_GROUPS, 0)
        for origin, route, position in labels:
            numbers[origin] += 1
            key = origin, route
            if key in _PLAYABLE:
                choices.append(f'{_PLAYABLE[key]} {numbers[origin]}')
                positions.append(position)
            else:
                name = _UNSUPPORTED[key]
                unsupported[name] = unsupported.get(name, 0) + 1

        notices = [f'Skipped {_GROUPS[group]}' if group in _skipped else f'Could not check {_GROUPS[group]}'
                   for group in unknown]
        notices.extend(f'{name} unavailable here ({count})' for name, count in unsupported.items())
        wait = _wait(source.timing)
        if _previous is not None:
            before, after = _previous.total_ns, source.timing.total_ns
            elapsed = 'unavailable' if before is None or after is None else _duration(before + after)
            wait += f' · Total including retry: {elapsed}'
        notices = tuple(notices)
        failed = tuple(group for group in unknown if group in retry_groups and group not in _skipped)
        retries = tuple(f'Retry {_GROUPS[group]}' for group in failed)

        def ask(items, *, ranges=False, root=True, alternatives=()):
            nonlocal _skipped
            offer = retries if root else ()
            finish = 'Finish checking' if root and _skipped else None
            others = tuple(label for _, label in alternatives)
            answer = prompt(SourceMenu(items, notices, wait, ranges, offer, finish, others))
            if (others and type(answer) is tuple and len(answer) == 2
                    and type(answer[0]) is str and answer[0] == 'range'
                    and type(answer[1]) is int and 0 <= answer[1] < len(others)):
                start = alternatives[answer[1]][0]
                return _SourceRange(lambda: select(start, root=False))
            if finish and type(answer) is str and answer == 'finish':
                _skipped = ()
                return _FINISH
            if (offer and type(answer) is tuple and len(answer) == 2
                    and type(answer[0]) is str and answer[0] == 'retry'
                    and type(answer[1]) is int and 0 <= answer[1] < len(offer)):
                fresh = source_picker(source, prompt, compact=compact, _previous=source.timing)
                return _RetryGroup(failed[answer[1]], fresh)
            if answer is None or type(answer) is int and answer == -1:
                return -1
            if type(answer) is not int or not 0 <= answer < len(items):
                # A bad visible index may denote a different raw source.
                raise ValueError('invalid_source_choice')
            return answer

        def select(start, *, root=True, alternatives=()):
            items = choices[start:start + 10] if compact else choices
            index = ask(tuple(items), root=root, alternatives=alternatives)
            if index is _FINISH or type(index) in (_RetryGroup, _SourceRange):
                return index
            return -1 if index == -1 else positions[start + index]

        if compact and len(choices) > 10:
            ranges = tuple(_range_label(choices[i:i + 10]) for i in range(0, len(choices), 10))
            group = ask(ranges, ranges=True)
            if group is _FINISH or type(group) is _RetryGroup or group == -1:
                return group
            alternatives = tuple((i * 10, label) for i, label in enumerate(ranges) if i != group)
            return _SourceRange(lambda: select(group * 10, root=False, alternatives=alternatives))
        return select(0)

    return pick
