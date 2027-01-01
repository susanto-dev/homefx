"""Measure a synthetic Home first row in a standalone, single-threaded process.

Cold starts with fabricated playlists and a saved layout already in memory.
Warm reuses the same guarded rows. Neither pass includes I/O or Kodi drawing.
Run python3 -m tools.skin_performance for local samples, never TV estimates.
"""
from collections import Counter
import json
from time import perf_counter_ns
import tracemalloc
from weakref import proxy

from tools.skin_home import HomeRows
from tools.skin_layout import encode_layout, restore_layout
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import home_window


_SCOPE = ('viewer', 1)


def _fixtures():
    lists = []
    for key in range(1, 101):
        items = tuple(Title('show' if i % 2 else 'movie', i, f'Title {i}')
                      for i in range((key - 1) * 100 + 1, key * 100 + 1))
        private = key % 2 == 1
        lists.append(Playlist(key, f'Row {key}', 'viewer' if private else 'creator', private, items))
    rows = HomeRows(PlaylistCatalogue(*_SCOPE, lists, lambda: _SCOPE))
    for item in lists:
        rows.pin(item.id)
    return lists, encode_layout(rows, 'sample')


def _catalogue(lists, counts):
    def current():
        counts['profile_probes'] += 1
        return _SCOPE

    catalogue = PlaylistCatalogue(*_SCOPE, lists, current)
    source = proxy(catalogue)

    def monitor(method, name, header_count=None):
        def counted(*args, **kwargs):
            counts[name] += 1
            result = method(source, *args, **kwargs)
            if header_count is not None:
                counts['headers_returned'] += header_count(result)
            return result
        return counted

    catalogue._matching_headers = monitor(PlaylistCatalogue._matching_headers, 'header_reads',
                                          lambda matches: sum(row is not None for row in matches.values()))
    catalogue.find = monitor(PlaylistCatalogue.find, 'header_reads', len)
    catalogue._home_headers = monitor(PlaylistCatalogue._home_headers, 'header_reads', lambda result: len(result[0] or ()))
    catalogue.preview = monitor(PlaylistCatalogue.preview, 'page_reads')
    return catalogue


def _sample(lists, layout, *, memory):
    counts = Counter()
    results = {}
    for phase in ('cold', 'warm'):
        counts.clear()
        if memory:
            tracemalloc.start()
        try:
            start = perf_counter_ns()
            if phase == 'cold':
                rows = restore_layout(_catalogue(lists, counts), 'sample', layout)
            window = home_window(rows, 201, count=1)
            elapsed = perf_counter_ns() - start
            if memory:
                peak = tracemalloc.get_traced_memory()[1]
        finally:
            if memory:
                tracemalloc.stop()
        if (window.state != 'ready' or len(window.rows) != 1 or window.rows[0].list_id != 1
                or len(window.rows[0].cards) != 20 or window.next_id != 2):
            raise ValueError('incomplete_home_window')
        results[phase] = dict(counts, **({'peak_bytes': peak} if memory else {'first_row_ns': elapsed}))
    return results


def measure(*, pins=100, visible=None):
    """Time a first row and trace allocations separately. Keep a continuation in every layout."""
    if tracemalloc.is_tracing():
        raise RuntimeError('existing_memory_trace')
    if visible is None:
        visible = pins
    if type(pins) is not int or type(visible) is not int or not 2 <= visible <= pins <= 100:
        raise ValueError('invalid_sample_layout')
    lists, layout = _fixtures()
    layout = [[key, index < visible] for index, (key, _) in enumerate(layout[:pins])]
    timing = _sample(lists, layout, memory=False)
    allocation = _sample(lists, layout, memory=True)
    for phase, sample in timing.items():
        peak = allocation[phase].pop('peak_bytes')
        if allocation[phase] != {k: v for k, v in sample.items() if k != 'first_row_ns'}:
            raise ValueError('inconsistent_reads')
        sample['peak_bytes'] = peak
    return dict(synthetic=True, playlists=len(lists), titles=sum(len(row.items) for row in lists),
                pins=pins, visible=visible, **timing)


def measure_search():
    """Sample the same synthetic snapshot without returning names or search results."""
    if tracemalloc.is_tracing():
        raise RuntimeError('existing_memory_trace')
    lists, _ = _fixtures()
    counts = Counter()
    catalogue = _catalogue(lists, counts)
    samples = {}
    for label, query, page, expected in (
            ('first', 'Title', 1, tuple(range(1, 21))),
            ('last', 'Title', 500, tuple(range(9981, 10001))),
            ('single', 'Title 9999', 1, (9999,)),
            ('empty', 'absent', 1, ())):
        counts.clear()
        start = perf_counter_ns()
        result = catalogue.search_titles(query, page=page)
        elapsed = perf_counter_ns() - start
        probes = counts['profile_probes']
        counts.clear()
        tracemalloc.start()
        try:
            repeated = catalogue.search_titles(query, page=page)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        if (not probes or counts['profile_probes'] != probes or repeated != result
                or tuple(item.id for item, _ in result) != expected
                or any(tuple(row.id for row in rows) != ((item.id - 1) // 100 + 1,)
                       for item, rows in result)):
            raise ValueError('incomplete_search')
        samples[label] = dict(matches=len(result), search_ns=elapsed, peak_bytes=peak, profile_probes=probes)
    return samples


if __name__ == '__main__':
    print(json.dumps(dict(measure(), few_pins=measure(pins=3), few_visible=measure(visible=3),
                          search=measure_search()), indent=2))
