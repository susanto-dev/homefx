"""Reader-only timing labels shared by the two offline source menus."""


def duration(ns):
    if 0 < ns < 1_000_000:
        return '<1 ms'
    return f'{ns // 1_000_000} ms'


def source_wait(timing):
    if timing.total_ns is None:
        return 'Source check time unavailable'
    elapsed = duration(timing.total_ns)
    total = f'Sources checked in {elapsed}'
    if timing.first_match_ns is None:
        return total
    first = duration(timing.first_match_ns)
    return total if first == elapsed else f'First match in {first} · {total}'
