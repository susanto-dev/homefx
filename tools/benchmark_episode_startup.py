"""Time a selected-list show and saved episode folder across new Video invocations.

Run python3 -m tools.benchmark_episode_startup. Uses synthetic history and
fresh runtimes in one interpreter. Timings exclude login, the parent widget,
fixture creation, interpreter startup, real network and skin rendering.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import tracemalloc
from unittest.mock import patch
from urllib.parse import urlsplit

from tools import benchmark_widget_load as load
from tools.benchmark_widget_startup import _validate


_INDEX = '/shows/20/seasons?extended=full'
_SEASONS = [f'/shows/20/seasons/{s}?extended=full' for s in (1, 2)]
_PROGRESS = '/shows/20/progress/watched?hidden=false&specials=false'
_PAUSES = '/sync/playback?page=1&limit=100'
_MEMBERSHIP = [load.SETTINGS, *load.INDEXES, *load.PERSONAL]


class _Series(load._Service):
    """Reverse provider order to expose stale or positional episode selection."""
    watched = 1

    def respond(self, host, method, path, body, headers):
        if path == _INDEX:
            return 200, [dict(number=s, ids=dict(trakt=200 + s), episode_count=24) for s in (1, 2)]
        if path in _SEASONS:
            season = _SEASONS.index(path) + 1
            return 200, [dict(season=season, number=n, ids=dict(trakt=2000 + season * 100 + n),
                              title=f'Synthetic episode {n}', first_aired='2020-01-01T00:00:00Z')
                         for n in range(24, 0, -1)]
        if path == _PROGRESS:
            return 200, dict(seasons=[dict(number=s, episodes=[
                dict(number=n, completed=n <= self.watched) for n in range(1, 25)]) for s in (1, 2)])
        return super().respond(host, method, path, body, headers)


def _directory(work, service, target, episodes, memory):
    if memory:
        tracemalloc.start()
    try:
        started = perf_counter_ns()
        ok, screen = work.open(service, target)
        elapsed = perf_counter_ns() - started
        if memory:
            peak = tracemalloc.get_traced_memory()[1]
    finally:
        if memory:
            tracemalloc.stop()
    work.assertTrue(ok)
    work.assertEqual(screen.ends, [(True, False)])
    work.assertFalse(screen.details or screen.folders)
    work.assertTrue(all(sock.closed for sock in service.sockets))
    paths = _MEMBERSHIP + ([_SEASONS[1]] if episodes else [_INDEX, *_SEASONS]) + [_PROGRESS, _PAUSES]
    work.assertCountEqual(service.requests, [('api.trakt.tv', 'GET', path, None) for path in paths])
    _, parent = load.dev.routes.parse(target)
    work.assertEqual(len(screen.rows), 24 if episodes else 2)
    for n, (url, item, folder) in enumerate(screen.rows, 1):
        values = item.tag.values
        work.assertEqual(values['ids'][0]['tvshow.trakt'], '20')
        work.assertEqual(folder, not episodes)
        target_url = urlsplit(url)
        work.assertEqual((target_url.scheme, target_url.netloc), ('plugin', load.dev.video.ADDON_ID))
        child = load.dev.routes.parse(target_url.query)
        if episodes:
            work.assertEqual(child, ('trakt_episode_details', dict(parent, episode=n)))
            work.assertEqual(values['ids'][0]['trakt'], str(2200 + n))
            work.assertEqual(values['playcount'], int(n <= service.watched))
        else:
            work.assertEqual(child, ('trakt_episodes', dict(parent, season=n)))
            work.assertIn(f'Watched: {service.watched}.', values['plot'])
    reads = [entry[2] for entry in service.requests]
    counts = dict(rows=len(screen.rows), gets=len(reads), membership_gets=sum(p in _MEMBERSHIP for p in reads),
                  history_gets=sum(p in (_PROGRESS, _PAUSES) for p in reads))
    counts['peak_bytes' if memory else 'directory_ns'] = peak if memory else elapsed
    return counts, '?' + urlsplit(screen.rows[-1][0]).query


def _journey(root, memory):
    work = load._Workload()
    work.prepare(root)

    def service(offset):
        fresh = _Series(work, work.setup_service.elapsed + offset)
        fresh.tokens = dict(work.setup_service.tokens)
        return fresh

    widget = work.targets['personal']
    source = service(0)
    ok, screen = work.open(source, widget)
    work.assertTrue(ok)
    _validate(work, source, screen, load.dev.routes.parse(widget)[1]['ref'], False)
    show, = ['?' + urlsplit(url).query for url, _, folder in screen.rows if folder]
    report = {}
    for phase, watched in (('first_open', 1), ('reopen', 2)):
        index, season = service(2 * watched - 1), service(2 * watched)
        index.watched = season.watched = watched
        summary, latest = _directory(work, index, show, False, memory)
        if phase == 'first_open':
            saved = latest
        # Reopen the original link even if the newer season listing issued another.
        titles, _ = _directory(work, season, saved, True, memory)
        report[phase] = dict(seasons=summary, episodes=titles)
    local = service(5)
    ok, screen = work.open(local, '?action=disconnect')
    work.assertTrue(ok)
    work.assertIn('Connection: disconnected.', str(screen.details))
    work.assertFalse(local.requests)
    for link in (show, saved):
        denied = service(6)
        ok, screen = work.open(denied, link)
        work.assertFalse(ok or screen.rows or screen.details or denied.requests or denied.sockets)
        work.assertEqual(screen.ends, [(False, False)])
    return report


def measure():
    """Report valid directories only, with Python allocation peaks on a separate pass."""
    if tracemalloc.is_tracing():
        raise RuntimeError('Existing memory trace')
    with TemporaryDirectory() as root, patch('socket.create_connection', side_effect=AssertionError) as net, \
            patch('socket.getaddrinfo', side_effect=AssertionError) as dns:
        timing = _journey(Path(root) / 'timing', False)
        allocation = _journey(Path(root) / 'allocation', True)
        net.assert_not_called()
        dns.assert_not_called()
    for phase, directories in timing.items():
        for name, counts in directories.items():
            sample = allocation[phase][name]
            peak = sample.pop('peak_bytes')
            if sample != {k: v for k, v in counts.items() if k != 'directory_ns'}:
                raise ValueError('Inconsistent reads')
            counts['peak_bytes'] = peak
    return dict(timing, live_network=False, tv_measurement=False, disconnected_gets=0)


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
