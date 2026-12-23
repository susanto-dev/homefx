"""Offline selected-title discovery through the Development Video entry point."""
import json
from pathlib import Path
import ssl
import sys
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


SOURCE = ('/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100',
          '/users/me/lists/1/items?extended=full&page=1&limit=100',
          '/users/me/lists/1/items?extended=full&page=2&limit=100')
SEARCH = 'Search this title (Trakt)'
RELATED = 'Find related movies (Trakt)'


def _check_detail(client, screen, stale):
    client.assertFalse(screen.rows or screen.ends)
    [(heading, text)] = screen.details
    if stale:
        client.assertIn('unavailable', text)
        client.assertNotIn('synthetic', str(screen.details).lower())
    else:
        client.assertEqual(heading, 'Discovery synthetic 100')
        client.assertIn('Metadata only', text)
        client.assertIn('unknown', text)


def _check_page(client, screen, page, kind, offline):
    client.assertEqual(screen.ends, [(not offline, False)])
    client.assertFalse(screen.details)
    if offline:
        client.assertFalse(screen.rows)
    tiles = client.paged_titles(screen)
    indices = range(20) if page == 1 else range(100, 101)
    expected_ids = [] if offline else [str(3100 - n) for n in indices]
    client.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in tiles], expected_ids)
    for url, item, folder in tiles:
        client.assertFalse(folder or 'playcount' in item.tag.values)
        client.assertEqual(item.tag.values['type'], 'movie' if kind == 'movie' else 'tvshow')
        client.assertNotRegex(str((url, item.actions)).lower(), 'synthetic|query=|trakt-list')
    return len(tiles)


def _exercise(client, listing, kind, label):
    service = client.service
    target = client.discovery_action(listing, kind, label)
    mode = 'search' if label == SEARCH else 'related'
    index = 0 if kind == 'movie' else 1
    source = service.list_rows[index]
    title = source[kind]['title']
    if mode == 'search':
        literal = title.replace('+', r'\+').replace('?', r'\?')
        prefix = '/search/' + kind + '?' + urlencode({'query': literal, 'fields': 'title'}) + '&'
    else:
        prefix = '/movies/1000/related?'
    pages = tuple(prefix + f'page={n}&limit=100' for n in (1, 2))
    report = {}

    def open_link(phase, link, *, stale=False, offline=False):
        route, params = dev.routes.parse(urlsplit(link).query)
        detail = route == 'trakt_discovery_details'
        client.assertEqual(params['mode'], mode)
        client.assertNotRegex(link.lower(), 'synthetic|query=|trakt-list')
        service.requests.clear()
        service.sockets.clear()
        service.hook = lambda host, method, path: (503, {}) if offline and path == pages[-1] else None
        ok, screen = client.invoke('?' + urlsplit(link).query)
        client.assertEqual(ok, not (stale or offline))
        expected = SOURCE if phase == 'source_removed' else SOURCE + pages
        if service.requests != [('api.trakt.tv', 'GET', path, None) for path in expected]:
            client.fail('Unexpected discovery request sequence')
        client.assertEqual(len(service.sockets), len(service.requests))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        client.assertFalse(screen.folders)
        if detail:
            client.assertNotIn('page', params)
            _check_detail(client, screen, stale)
            count = int(ok)
        else:
            client.assertEqual(route, 'trakt_discovery_page')
            count = _check_page(client, screen, params['page'], kind, offline)
        report[phase] = {'gets': len(service.requests), 'discovery_reads': len(service.requests) - len(SOURCE),
                         'titles': count}
        return screen

    first = open_link('first', target)
    command = dict(first.rows[-1][1].actions)['Last page']
    client.assertTrue(command.startswith('Container.Update(') and command.endswith(')'))
    last = command[len('Container.Update('):-1]
    client.assertEqual(dev.routes.parse(urlsplit(last).query)[1]['page'], 6)
    detail = client.paged_titles(open_link('last', last))[0][0]
    client.assertEqual(client.paged_titles(open_link('last_reopen', last))[0][0], detail)
    open_link('detail', detail)
    open_link('offline', target, offline=True)
    open_link('retry', target)
    # Keep both sets at 101 entries so stale identity cannot be confused with a missing page.
    result = service.discovery_rows[-1]
    service.discovery_rows[-1] = {'ids': {'trakt': 7001}, 'title': 'Synthetic replacement'}
    open_link('result_removed', detail, stale=True)
    service.discovery_rows[-1] = result
    open_link('detail_reopen', detail)
    service.list_rows[index] = {'type': kind, kind: {'ids': {'trakt': 7002}, 'title': title}}
    open_link('source_removed', detail, stale=True)
    service.list_rows[index] = source
    return report


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        # All connections use memory sockets. Load the system trust roots once.
        context = patch('ssl.create_default_context', return_value=ssl.create_default_context())
        context.start()
        client.addCleanup(context.stop)
        first = client.paged_fixture()
        service = client.service
        service.list_rows[0]['movie']['title'] = 'Synthetic + movie?'
        service.list_rows[1], service.list_rows[20] = service.list_rows[20], service.list_rows[1]
        ok, listing = client.invoke('?' + urlsplit(first).query)
        client.assertTrue(ok)
        return {'movie_search': _exercise(client, listing, 'movie', SEARCH),
                'show_search': _exercise(client, listing, 'show', SEARCH),
                'related_movies': _exercise(client, listing, 'movie', RELATED)}
    finally:
        client.doCleanups()


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
