"""Compare a saved Video widget with its first browse page after runtime recreation.

Run python3 -m tools.benchmark_widget_startup in a standalone interpreter.
Measure from a new Development Video invocation through successful directory
completion. Includes the in-memory service and Kodi doubles, excludes profile
setup, interpreter startup, real network, skin rendering and device latency.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import tracemalloc
from unittest.mock import patch
from urllib.parse import urlsplit

from tools import benchmark_widget_load as load


def _target(work, paged):
    widget = work.targets['personal']
    route, params = load.dev.routes.parse(widget)
    work.assertEqual(route, 'trakt_list')
    ok, picker = work.open(work.setup_service, '?route=trakt_browse_sources')
    work.assertTrue(ok)
    matches = [url for url, _, folder in picker.rows if folder and
               load.dev.routes.parse(urlsplit(url).query) == ('trakt_list_page', dict(params, page=1))]
    work.assertEqual(len(matches), 1)
    page = '?' + urlsplit(matches[0]).query
    return (page if paged else widget), params['ref']


def _validate(work, service, screen, ref, paged):
    work.assertEqual(screen.ends, [(True, False)])
    work.assertFalse(screen.details or screen.folders)
    work.assertTrue(all(sock.closed for sock in service.sockets))
    work.assertEqual(len(service.sockets), len(service.requests))
    paths = []
    for host, method, path, body in service.requests:
        work.assertEqual((host, method, body), ('api.trakt.tv', 'GET', None))
        paths.append(path)
    work.assertCountEqual(paths, [load.SETTINGS, *load.INDEXES, *load.PERSONAL])
    rows = list(screen.rows)
    if paged:
        url, _, folder = rows.pop()
        work.assertTrue(folder)
        work.assertEqual(load.dev.routes.parse(urlsplit(url).query), ('trakt_list_page', dict(ref=ref, page=2)))
    expected = service.list_rows[:20] if paged else service.list_rows
    work.assertEqual(len(rows), 20 if paged else 101)
    for (url, item, folder), entry in zip(rows, expected, strict=True):
        route, params = load.dev.routes.parse(urlsplit(url).query)
        show = entry['type'] == 'show'
        work.assertEqual((route, params['ref'], folder), ('trakt_seasons' if show else 'trakt_details', ref, show))
        work.assertEqual(item.tag.values['ids'][0]['trakt'], str(entry[entry['type']]['ids']['trakt']))
    return dict(titles=len(rows), gets=len(paths), item_pages=sum(path in load.PERSONAL for path in paths))


def _sample(paged, memory):
    # Give both routes independent, identically selected profiles. Each open
    # creates a fresh runtime, screen and service. Only profile data survives.
    with TemporaryDirectory() as root:
        work = load._Workload()
        work.prepare(Path(root))
        target, ref = _target(work, paged)
        results = {}
        for offset, phase in enumerate(('first_open', 'reopen'), 1):
            service = load._Service(work, work.setup_service.elapsed + offset)
            service.tokens = dict(work.setup_service.tokens)
            if memory:
                tracemalloc.start()
            try:
                start = perf_counter_ns()
                ok, screen = work.open(service, target)
                elapsed = perf_counter_ns() - start
                if memory:
                    peak = tracemalloc.get_traced_memory()[1]
            finally:
                if memory:
                    tracemalloc.stop()
            work.assertTrue(ok)
            counts = _validate(work, service, screen, ref, paged)
            results[phase] = dict(counts, **({'peak_bytes': peak} if memory else {'directory_ns': elapsed}))
        return results


def measure():
    """Return aggregate costs only. Trace incremental Python allocations in separate runs."""
    if tracemalloc.is_tracing():
        raise RuntimeError('Existing memory trace')
    report = dict(live_network=False, tv_measurement=False)
    with patch('socket.create_connection', side_effect=AssertionError) as network, \
            patch('socket.getaddrinfo', side_effect=AssertionError) as dns:
        for name, paged in [('widget', False), ('browse_page', True)]:
            timing = _sample(paged, False)
            allocation = _sample(paged, True)
            for phase, values in timing.items():
                peak = allocation[phase].pop('peak_bytes')
                if allocation[phase] != {k: v for k, v in values.items() if k != 'directory_ns'}:
                    raise ValueError('Inconsistent directory reads')
                values['peak_bytes'] = peak
            report[name] = timing
        network.assert_not_called()
        dns.assert_not_called()
    return report


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
