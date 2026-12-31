"""Offline Source Selection for the two recording targets in SkinSource."""
from dataclasses import dataclass

from tools.skin_source import SkinSource


@dataclass(frozen=True, slots=True)
class SourceMenu:
    """Display text only. An empty choice list leaves only Back available."""
    choices: tuple[str, ...]
    notices: tuple[str, ...]
    wait: str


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


def source_picker(source, prompt):
    """Pass as picker to this SkinSource or its HomeRemote request.

    Prompt once with a SourceMenu. Return a zero-based visible choice or
    -1/None for Back. The original picker owns validation and dispatch.
    No external search or resolution is installed on this recording path.
    """
    if type(source) is not SkinSource or not callable(prompt):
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
        menu = SourceMenu(tuple(choices), tuple(notices), _wait(source.timing))
        answer = prompt(menu)
        if answer is None or type(answer) is int and answer == -1:
            return -1
        if type(answer) is not int or not 0 <= answer < len(positions):
            # Never forward an invalid visible index. It may be a valid
            # raw index for a different item in the original snapshot.
            raise ValueError('invalid_source_choice')
        return positions[answer]

    return pick
