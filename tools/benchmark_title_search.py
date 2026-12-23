"""Measure explicit Development Video title search with framed synthetic GETs."""
import json
from pathlib import Path
import ssl
import sys
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


NEEDLE = 'SyntheticNeedle'
QUERY = NEEDLE + ' + why?'
RESULT = 'SyntheticMatch'


def _check_dialogs(client, screen, kind):
    first, jump, last, focused, back, reopened = [e for e in screen.events if e[0] == 'search_select']
    client.assertEqual(jump[2][-1], 'Page 100 — 1981–2000')
    client.assertEqual(back[2], jump[2])
    client.assertEqual([event[3] for event in (first, jump, last, focused, back, reopened)],
                       [0, 0, 0, 19, 99, 0])
    client.assertEqual(first[2], reopened[2])
    client.assertEqual(last[2], focused[2])
    for event, start, step in [(first, 1, 'Next page'), (last, 1981, 'Previous page')]:
        labels = [f'{RESULT} {i:04d}' for i in range(start, start + 20)]
        client.assertEqual(list(event[2]), labels + [step, 'Go to page…'])
    [(heading, text)] = screen.details
    client.assertEqual(heading, 'HomeFX — Title metadata')
    client.assertTrue(text.startswith(f'{RESULT} 2000\nType: {kind.title()}\n'))
    client.assertIn('Watched status: unknown', text)
    client.assertIn('Metadata only', text)
    return len(jump[2])


def _sample(client, target, kind, phase):
    service = client.service
    service.requests.clear()
    service.sockets.clear()
    factory_count, path_count = len(client.factories), len(client.paths)
    cancel, offline = phase == 'cancel', phase == 'offline'
    literal = QUERY.replace('+', r'\+').replace('?', r'\?')
    prefix = f'/search/{kind}?' + urlencode({'query': literal, 'fields': 'title'})
    pages = [prefix + f'&page={i}&limit=100' for i in range(1, 21)]
    service.hook = lambda host, method, path: (503, {}) if offline and path == pages[-1] else None
    at_dialog = []
    ok, screen = client.invoke(target, search_text='' if cancel else ' ' + QUERY + ' ',
                               search_answers=[21, 99, 19, 21, 0, -1],
                               on_search_select=lambda _: at_dialog.append(len(service.requests)))
    client.assertEqual(ok, not (cancel or offline))
    client.assertFalse(screen.rows or screen.ends or screen.folders)
    prompts = [event[1] for event in screen.events if event[0] == 'input']
    client.assertEqual(prompts, [f'Search {kind} titles (Trakt)'])
    expected = [] if cancel else ['/users/settings', *pages]
    if service.requests != [('api.trakt.tv', 'GET', path, None) for path in expected]:
        client.fail('Unexpected title search request sequence')
    client.assertEqual(len(service.sockets), len(service.requests))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    client.assertNotIn(NEEDLE.lower(), repr((screen.events, screen.details)).lower())
    count = 0
    if cancel:
        client.assertEqual((len(client.factories), len(client.paths)), (factory_count, path_count))
        client.assertFalse(at_dialog or screen.details)
    elif offline:
        client.assertFalse(at_dialog)
        [(_, text)] = screen.details
        client.assertEqual(text, 'The view could not be loaded safely. No new results are shown.')
    else:
        count = _check_dialogs(client, screen, kind)
        client.assertEqual(at_dialog, [len(service.requests)] * 6)
    for path in client.profile.rglob('*'):
        data = (path.name.encode() + (path.read_bytes() if path.is_file() else b'')).lower()
        if any(marker.lower().encode() in data for marker in (NEEDLE, RESULT)):
            client.fail('Search text or results persisted in profile')
    return dict(gets=len(service.requests), search_reads=sum('/search/' in r[2] for r in service.requests),
                chooser_pages=count, details=len(screen.details) if ok else 0,
                dialog_reads=len(service.requests) - at_dialog[0] if at_dialog else 0)


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        client.service = dev.PagedFramedService(client)
        # Descending IDs keep server order distinguishable from numeric sorting.
        client.service.discovery_rows = [{'title': f'{RESULT} {i:04d}', 'ids': {'trakt': 3000 - i}}
                                         for i in range(1, 2001)]
        report = {}
        with patch('ssl.create_default_context', return_value=ssl.create_default_context()):
            client.assertTrue(client.invoke('?action=connect')[0])
            ok, menu = client.invoke()
            client.assertTrue(ok)
            for kind in ('movie', 'show'):
                target, = [url for url, item, folder in menu.rows
                           if not folder and item.label == f'Search {kind}s (Trakt metadata)']
                report[kind] = {phase: _sample(client, '?' + urlsplit(target).query, kind, phase)
                                for phase in ('cancel', 'first', 'offline', 'retry')}
        return report
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
