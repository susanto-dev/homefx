"""Run python3 -m tools.discovery_performance for synthetic Video menu costs.

Reader waits advance a virtual clock without sleeping. Wall samples measure
discover() through picker entry (or an empty return), including saved-view
checks and validation, excluding fixture setup and picker decisions. Neither
clock measures Kodi rendering, device latency or an actual provider.
"""
import json
from statistics import median_low
from time import perf_counter_ns

from tools.list_origin import ListOrigin
from tools.widget_source import WidgetSource


_FILES = dict(local='/homefx-rehearsal/movie{}.mkv', supplied='https://media.example/movie{}.mp4',
              cloud='cloud:movie{}')
_WAIT_MS = dict(local=4, supplied=6, cloud=90)


def _sample(scope=None, *, matches=(), failed=None, unknown=None):
    row = dict(item_ref='a' * 64, kind='movie', trakt_id=42, id='trakt:movie:42', playable=False, watched=None)
    origin = ListOrigin('b' * 64, dict(items=[row], unsupported_count=0, guard=lambda: None), 0)
    reads = dict.fromkeys(_FILES, 0)
    wait = 0
    menu = WidgetSource(7, lambda: False, lambda: 7, clock=lambda: wait)

    def reader(group):
        def read(title):
            nonlocal wait
            reads[group] += 1
            if group == failed:
                wait += 500_000_000
                raise TimeoutError
            wait += _WAIT_MS[group] * 1_000_000
            if group == unknown:
                return None
            if group not in matches:
                return []
            # Stress the per-group limit, not just a single successful grant.
            return [dict(identity=title, generation=7, authorized=True, fixture=_FILES[group].format(i))
                    for i in range(20)]
        return read

    offers = []

    def picker(labels, unavailable, can_search):
        offers.append((perf_counter_ns() - start, len(labels), unavailable, can_search))
        return -1

    readers = {group: reader(group) for group in _FILES}
    start = perf_counter_ns()
    result = menu.discover(origin, requested=True, picker=picker, scope=scope, **readers)
    elapsed = perf_counter_ns() - start
    timing = menu.timing
    if (result != ('cancelled' if offers else 'empty') or len(offers) > 1
            or timing.automatic_calls or timing.manual_calls or timing.total_ns != wait
            or menu.recorded or menu.media_recorded or menu.cloud_recorded or menu.host_recorded):
        raise ValueError('unexpected_discovery')
    wall, choices, unavailable, search = offers[0] if offers else (elapsed, 0, (), False)
    if search or timing.first_selectable_ns != (wait if choices else None):
        raise ValueError('unexpected_offer')
    return dict(reads=reads, external_reads=timing.automatic_calls + timing.manual_calls,
                choices=choices, unavailable=unavailable, first_match_wait_ns=timing.first_match_ns,
                reader_wait_ns=timing.total_ns, picker_opened=bool(offers), wall_ns=wall)


def _measure(**case):
    samples = [_sample(**case) for _ in range(7)]
    wall = median_low([sample.pop('wall_ns') for sample in samples])
    if any(sample != samples[0] for sample in samples):
        raise ValueError('inconsistent_discovery')
    summary = samples[0]
    # Keep observed overhead separate from the modeled end-to-end delay.
    summary['median_wall_ns'] = wall
    summary['modeled_to_picker_ns'] = wall + summary['reader_wait_ns'] if summary['picker_opened'] else None
    return summary


def measure():
    """Compare identical personal readers with and without explicit scope."""
    return dict(local=_measure(scope='local', matches=tuple(_FILES)),
                combined=_measure(matches=tuple(_FILES)), empty=_measure(),
                local_with_failure=_measure(matches=('local',), failed='cloud'),
                failed=_measure(failed='cloud'), unknown=_measure(unknown='supplied'),
                supplied=_measure(scope='supplied', matches=tuple(_FILES)),
                cloud=_measure(scope='cloud', matches=tuple(_FILES)),
                scoped_empty=_measure(scope='cloud', matches=('local',)),
                scoped_unknown=_measure(scope='supplied', matches=('local',), unknown='supplied'),
                scoped_failure=_measure(scope='cloud', matches=('local',), failed='cloud'))


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
