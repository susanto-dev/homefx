"""Run python3 -m tools.benchmark_skin_journey in a standalone process.

Time a Search interaction and paired poster walks on fresh tab bars.
Exclude setup, user think time, network, media and Kodi rendering. Report median
wall nanoseconds and per-interaction reads, including a picker cancellation.
"""
from collections import Counter, defaultdict
from contextlib import contextmanager
import json
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from tools import skin_unified_search
from tools.skin_artwork import SwatchSnapshot
from tools.skin_performance import _fixtures, _SCOPE
from tools.skin_playlists import PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


_FILE = '/homefx-rehearsal/one.mkv'


def _counted(counts, key, read):
    def counted(*args, **kwargs):
        counts[key] += 1
        return read(*args, **kwargs)
    return counted


def _lookup(tabs, fixture, counts, phase):
    action = tabs.press('down')
    if action.state != 'search_trakt':
        raise ValueError('missing_lookup_action')

    def load(query, control):
        counts['fixture_requests'] += 1
        if (query, control) != ('Title', 402):
            raise ValueError('wrong_request')
        return fixture

    stopped = False

    def cancel():
        nonlocal stopped
        stopped = True

    with phase('cancel_loading'):
        early = tabs.active.search_trakt(read=load, cancelled=lambda: stopped, show_loading=cancel)
    if early.state != 'cancelled' or counts or tabs.active.flush() != action:
        raise ValueError('failed_early_cancel')

    def delayed(query, control):
        response = load(query, control)
        cancel()
        return response

    stopped = False
    with phase('cancel_response'):
        late = tabs.active.search_trakt(read=delayed, cancelled=lambda: stopped)
    if late.state != 'cancelled' or counts != {'fixture_requests': 1} or tabs.active.flush() != action:
        raise ValueError('failed_late_cancel')

    with phase('explicit_trakt'):
        first = tabs.active.search_trakt(read=load, cancelled=lambda: False)
    if first.source != 'trakt' or counts != {'fixture_requests': 1, 'fixture_scans': 1}:
        raise ValueError('missing_fixture_results')
    return action


def _visit(editor, fixture, counts, phase):
    tabs = SkinTabs(editor, cancelled=lambda: False)
    video = tabs.video
    tabs.press('right')
    tabs.press('right')
    tabs.press('down')
    with phase('local'):
        for query in ('T', 'Ti', 'Title'):
            tabs.active.edit(402, query)
        tabs.active.flush()
        local = tabs.press('right')
    if local.source != 'local' or local.card != 1 or len(local.cards) != 20:
        raise ValueError('missing_local_results')

    action = _lookup(tabs, fixture, counts, phase)
    with phase('navigate'):
        for _ in range(28):
            card = tabs.press('right')
    if (card.query, card.control, card.page, card.card) != ('Title', 402, 2, 8):
        raise ValueError('wrong_selection')
    with phase('details'):
        panel = tabs.press('select').panel
    if panel is None or (panel.kind, panel.title_id) != ('movie', 10029):
        raise ValueError('wrong_details')

    def read(identity):
        counts['provider_reads'] += 1
        if identity != dict(kind='movie', trakt_id=10029):
            return []
        return [dict(identity=identity.copy(), authorized=True,
                     fixture=_FILE, generation=_SCOPE[1])]

    def unexpected(identity):
        counts['unselected_reads'] += 1
        return []

    def request(choice):
        return video.request(panel, requested=True, group_prompt=lambda groups: 0, local=read,
                             supplied=unexpected, cloud=unexpected, prompt=lambda menu: choice)

    with phase('cancel'):
        cancelled = request(-1)
    if (cancelled != ('cancelled', None) or video._source.recorded or tabs.active.pending
            or counts != {'provider_reads': 1}):
        raise ValueError('failed_cancel')
    with phase('record'):
        status, handle = request(0)
    if status != 'accepted' or handle is None or video._source.recorded != (_FILE,):
        raise ValueError('missing_recording')
    if counts != {'provider_reads': 1}:
        raise ValueError('unselected_read')
    with phase('start'):
        handle.callback('onAVStarted')()
    if video.take_focus(handle) is not None:
        raise ValueError('early_return')
    with phase('stop'):
        handle.callback('onPlayBackStopped')()
    with phase('return'):
        restored = video.take_focus(handle)
    if restored != card or video.take_focus(handle) is not None:
        raise ValueError('lost_focus')
    with phase('back'):
        previous = tabs.press('back')
        original = tabs.press('up')
    if previous != action or original != local:
        raise ValueError('lost_local_focus')
    return dict(page=restored.page, index=restored.card, control=restored.control, local_index=original.card)


def _posters(editor, counts, phase, reuse):
    """Move Right five times after settling the first strip, without a lookup."""
    tabs = SkinTabs(editor, reuse_adjacent=reuse)
    for key in ('right', 'right', 'down'):
        tabs.press(key)
    tabs.active.edit(402, 'Title')
    view = tabs.active.flush()
    palette = SwatchSnapshot(_counted(counts, 'swatches', lambda kind, key: key))
    cancel = _counted(counts, 'cancel_checks', lambda: False)
    posters = tuple((f'Title {i}', 'Movie', i) for i in range(2, 22, 2))
    strips = [posters[first:first + 5] for first in range(6)]
    with phase('adjacent_posters' if reuse else 'fresh_posters'):
        for first, expected in enumerate(strips):
            if first:
                view = tabs.press('right')
            ticket = tabs.queue_artwork(view, first=first, count=5)
            result = tabs.flush_artwork(ticket, read=palette, cancelled=cancel, featured=True)
            if (result.state != 'ready' or view.card != first or result.row is None
                    or result.row.focus != 0 or result.row.posters != expected):
                raise ValueError('lost_poster_focus')


def measure(*, repetitions=31):
    if type(repetitions) is not int or repetitions < 1:
        raise ValueError('invalid_sample_count')
    lists, _ = _fixtures()
    fixture = tuple(Title(kind, i, f'Title {i}') for i in range(10001, 11001)
                    for kind in ('movie', 'show'))
    samples = defaultdict(list)
    counts, reads = Counter(), {}

    @contextmanager
    def phase(name):
        counts.clear()
        start = perf_counter_ns()
        yield
        samples[name].append(perf_counter_ns() - start)
        if reads.setdefault(name, dict(counts)) != counts:
            raise ValueError('inconsistent_reads')

    catalogue = PlaylistCatalogue(*_SCOPE, lists, lambda: _SCOPE)
    search = _counted(counts, 'local_scans', catalogue.search_titles)
    scan = _counted(counts, 'fixture_scans', skin_unified_search._trakt_page)
    with (TemporaryDirectory() as folder, patch.object(catalogue, 'search_titles', search),
          patch.object(skin_unified_search, '_trakt_page', scan)):
        editor = SavedHome(folder, catalogue)
        for run in range(repetitions):
            focus = _visit(editor, fixture, counts, phase)
            for reuse in ((True, False) if run % 2 else (False, True)):
                _posters(editor, counts, phase, reuse)
    phases = {name: dict(median_ns=median(values), reads=reads[name]) for name, values in samples.items()}
    return dict(synthetic=True, playlists=len(lists), titles=sum(len(row.items) for row in lists),
                fixture_titles=len(fixture), repetitions=repetitions, focus=focus, phases=phases)


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
