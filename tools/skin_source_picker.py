"""Offline Source Selection for the two recording targets in SkinSource."""
from dataclasses import dataclass

from tools.skin_source import SkinSource, _SourceRange


@dataclass(frozen=True, slots=True)
class SourceMenu:
    """Display text only. An empty choice list leaves only Back available."""
    choices: tuple[str, ...]
    notices: tuple[str, ...]
    wait: str
    ranges: bool = False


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


def source_picker(source, prompt, *, compact=False):
    """Pass as picker to this SkinSource or its HomeRemote request.

    Compact menus offer up to ten visible choices at a time. Even a
    single last item needs explicit selection after its range opens.
    Return a zero-based visible choice from each SourceMenu prompt or
    -1/None for Back. The original picker owns validation and dispatch.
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

        notices = [f'Could not check {_GROUPS[group]}' for group in unknown]
        notices.extend(f'{name} unavailable here ({count})' for name, count in unsupported.items())
        wait = _wait(source.timing)
        notices = tuple(notices)

        def ask(items, *, ranges=False):
            answer = prompt(SourceMenu(items, notices, wait, ranges))
            if answer is None or type(answer) is int and answer == -1:
                return -1
            if type(answer) is not int or not 0 <= answer < len(items):
                # A bad visible index may denote a different raw source.
                raise ValueError('invalid_source_choice')
            return answer

        def select(start):
            items = choices[start:start + 10] if compact else choices
            index = ask(tuple(items))
            return -1 if index == -1 else positions[start + index]

        if compact and len(choices) > 10:
            ranges = tuple(_range_label(choices[i:i + 10]) for i in range(0, len(choices), 10))
            group = ask(ranges, ranges=True)
            if group == -1:
                return -1
            return _SourceRange(lambda: select(group * 10))
        return select(0)

    return pick
