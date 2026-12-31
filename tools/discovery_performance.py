"""Run python3 -m tools.discovery_performance for synthetic Video menu costs.

Reader waits advance a virtual clock without sleeping. Wall samples measure
discover() through first picker entry (or an empty return), including saved-view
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


def _sample(scope=None, *, matches=(), failed=None, unknown=None, allow_search=False, request_search=False):
    row = dict(item_ref='a' * 64, kind='movie', trakt_id=42, id='trakt:movie:42', playable=False, watched=None)
    origin = ListOrigin('b' * 64, dict(items=[row], unsupported_count=0, guard=lambda: None), 0)
    reads = dict.fromkeys(_FILES, 0)
    wait = deliberation = external_reads = 0
    menu = WidgetSource(7, lambda: False, lambda: 7, clock=lambda: wait + deliberation)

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

    def alternatives(title):
        nonlocal wait, external_reads
        external_reads += 1
        wait += 700_000_000
        return [dict(identity=title, generation=7, authorized=True, fixture=f'cloud:alternative{i}')
                for i in range(20)]

    offers = []

    def picker(labels, unavailable, can_search):
        nonlocal deliberation
        elapsed = perf_counter_ns() - start
        if can_search is not (allow_search and scope is None and not external_reads):
            raise ValueError('unexpected_search_option')
        offers.append((elapsed, wait, len(labels), unavailable))
        deliberation += 30_000_000_000
        return 'search' if can_search and request_search else -1

    readers = {group: reader(group) for group in _FILES}
    start = perf_counter_ns()
    result = menu.discover(origin, requested=True, picker=picker, scope=scope, search=alternatives,
                           reviewed=True, configured=True, enabled=allow_search, **readers)
    elapsed = perf_counter_ns() - start
    timing = menu.timing
    if (result != ('cancelled' if offers else 'empty') or len(offers) > 2
            or external_reads != timing.automatic_calls + timing.manual_calls or external_reads > 1
            or timing.total_ns != wait or (request_search and not timing.manual_calls)
            or menu.recorded or menu.media_recorded or menu.cloud_recorded or menu.host_recorded):
        raise ValueError('unexpected_discovery')
    first_selectable = next((cost for _, cost, count, _ in offers if count), None)
    if timing.first_selectable_ns != first_selectable:
        raise ValueError('unexpected_offer')
    wall, first_wait, choices, unavailable = offers[0] if offers else (elapsed, None, 0, ())
    return dict(reads=reads, external_reads=external_reads, automatic_calls=timing.automatic_calls,
                manual_calls=timing.manual_calls, waits_ns=menu.waits_ns, choices=choices,
                final_choices=offers[-1][2] if offers else 0, unavailable=unavailable,
                first_match_wait_ns=timing.first_match_ns, first_picker_wait_ns=first_wait,
                first_selectable_wait_ns=timing.first_selectable_ns, reader_wait_ns=timing.total_ns,
                picker_opened=bool(offers), wall_ns=wall)


def _measure(**case):
    samples = [_sample(**case) for _ in range(7)]
    wall = median_low([sample.pop('wall_ns') for sample in samples])
    if any(sample != samples[0] for sample in samples):
        raise ValueError('inconsistent_discovery')
    summary = samples[0]
    # Keep observed overhead separate from the modeled end-to-end delay.
    summary['median_wall_ns'] = wall
    summary['modeled_to_picker_ns'] = wall + summary['first_picker_wait_ns'] if summary['picker_opened'] else None
    return summary


def measure():
    """Compare scoped, combined and opt-in synthetic alternatives on the same saved row."""
    return dict(local=_measure(scope='local', matches=tuple(_FILES)),
                combined=_measure(matches=tuple(_FILES)), empty=_measure(),
                local_with_failure=_measure(matches=('local',), failed='cloud'),
                failed=_measure(failed='cloud'), unknown=_measure(unknown='supplied'),
                supplied=_measure(scope='supplied', matches=tuple(_FILES)),
                cloud=_measure(scope='cloud', matches=tuple(_FILES)),
                enabled_match=_measure(matches=('local',), allow_search=True),
                enabled_absent=_measure(allow_search=True),
                enabled_timeout=_measure(failed='cloud', allow_search=True),
                manual_match=_measure(matches=tuple(_FILES), allow_search=True, request_search=True),
                manual_timeout=_measure(failed='cloud', allow_search=True, request_search=True),
                scoped_empty=_measure(scope='cloud', matches=('local',)),
                scoped_unknown=_measure(scope='supplied', matches=('local',), unknown='supplied'),
                scoped_failure=_measure(scope='cloud', matches=('local',), failed='cloud'))


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
