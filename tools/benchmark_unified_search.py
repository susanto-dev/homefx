"""Compare two local Search adapters and rehearse details and Back offline.

Run python3 -m tools.benchmark_unified_search in a standalone process.
Use a loaded catalogue and a separate invented Trakt result tuple. Exclude
fixture preparation, network, user input, artwork and Kodi rendering.
Report elapsed and process CPU medians in nanoseconds. Trace incremental
Python allocation peaks separately, collecting garbage before each pass.
"""
from collections import Counter, defaultdict
from functools import partial
import gc
import json
from statistics import median
from time import perf_counter_ns, process_time_ns
import tracemalloc
from unittest.mock import patch
from weakref import proxy

from tools import skin_unified_search
from tools.skin_home import HomeRows
from tools.skin_performance import _catalogue, _fixtures
from tools.skin_playlists import PlaylistCatalogue, Title
from tools.skin_search import title_search
from tools.skin_search_details import search_panel
from tools.skin_search_remote import SearchRemote
from tools.skin_unified_search import local_search


def _rows(lists, counts):
    catalogue = _catalogue(lists, counts)
    source = proxy(catalogue)

    def search(*args, **kwargs):
        counts['title_reads'] += 1
        return PlaylistCatalogue.search_titles(source, *args, **kwargs)

    def order(*args, **kwargs):
        counts['order_reads'] += 1
        return PlaylistCatalogue._browse_order(source, *args, **kwargs)

    catalogue._browse_order = order
    catalogue.search_titles = search
    return HomeRows(catalogue)


def _sample(run, memory):
    if not memory:
        cpu = process_time_ns()
        start = perf_counter_ns()
        result = run()
        return result, dict(ns=perf_counter_ns() - start, cpu_ns=process_time_ns() - cpu)
    gc.collect()
    tracemalloc.start()
    try:
        result = run()
        return result, dict(peak_bytes=tracemalloc.get_traced_memory()[1])
    finally:
        tracemalloc.stop()


def _compare(cases, expected, counts, timings, peaks):
    """Alternate order across repetitions. Verify every sample outside the timer."""
    reads = {}
    samples = {name: defaultdict(list) for name in cases}
    for memory, repetitions in ((False, timings), (True, peaks)):
        for i in range(repetitions):
            for name in (reversed(cases) if i % 2 else cases):
                counts.clear()
                result, values = _sample(cases[name], memory)
                if result != expected or not counts['profile_probes']:
                    raise ValueError('incomplete_search')
                if reads.setdefault(name, dict(counts)) != counts:
                    raise ValueError('inconsistent_reads')
                for metric, value in values.items():
                    samples[name][metric].append(value)
    report = {}
    for name, sample in samples.items():
        report[name] = {'median_' + metric: median(values) for metric, values in sample.items()}
        report[name]['reads'] = reads[name]
    return report


def _page(search, rows, query, page):
    return search(rows, 401, query, page=page).cards


def _visit(rows, results):
    kind, title_id, _ = results.cards[15]
    details = results.select(rows, kind, title_id)
    panel = search_panel(rows, details)
    restored, focus = details.return_focus(rows)
    return (panel.kind, panel.title_id, panel.title), restored.cards, focus


def _switch_media(rows):
    """Include initial typing, Find and three round trips, with fresh state each run."""
    search = SearchRemote(rows)
    search.edit(401, 'Title')
    search.flush()
    views = [search.find_title('Title 9998')]
    for _ in range(3):
        views.append(search.filter_results(402))
        views.append(search.filter_results(401))
    return tuple((v.control, v.page, v.card, v.cards[v.card][:2]) for v in views)


def _cards(items):
    return tuple((item.kind, item.id, item.title) for item in items)


def measure(*, timings=101, peaks=5):
    if tracemalloc.is_tracing():
        raise RuntimeError('existing_memory_trace')
    if any(type(n) is not int or n < 1 for n in (timings, peaks)):
        raise ValueError('invalid_sample_count')
    counts = Counter()
    read_fixture = skin_unified_search._trakt_page

    def counted(*args, **kwargs):
        counts['fixture_scans'] += 1
        return read_fixture(*args, **kwargs)

    with patch.object(skin_unified_search, '_trakt_page', counted):
        return _measure(counts, timings, peaks)


def _measure(counts, timings, peaks):
    lists, _ = _fixtures()
    rows = _rows(lists, counts)
    fixture = tuple(Title('show' if i % 2 else 'movie', i, f'Title {i}') for i in range(12000, 10000, -1))
    report = dict(synthetic=True, playlists=len(lists), titles=sum(len(row.items) for row in lists),
                  fixture_titles=len(fixture), timings=timings, peaks=peaks)
    compare = partial(_compare, counts=counts, timings=timings, peaks=peaks)
    first = _cards(lists[0].items[:20])
    for label, query, page, expected in (
            ('first', 'Title', 1, first),
            ('last', 'Title', 500, _cards(lists[-1].items[-20:])),
            ('empty', 'absent', 1, ())):
        cases = {'existing': partial(_page, title_search, rows, query, page),
                 'unified': partial(_page, local_search, rows, query, page)}
        report[label] = dict(matches=len(expected), **compare(cases, expected))

    all_hit = (401, 500, 17, ('movie', 9998))
    movie_hit = (402, 250, 18, ('movie', 9998))
    report['filter_cycle'] = compare({'local': partial(_switch_media, rows)},
                                     (all_hit,) + (movie_hit, all_hit) * 3)['local']
    local = local_search(rows, 401, 'Title')
    last = _cards(fixture[-20:])

    def explicit():
        return local.search_trakt(rows, fixture, page=100).cards

    report['explicit'] = dict(matches=len(last), **compare({'fixture': explicit}, last)['fixture'])
    remote = local.search_trakt(rows, fixture, page=100)
    for label, results, cards in (('local', local, first), ('fixture', remote, last)):
        visit = partial(_visit, rows, results)
        sample = compare({'unified': visit}, (cards[15], cards, 15))['unified']
        report[label + '_details_back'] = dict(restored_index=15, **sample)
    return report


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
