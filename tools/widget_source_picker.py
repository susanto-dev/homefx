"""Bounded personal source choices for a saved Video recording."""
from dataclasses import dataclass

from tools.source_wait import duration, source_wait


@dataclass(frozen=True, slots=True)
class WidgetSourceMenu:
    """Display only. Numbers refer to the full menu, replies to the visible rows."""
    choices: tuple[str, ...]
    unknown: tuple[str, ...]
    pending: tuple[str, ...]
    wait: str
    ranges: bool = False
    other_ranges: tuple[str, ...] = ()
    finish: str | None = None
    retries: tuple[str, ...] = ()


_LABELS = {
    ('local', 'local'): 'Local file',
    ('supplied', 'direct'): 'Supplied link',
    ('supplied', 'host'): 'Supplied host link',
    ('supplied', 'cloud'): 'Supplied RD Cloud link',
    ('cloud', 'cloud'): 'RD Cloud item',
}


_RETRIES = {'local': 'Retry local media', 'supplied': 'Retry supplied links', 'cloud': 'Retry RD Cloud'}


def _compact_choice(prompt, labels, unknown, pending, current, timing, *, finish_on_page=False,
                    retry_groups=(), previous=None):
    """Choose within this one validated discovery pass. No fixture names leave it."""
    choices = tuple(f'{position + 1}. {_LABELS[origin, route]}' for origin, route, position in labels)
    wait = source_wait(timing)
    if previous is not None:
        before, after = previous.total_ns, timing.total_ns
        total = 'unavailable' if before is None or after is None else duration(before + after)
        wait += f' · Total including retry: {total}'
    retries = tuple(_RETRIES[group] for group in retry_groups)

    def retry(answer):
        if (type(answer) is tuple and len(answer) == 2 and type(answer[0]) is str and answer[0] == 'retry'
                and type(answer[1]) is int and 0 <= answer[1] < len(retry_groups)):
            return 'retry', retry_groups[answer[1]]
        return None

    finish = 'Finish checking' if pending else None
    start = 0
    alternatives = ()
    if len(choices) > 10:
        pages = tuple(choices[i:i + 10] for i in range(0, len(choices), 10))
        ranges = tuple(f'{page[0]} – {page[-1]}' if len(page) > 1 else page[0] for page in pages)
        selected = prompt(WidgetSourceMenu(ranges, unknown, pending, wait, ranges=True, finish=finish, retries=retries))
        if request := retry(selected):
            return request
        if selected is None or type(selected) is int and selected == -1:
            return -1
        if pending and type(selected) is str and selected == 'finish':
            return selected
        if type(selected) is not int or not 0 <= selected < len(pages):
            return None
        if not current():
            return -1
        start = 10 * selected
        alternatives = tuple((i * 10, label) for i, label in enumerate(ranges) if i != selected)
        if not finish_on_page:
            finish = None

    others = tuple(label for _, label in alternatives)
    visible = choices[start:start + 10]
    answer = prompt(WidgetSourceMenu(visible, unknown, pending, wait, other_ranges=others,
                                     finish=finish, retries=() if others else retries))
    if not others and (request := retry(answer)):
        return request
    if (others and type(answer) is tuple and len(answer) == 2 and type(answer[0]) is str
            and answer[0] == 'range' and type(answer[1]) is int and 0 <= answer[1] < len(others)):
        if not current():
            return -1
        start = alternatives[answer[1]][0]
        visible = choices[start:start + 10]
        answer = prompt(WidgetSourceMenu(visible, unknown, pending, wait, finish=finish))
    if finish and type(answer) is str and answer == 'finish':
        return answer
    if answer is None or type(answer) is int and answer == -1:
        return -1
    # A stray visible index could still be a valid raw choice on a different page.
    if type(answer) is not int or not 0 <= answer < len(visible):
        return None
    return labels[start + answer][2]
