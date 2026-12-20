"""Compare synthetic HomeFX directory loads without a network or Kodi profile."""
import json
from pathlib import Path
import sys
from time import perf_counter
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from widget_fixtures import AccountPreferences, WidgetDirectoryFixture, Response, routes


class _Directory(WidgetDirectoryFixture, unittest.TestCase):
    """Reuse the isolated profile, GET-only transport and Kodi doubles."""

    @staticmethod
    def response(path):
        if path.startswith('/users/me/lists?'):
            return Response(200, body=[{'ids': {'trakt': n}, 'name': f'List {n}'} for n in (1, 2)])
        if '/items?' not in path:
            return None
        query = parse_qs(urlsplit(path).query)
        page, limit = int(query['page'][0]), int(query['limit'][0])
        start = (page - 1) * limit
        base = 1000 if '/lists/1/' in path else 2000
        movies = [{'type': 'movie', 'movie': {'ids': {'trakt': base + i}, 'title': f'Movie {base + i}'}}
                  for i in range(start, min(start + limit, 101))]
        return Response(200, body=movies, headers={'x-pagination-page': str(page),
                        'x-pagination-page-count': str((101 + limit - 1) // limit)})

    def load(self, targets, *, widget=True):
        self.calls.clear()
        issue = AccountPreferences.widget_item_refs
        titles = links = 0

        def count_links(store, *args, **kwargs):
            nonlocal links
            refs = issue(store, *args, **kwargs)
            links += len(refs)
            return refs

        with patch.object(AccountPreferences, 'widget_item_refs', count_links):
            started = perf_counter()
            for target in targets:
                self.library = self.reopen()
                result = self.render(target, widget=widget)
                if result.state != 'ready' or self.ends != [(True, False)]:
                    raise RuntimeError('Synthetic directory load failed')
                titles += sum(not folder for _, _, folder in self.rows)
            elapsed = perf_counter() - started
        return {'titles': titles, 'title_links': links, 'requests': len(self.calls),
                'item_requests': sum('/items?' in path for path in self.calls),
                'seconds': round(elapsed, 6)}


def measure():
    directory = _Directory()
    try:
        directory.setUp()
        directory.intercept = directory.response
        directory.library = directory.reopen()
        directory.library.select_lists(['trakt-list:1', 'trakt-list:2'])
        first, second = directory.library.widget_sources()['items']
        rows = [routes.url('trakt_list', ref=source['ref']) for source in (first, second)]
        page = routes.url('trakt_list_page', ref=first['ref'], page=1)
        last = routes.url('trakt_list_page', ref=first['ref'], page=6)
        return {'first_row': directory.load(rows[:1]), 'repeat_row': directory.load(rows[:1]),
                'two_rows_serial': directory.load(rows), 'first_page': directory.load([page], widget=False),
                'last_page': directory.load([last], widget=False),
                'live_network': False, 'tv_measurement': False}
    finally:
        directory.doCleanups()


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
