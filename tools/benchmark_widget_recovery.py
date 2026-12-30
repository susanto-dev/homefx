"""Time saved Video folder recovery after a late synthetic 429.

Run python3 -m tools.benchmark_widget_recovery. Each directory opens in a
fresh runtime on the same temporary profile. Wall time covers the adapter,
profile and in-memory service through directory completion. The simulated
clock advances only between calls. No sleeping, network or skin rendering.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

from tools import benchmark_widget_load as load
from tools import benchmark_widget_startup as startup


_WAIT = 17


def _service(work, offset):
    service = load._Service(work, work.setup_service.elapsed + offset)
    service.tokens = dict(work.setup_service.tokens)
    return service


def _status(work, offset, remaining):
    # The local status dialog reads the durable wait outside the runtime
    # factory. Give just that module the same synthetic wall clock.
    service = _service(work, offset)
    with patch.object(load.dev.video, 'time', SimpleNamespace(time=service.wall)):
        ok, screen = work.open(service, '?action=status')
    work.assertTrue(ok)
    work.assertFalse(service.sockets or service.requests or screen.rows)
    [(_, message)] = screen.details
    unit = 'second' if remaining == 1 else 'seconds'
    wait = f'{remaining} {unit} remaining' if remaining else 'none active'
    work.assertIn(f'Local Trakt wait: {wait}.', message)
    return dict(virtual_seconds=offset, remaining_seconds=remaining, gets=0)


def _directory(work, target, ref, offset, *, phase):
    service = _service(work, offset)
    if phase == 'limited':
        service.throttle = (load.PERSONAL[-1], str(_WAIT))
    elif phase == 'empty':
        service.list_rows.clear()

    start = perf_counter_ns()
    ok, screen = work.open(service, target)
    elapsed = perf_counter_ns() - start
    report = dict(virtual_seconds=offset, directory_ns=elapsed, success=ok, gets=len(service.requests))
    if phase in ('limited', 'blocked'):
        work.assertFalse(ok)
        # A page 2 failure must not emit the first 100 titles or succeed as
        # an empty directory. During the wait even a sibling page stays local.
        expected = None if phase == 'limited' else []
        work.check_row('personal', service, ok, screen, expected=expected)
        work.assertIn(('category', 'Service or account limit reached. Try again later.'), screen.events)
        report.update(titles=None, tiles=0)
    elif phase == 'empty':
        work.assertTrue(ok)
        work.check_row('personal', service, ok, screen, expected=[load.SETTINGS, *load.INDEXES, load.PERSONAL[0]])
        work.assertIn(('category', 'No entries in this view.'), screen.events)
        report.update(titles=0, tiles=0)
    else:
        work.assertTrue(ok)
        counts = startup._validate(work, service, screen, ref, paged=False)
        report.update(titles=counts['titles'], tiles=len(screen.rows))
    return report


def measure():
    """Return aggregate directory costs and verified status readings only."""
    with TemporaryDirectory() as root, \
            patch('socket.create_connection', side_effect=AssertionError) as network, \
            patch('socket.getaddrinfo', side_effect=AssertionError) as dns:
        work = load._Workload()
        work.prepare(Path(root))
        page, ref = startup._target(work, True)
        saved = work.targets['personal']
        limited = 1
        resume = limited + _WAIT
        results = {
            'live_network': False,
            'tv_measurement': False,
            'first_open': _directory(work, saved, ref, 0, phase='loaded'),
            'limited': _directory(work, saved, ref, limited, phase='limited'),
            'wait_started': _status(work, limited, _WAIT),
            'blocked_page': _directory(work, page, ref, limited + 1, phase='blocked'),
            'blocked_widget': _directory(work, saved, ref, resume - 1, phase='blocked'),
            'wait_last_second': _status(work, resume - 1, 1),
            'wait_over': _status(work, resume, 0),
            'recovered': _directory(work, saved, ref, resume, phase='loaded'),
            'reopened': _directory(work, saved, ref, resume + 1, phase='loaded'),
            'empty_control': _directory(work, saved, ref, resume + 2, phase='empty'),
        }
        network.assert_not_called()
        dns.assert_not_called()
        return results


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
