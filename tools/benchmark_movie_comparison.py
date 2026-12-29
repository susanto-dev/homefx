"""Browse eight movie groups and search within one synthetic Trakt snapshot."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import benchmark_catalogue_limits as catalogue


_PAUSES = '/sync/playback?page=1&limit=100'
_WATCHED = '/users/me/watched/movies'
_COUNTS = (9000, 8900, 4450, 98, 2700, 100, 4352, 1780)


def _entry(i):
    movie = {'ids': {'trakt': i}, 'title': f'Synthetic movie {i}'}
    if i % 10 < 8:
        movie['released'] = '2025-12-10' if i % 10 < 5 else '2026-01-02'
    return {'type': 'movie', 'movie': movie}


def _history(host, method, path):
    if path == _PAUSES:
        # Movie 10000 has since been watched. The other 98 pauses qualify.
        return 200, [dict(_entry(i), paused_at='2025-12-31T23:59:00Z', progress=25)
                     for i in [10000, *range(10100, 11080, 10)]]
    if path == _WATCHED:
        return 200, [dict(_entry(i), plays=1) for i in range(10000, 10100)]


def measure():
    with catalogue._saved_lists() as client:
        service = client.service
        # The last 1,000 entries repeat the start of the first list.
        for n, path in enumerate(catalogue.LISTS):
            service.lists[path] = [_entry(10000 + i % 9000) for i in range(2000 * n, 2000 * (n + 1))]
        service.hook = _history
        service.requests.clear()
        service.sockets.clear()
        reads, answers = [], []
        for index, count in enumerate(_COUNTS):
            answers.extend([index, 21, (count - 1) // 20, (count - 1) % 20, -1])
        # Recover from a miss on the last page of Undated unwatched.
        # Walk all nine pages of the new search and open the final detail.
        answers[-1:] = [22, 1, 20] + [21] * 7 + [19, -1, -1]

        def change_input(screen):
            screen.input = lambda heading: '  MoViE 10  '

        ok, screen = client.invoke('?action=compare_movies', search_text='Absent', search_answers=answers + [-1],
                                   on_search_input=change_input,
                                   on_search_select=lambda _: reads.append(len(service.requests)))
        paths = catalogue.ACCOUNT + catalogue.PAGES + [_PAUSES, _WATCHED]
        client.assertEqual(service.requests, [('api.trakt.tv', 'GET', path, None) for path in paths])
        client.assertEqual(len(service.sockets), len(paths))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        client.assertTrue(ok)
        client.assertFalse(screen.rows or screen.folders)
        client.assertEqual(reads, [len(paths)] * (len(answers) + 1))
        picks = [e for e in screen.events if e[0] == 'search_select']
        filters = catalogue.dev.routes.MOVIE_FILTERS
        menu = tuple(f'{label} ({size})' for label, size in zip(filters.values(), _COUNTS, strict=True))
        client.assertEqual(len(screen.details), len(filters) + 1)
        for index, count in enumerate(_COUNTS):
            group, first, jump, last, back = picks[5 * index:5 * index + 5]
            client.assertEqual(group[2], menu)
            client.assertEqual(first[2][21], 'Go to page…')
            client.assertEqual(len(jump[2]), (count + 19) // 20)
            client.assertEqual(last[2].index('Previous page'), (count - 1) % 20 + 1)
            client.assertEqual(back[2:], (last[2], (count - 1) % 20))
            client.assertIn(last[2][back[3]], screen.details[index][1])
            client.assertEqual(back[2][-1], 'Find in this group…')
            if index + 1 < len(filters):
                client.assertEqual(picks[5 * index + 5][3], index)

        miss, *pages = picks[5 * len(filters):-3]
        client.assertIn('No matching movies', miss[2][0])
        client.assertEqual(miss[2][1], 'Change search…')
        resumed, restored, menu_back = picks[-3:]
        client.assertEqual(len(pages), 9)
        matches = [title for page in pages for title in page[2] if title.startswith('Synthetic movie ')]
        client.assertEqual(len(matches), 180)
        for number, page in enumerate(pages, 1):
            client.assertEqual(page[1], f'Matching movies — page {number}')
            client.assertEqual(page[2][-1], 'Change search…')
        client.assertEqual(resumed[1:], (pages[-1][1], pages[-1][2], 19))
        client.assertIn(pages[-1][2][19], screen.details[-1][1])
        client.assertEqual(restored[1:], (back[1], back[2], len(back[2]) - 1))
        client.assertEqual(menu_back[2:], (menu, len(filters) - 1))
        return dict(gets=len(paths), navigation_gets=len(service.requests) - reads[0],
                    counts=dict(zip(filters, _COUNTS, strict=True)),
                    undated_matches=len(matches))


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
