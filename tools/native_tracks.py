"""Offline manual subtitle choice against a recording player."""

import re
from inspect import getattr_static
from types import FunctionType, MethodType


def _snapshot(values):
    if type(values) not in (list, tuple) or len(values) > 64:
        raise ValueError('invalid_streams')
    if any(type(value) is not str or len(value) > 256 for value in values):
        raise ValueError('invalid_stream')
    return tuple(values)


def _read_streams(player, active):
    values = player.getAvailableSubtitleStreams()
    snapshot = _snapshot(values)
    # The ownership probe can pump a callback that edits a shared stream list.
    if active() is not True or _snapshot(values) != snapshot:
        return None
    return snapshot


def _streams(player, active):
    # A detached list cannot reveal changes to the player during the first
    # ownership check. Take one more guarded sample, never poll or retry.
    streams = _read_streams(player, active)
    if streams and _read_streams(player, active) != streams:
        return None
    return streams


def _language(value):
    # Kodi can return a fallback name, including a filename.
    return value.lower() if re.fullmatch('[a-zA-Z]{2,3}', value) else None


def _label(number, value, preferred):
    code = _language(value)
    suffix = ' (preferred)' if code and code == preferred else ''
    return f"{number}. {code or 'Unknown'}{suffix}"


_STALE = object()
_NO_MATCH = object()


def _compact_track(picker, labels, streams, preferred, attached, *, language=None, _corrected=False):
    """Navigate one guarded snapshot. Only the final reply names a stream.

    The unfiltered range menu or numbered page accepts ('language', code)
    once to narrow to exact matches. A single match still needs a pick.
    Narrowing keeps the original range correction budget.
    On the first track page, ('range', index) may switch once to a
    different zero-based range from the original menu. Back cancels.
    """
    codes = tuple(_language(value) or 'Unknown' for value in streams)
    hint = preferred.lower() if preferred else None
    positions = range(len(streams))
    if language is not None:
        # Keep duplicates and the recorder's original numbering. Only
        # visible menu indices change; guards still compare every stream.
        positions = tuple(i for i, code in enumerate(codes) if code == language)
        if not positions:
            return _NO_MATCH
        labels = tuple(labels[i] for i in positions)
        codes = tuple(codes[i] for i in positions)

    def visible_index(index, size):
        if index is None or type(index) is int and index == -1:
            return -1
        # An invalid visible index might be a valid index in the full menu.
        return index if type(index) is int and 0 <= index < size else None

    def narrow(reply):
        if language is not None or len(reply) != 2 or type(reply[0]) is not str or reply[0] != 'language':
            return None
        code = _language(reply[1]) if type(reply[1]) is str else None
        if code is None:
            return None
        if not attached():
            return _STALE
        # The unfiltered labels still carry their original stream numbers.
        # A filtered menu cannot enter this branch a second time.
        return _compact_track(picker, labels, streams, preferred, attached,
                              language=code, _corrected=_corrected)

    def track_page(start):
        group = codes[start:start + 10]
        return picker(labels[start:start + 10], group.index(hint) if hint in group else 0)

    start = 0
    ranges = []
    if len(labels) > 10:
        for offset in range(0, len(labels), 10):
            group = codes[offset:offset + 10]
            end = offset + len(group)
            if language is None:
                span = f'Tracks {offset + 1}–{end}' if len(group) > 1 else f'Track {end}'
            else:
                span = f'Matches {offset + 1}–{end}' if len(group) > 1 else f'Match {end}'
            ranges.append(f'{span} · {", ".join(dict.fromkeys(group))}')
        reply = picker(tuple(ranges), codes.index(hint) // 10 if hint in codes else 0)
        if type(reply) is tuple:
            return narrow(reply)
        choice = visible_index(reply, len(ranges))
        if choice is None or choice == -1:
            return choice
        if not attached():
            return _STALE
        start = choice * 10
    reply = track_page(start)
    if (not _corrected and type(reply) is tuple and len(reply) == 2 and type(reply[0]) is str and reply[0] == 'range'
            and type(reply[1]) is int and 0 <= reply[1] < len(ranges) and reply[1] * 10 != start):
        if not attached():
            return _STALE
        _corrected = True
        start = reply[1] * 10
        reply = track_page(start)
    if type(reply) is tuple:
        return narrow(reply)
    index = visible_index(reply, min(10, len(labels) - start))
    return index if index is None or index == -1 else positions[start + index]


def _same_control(original, current):
    # Python creates a fresh bound method on each lookup.
    return original is current or (
        type(original) is type(current) is MethodType
        and original.__self__ is current.__self__
        and original.__func__ is current.__func__
    )


def _valid_track_filter(compact, language):
    if type(compact) is not bool:
        return False
    return language is None or (compact and type(language) is str and _language(language) is not None)


def pick_track(player, picker, active, preferred=None, *, prepare=None, compact=False, language=None):
    """Require an explicit index, then recheck the same list and playback.

    Equal language lists cannot prove track identity. Binding checks detect
    replaced controls. Proxy lookups must be side-effect free and cannot
    prove identity behind an unchanged callable. A normal void
    return records dispatch only. Never retry a possibly issued selection.
    """
    if not _valid_track_filter(compact, language):
        return 'invalid'
    if preferred is not None:
        if type(preferred) is not str or not re.fullmatch('[a-zA-Z]{2,3}', preferred):
            return 'invalid'
        preferred = preferred.lower()
    try:
        if active() is not True:
            return 'stale'
        setter = getattr_static(player, 'setSubtitleStream', None)
        getter = getattr_static(player, 'getAvailableSubtitleStreams', None)
        # A descriptor can redirect either half of the interaction without
        # changing its binding. Reject it before invoking the lookup.
        for binding in (setter, getter):
            if type(binding) is not FunctionType and getattr_static(type(binding), '__get__', None) is not None:
                return 'stale'
        select = player.setSubtitleStream
        if not callable(select):
            return 'unavailable'
        read = player.getAvailableSubtitleStreams
        if not callable(read):
            return 'unavailable'

        def setter_bound():
            return getattr_static(player, 'setSubtitleStream', None) is setter

        def bound():
            # Check concrete bindings without invoking replacement descriptors.
            # For proxy-only methods compare the resolved receiver and function.
            return (setter_bound() and getattr_static(player, 'getAvailableSubtitleStreams', None) is getter
                    and (setter is not None or _same_control(select, player.setSubtitleStream))
                    and (getter is not None or _same_control(read, player.getAvailableSubtitleStreams)))

        def current():
            # The ownership probe itself can redirect either control.
            return active() is True and bound()

        if not current():
            return 'stale'
        streams = _streams(player, current)
        if streams is None:
            return 'stale'
        if not streams:
            return 'unavailable'
        labels = tuple(_label(i, value, preferred) for i, value in enumerate(streams, 1))
        if compact:
            # Recorder readers may return detached lists. Recheck the raw
            # streams after range selection, even if both labels say Unknown.
            def unchanged():
                return current() and _streams(player, current) == streams

            choice = _compact_track(picker, labels, streams, preferred, unchanged,
                                    language=language.lower() if language is not None else None)
        else:
            choice = picker(labels)
        if choice is _STALE or active() is not True:
            return 'stale'
        if choice is _NO_MATCH:
            return 'no_match'
        if type(choice) is not int or not -1 <= choice < len(streams):
            return 'invalid'
        if choice == -1:
            return 'cancelled'
        # Resolve the control again before the final stream check. The
        # picker or lookup may change ownership or reorder tracks.
        # Even resolving a replacement descriptor can restore the old
        # binding, hiding the change from the subsequent stream checks.
        if not setter_bound():
            return 'stale'
        control = player.setSubtitleStream
        if not callable(control):
            return 'unavailable'
        if not _same_control(select, control) or not current() or _streams(player, current) != streams:
            return 'stale'
        # A recorder may reserve this one call. This hook is local only:
        # no I/O, player probes or callbacks between validation and dispatch.
        if prepare is not None and prepare(choice) is not True:
            return 'stale'
    except Exception:  # noqa: BLE001 - never expose player or picker exception text
        return 'unavailable'

    try:
        if select(choice) is not None or active() is not True:
            return 'uncertain'
        # The stream at this index can change during the void setter.
        if (setter_bound() and _same_control(select, player.setSubtitleStream)
                and current() and _streams(player, current) == streams):
            return 'selected'
    except Exception:  # noqa: BLE001 - the setter may already have applied the change
        return 'uncertain'
    return 'uncertain'
