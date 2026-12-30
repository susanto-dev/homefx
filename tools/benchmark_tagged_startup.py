"""Run python3 -m tools.benchmark_tagged_startup for offline local startup costs.

Time SourceDiscovery.choose through the first accepted tagged timer pair.
Reader and viewer waits advance a virtual clock. Host wall time excludes
fixture setup and the picker body. AV delivery and polling are immediate,
with no decoding, scheduling, device, service or real file involved.
"""
import json
from statistics import median_low
from time import perf_counter_ns

from tools.native_playback import EventResult
from tools.source_discovery import SourceDiscovery
from tools.source_handoff import LocalFixture


_FILES = dict(local='/homefx-rehearsal/episode{}.mkv', supplied='https://media.example/episode{}.mp4',
              cloud='cloud:episode{}')
_WAIT_MS = dict(local=4, supplied=6, cloud=90)


def _sample(*, scope=None, size=20, timeout=None, action='choose', viewer_ns=30_000_000_000):
    title = dict(kind='episode', show_trakt_id=21, season=2, episode=3)
    groups = {name: [dict(identity=title.copy(), generation=7, authorized=True, fixture=pattern.format(i))
                     for i in range(size)] for name, pattern in _FILES.items()}
    selected = groups['local'][-1]['fixture']
    now = 0
    reads, offers, records, timers = [], [], [], []

    def reader(name):
        def read(_):
            nonlocal now
            reads.append(name)
            now += (500 if name == timeout else _WAIT_MS[name]) * 1_000_000
            if name == timeout:
                raise TimeoutError
            return groups[name]
        return read

    def picker(labels, unavailable, _can_search):
        nonlocal now
        entered = perf_counter_ns()
        now += viewer_ns
        if action == 'revoke':
            # Even an unselected grant must remain authorized until dispatch.
            groups['local'][0]['authorized'] = False
        answer = -1 if action == 'back' or not labels else size - 1
        offers.append((entered, labels, unavailable, perf_counter_ns()))
        return answer

    def record(item, tag):
        records.append((perf_counter_ns(), item, tag))

    def position():
        timers.append('position')
        if action == 'timer_failure':
            raise TimeoutError
        return 0

    def duration():
        timers.append('duration')
        return 1800

    fixture = LocalFixture(record, lambda: selected, position, duration)
    menu = SourceDiscovery(7, lambda: False, lambda: 7, clock=lambda: now, local_fixture=fixture)

    def search(_):
        reads.append('external')
        return []

    readers = {name: reader(name) for name in _FILES}
    options = dict(readers, scope=scope, picker=picker, view_current=lambda: True, search=search,
                   reviewed=True, configured=True, enabled=True)
    start = perf_counter_ns()
    status, ticket = menu.choose(title, **options)
    finished = perf_counter_ns()
    [(entered, labels, unavailable, answered)] = offers
    record_ns = av_ns = sample_ns = None
    if action in ('back', 'revoke') or timeout == 'local':
        if status != 'cancelled' or records or timers:
            raise ValueError('unexpected_dispatch')
    else:
        [(recorded, item, tag)] = records
        if status != 'accepted' or item != selected or labels[size - 1] != ('local', 'local', size - 1):
            raise ValueError('wrong_selection')
        record_ns = recorded - answered
        adapter = menu.local_adapter
        tags = (tag,)
        started = adapter.capture('onAVStarted', origins=tags, at_ns=now)()
        delivered = perf_counter_ns()
        if started != EventResult.ACCEPTED:
            raise ValueError('start_rejected')
        av_ns = delivered - recorded
        result = adapter.sample(origins=tags, at_ns=now)
        finished = perf_counter_ns()
        if action == 'timer_failure':
            if result != EventResult.INVALID or timers != ['position']:
                raise ValueError('unexpected_sample')
            status = 'timer_failure'
        else:
            if result != EventResult.ACCEPTED or timers != ['position', 'duration']:
                raise ValueError('missing_sample')
            sample_ns = finished - delivered

    timing = menu.timing
    if (timing.automatic_calls or timing.manual_calls or timing.total_ns != now - viewer_ns
            or ticket is not None or 'external' in reads):
        raise ValueError('unexpected_discovery')
    wall = dict(to_picker=entered - start, choice_to_record=record_ns, record_to_av=av_ns,
                av_to_sample=sample_ns, total=finished - start - (answered - entered))
    return dict(status=status, reads=reads, external_reads=timing.automatic_calls + timing.manual_calls,
                choices=len(labels), unavailable=unavailable, records=len(records), timers=timers,
                reader_wait_ns=timing.total_ns, viewer_wait_ns=viewer_ns, wall_ns=wall)


def _measure(**case):
    samples = [_sample(**case) for _ in range(7)]
    walls = [s.pop('wall_ns') for s in samples]
    if any(s != samples[0] for s in samples):
        raise ValueError('inconsistent_startup')
    # Compute each median independently, including the complete trip to
    # sample or failure. Stage medians need not sum to the total median.
    medians = {stage: None if value is None else median_low([w[stage] for w in walls])
               for stage, value in walls[0].items()}
    return dict(samples[0], median_wall_ns=medians)


def measure():
    return dict(single=_measure(scope='local', size=1), local=_measure(scope='local'),
                combined=_measure(), cloud_timeout=_measure(timeout='cloud'),
                local_timeout=_measure(scope='local', timeout='local'),
                back=_measure(action='back'), revoked=_measure(action='revoke'),
                timer_failure=_measure(action='timer_failure'))


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
