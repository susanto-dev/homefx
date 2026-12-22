"""Exercise selected-list browsing and local search with synthetic GETs only."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from widget_fixtures import WidgetDirectoryFixture, routes
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_video import TraktVideo


ADDON = 'plugin.video.homefx.development'
QUERY = 'STRASSE ?*'
ITEM_PAGES = {f'/users/me/lists/{key}/items?extended=full&page={page}&limit=100': (key, page)
              for key in (1, 2) for page in (1, 2)}
ACCOUNT = ('/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100')


def entry(index):
    # Adjacent movies and shows intentionally share the same numeric identifier.
    kind = 'movie' if index % 2 == 0 else 'show'
    suffix = 'Straße ?*' if index <= 80 else 'Straße'
    return {'type': kind, kind: {'ids': {'trakt': index // 2 + 1}, 'title': f'{index:03} {suffix}'}}


class CatalogueWorkload(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.offline = False
        self.intercept = self.respond
        self.reopen().select_lists(['trakt-list:1', 'trakt-list:2'])
        self.video = TraktVideo(self.runtime, self, lambda: self, self, self, self.item, addon_id=ADDON)

    def runtime(self, *, cancelled):
        self.assertFalse(cancelled())
        return SimpleNamespace(library=self.reopen())

    def respond(self, path):
        if path == ACCOUNT[1]:
            return Response(200, body=[{'ids': {'trakt': i}, 'name': f'List {i}'} for i in (1, 2)])
        if path in ACCOUNT:
            return None  # Shared synthetic identity and empty liked lists.
        if path not in ITEM_PAGES:
            raise AssertionError('Unexpected service request')
        key, page = ITEM_PAGES[path]
        if self.offline and (key, page) == (2, 2):
            raise ApiError('transport')
        start = (key - 1) * 60
        indices = range(start, start + 101)[100 * (page - 1):100 * page]
        return Response(200, body=[entry(i) for i in indices],
                        headers={'x-pagination-page': str(page), 'x-pagination-page-count': '2'})

    def counts(self, rows):
        # Check the complete path and parameters even when the UI caught an error.
        self.assertCountEqual(self.calls, [*ACCOUNT, *ITEM_PAGES])
        return {'gets': len(self.calls), 'item_reads': sum(p in ITEM_PAGES for p in self.calls),
                'rows': rows}

    def directory(self, target, expected, *, page=False):
        self.calls.clear()
        self.rows, self.ends, self.events = [], [], []
        result = self.video.dispatch('browse', query=urlsplit(target).query, handle=1, widget=not page)
        self.assertEqual(result.state, 'offline' if self.offline else 'ready')
        self.assertEqual(self.ends, [(not self.offline, False)])
        self.assertFalse(self.details)
        if not page:
            self.assertFalse(self.events)
        tiles = [item.tag.values for _, item, folder in self.rows if not folder]
        self.assertEqual(len(self.rows), len(tiles) + int(page))
        self.assertEqual([(tag['type'], int(tag['ids'][0]['trakt'])) for tag in tiles],
                         [('tvshow' if i % 2 else 'movie', i // 2 + 1) for i in expected])
        return self.counts(len(tiles))

    def input(self, heading):
        return QUERY

    def select(self, heading, choices, *, preselect):
        page = len(self.matches) // 20
        count = min(20, 81 - len(self.matches))
        self.assertGreater(count, 0)
        self.matches.extend(choices[:count])
        if page < 4:
            return choices.index('Next page')
        return -1

    def search(self):
        self.calls.clear()
        self.matches, self.rows, self.ends = [], [], []
        result = self.video.dispatch('search_catalogue')
        self.assertEqual(result.state, 'offline' if self.offline else 'ready')
        self.assertFalse(result.rows or self.rows or self.ends or self.details)
        expected = [f'{"Show" if i % 2 else "Movie"} — {i:03} Straße ?* — Selected lists: {2 if i >= 60 else 1}'
                    for i in range(81)]
        self.assertEqual(self.matches, [] if self.offline else expected)
        return self.counts(len(self.matches))

    def exercise(self):
        self.calls.clear()
        result = self.video.dispatch('browse', query='?route=trakt_catalogue_sources', handle=1, widget=True)
        self.assertEqual(result.state, 'ready')
        self.assertTrue(all(p == '/users/settings' for p in self.calls))
        feeds = {}
        for target, _, folder in self.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_catalogue')
            feeds[params['feed']] = target
        all_titles = feeds['catalogue_all']
        _, scope = routes.parse(urlsplit(all_titles).query)
        report = {}
        for phase in ('first', 'reopen'):
            report[phase] = self.directory(all_titles, range(161))
            report['search_' + phase] = self.search()
        report['shared'] = self.directory(feeds['catalogue_shared'], range(60, 101))
        for name, number, indices in [('first_page', 1, range(20)), ('last_page', 9, range(160, 161))]:
            target = routes.url('trakt_catalogue_page', addon_id=ADDON, page=number, **scope)
            report[name] = self.directory(target, indices, page=True)
        self.offline = True
        report['offline'] = self.directory(all_titles, [])
        report['search_offline'] = self.search()
        self.offline = False
        report['retry'] = self.directory(all_titles, range(161))
        report['search_retry'] = self.search()
        return report


def measure():
    workload = CatalogueWorkload()
    try:
        workload.setUp()
        return workload.exercise()
    finally:
        workload.doCleanups()


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
