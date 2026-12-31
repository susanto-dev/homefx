"""Offline source menu. Only fabricated observations and injected callbacks.

Each group is a completed snapshot for the current title and profile. An empty
list means the check established absence (or was inapplicable). None, a failed
read, or an invalid batch cannot establish absence. The caller must discard
snapshots on profile changes and supply Enter-a-link input before this pass.
"""
import re

from tools.direct_selection import _fixture_link, _title
from tools.native_playback import _blocked_owner, _check_fixture
from resources.lib.playback_events import _integer


_CLOUD = re.compile(r'cloud:[A-Za-z0-9_-]{1,64}')
_DIRECT = re.compile(r'https://media\.example/[A-Za-z0-9_-]{1,64}\.(mp4|mkv)')


def _same_title(identity, title):
    """Compare with the validated, detached movie or episode from _title."""
    if type(identity) is not dict or len(identity) != len(title):
        return False
    snapshot = identity.copy()
    if len(snapshot) != len(title):
        return False
    for key, value in snapshot.items():
        # Reject subclasses before hashing or comparing. The trusted title
        # contains only exact strings and integers, never a missing value.
        if type(key) is not str:
            return False
        expected = title.get(key)
        if expected is None or type(value) is not type(expected) or value != expected:
            return False
    return True


def _grant(row, title, generation):
    """Check mutable source fields before classifying or reusing a fixture."""
    if type(row) is not dict or len(row) != 4:
        raise ValueError
    item = row.copy()
    for key in item:
        if type(key) is not str:
            raise ValueError
    if (len(item) != 4 or item.get('authorized') is not True
            or type(item.get('generation')) is not int or item['generation'] != generation
            or type(item.get('fixture')) is not str or not _same_title(item.get('identity'), title)):
        raise ValueError
    return item


def _group(origin, rows, title, generation):
    """Validate the whole group, separating discovery origin from resolution."""
    if type(rows) not in (tuple, list) or len(rows) > 20:
        raise ValueError
    choices = []
    for row in tuple(rows):
        item = _grant(row, title, generation)
        fixture = item['fixture']
        # Every caller supplies a detached _title. _grant compared every
        # field and scalar type, so only the route-specific fixture check
        # remains here. The selected recorder still validates its own input.
        if origin == 'local':
            _check_fixture(fixture)
            route = 'local'
        elif _CLOUD.fullmatch(fixture):
            route = 'cloud'
        elif origin == 'cloud':
            raise ValueError
        elif _fixture_link(fixture):
            route = 'host'
        elif _DIRECT.fullmatch(fixture):
            route = 'direct'
        else:
            raise ValueError
        choices.append((origin, route, fixture))
    return choices


def choose_source(identity, generation, *, local, supplied, cloud, picker, selected,
                  cancelled, current_generation, search=None, reviewed=False,
                  configured=False, enabled=False):
    """Rehearse one menu, at most one external query and one explicit choice.

    picker(labels, unavailable_groups, can_search) returns a zero-based index,
    -1 for Back or 'search' for manual alternatives. selected receives only
    the chosen fixture for further checks. It must recheck the session and
    confirm rights/host support before any simulated resolution or dispatch.
    """
    title = _title(identity)
    if (title is None or not _integer(generation, 1)
            or not callable(picker) or not callable(selected)):
        return 'invalid'
    choices, unavailable, seen = [], [], set()

    def append(origin, rows):
        try:
            group = _group(origin, rows, title, generation)
        except ValueError:
            unavailable.append(origin)
            return
        for choice in group:
            # A supplied link may already identify a personal cloud item.
            if choice[2] not in seen:
                choices.append(choice)
                seen.add(choice[2])

    append('local', local)
    append('supplied', supplied)
    append('cloud', cloud)
    can_search = reviewed is True and configured is True and enabled is True and callable(search)
    discover = can_search and not choices and not unavailable
    while True:
        blocked = _blocked_owner(cancelled, current_generation, generation)
        if blocked is not None:
            return blocked.value
        if discover:
            can_search = discover = False
            try:
                results = search(title.copy())
            except Exception:
                results = None
            append('external', results)
            continue

        if not choices and not unavailable:
            return 'empty'
        labels = tuple((origin, route, i) for i, (origin, route, _) in enumerate(choices))
        try:
            answer = picker(labels, tuple(unavailable), can_search)
        except Exception:
            return 'unavailable'
        if can_search and type(answer) is str and answer == 'search':
            discover = True
            continue
        if type(answer) is not int or not 0 <= answer < len(choices):
            return 'cancelled' if type(answer) is int and answer == -1 else 'invalid'
        blocked = _blocked_owner(cancelled, current_generation, generation)
        if blocked is not None:
            return blocked.value
        try:
            selected(title.copy(), generation, *choices[answer])
        except Exception:
            return 'uncertain'
        return 'selected'
