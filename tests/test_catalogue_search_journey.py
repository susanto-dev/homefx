"""A filtered local search hands off to current list membership in Development Video."""
import unittest
from urllib.parse import unquote_plus, urlsplit

import test_development_video as dev
from tools import benchmark_catalogue_limits as benchmark


class CatalogueSearchJourneyTests(unittest.TestCase):
    def test_details_reuse_all_five_lists_and_keep_filtered_page_at_the_entry_limit(self):
        with benchmark._saved_lists() as client:
            service = client.service
            # Share 25 shows across all five full lists. Change the service
            # after loading so a fresh lookup would lose the last membership.
            shows = service.lists[benchmark.LISTS[0]][1:51:2]
            for path in benchmark.LISTS[1:]:
                service.lists[path][:25] = shows
            service.requests.clear()

            def changed(_):
                service.lists[benchmark.LISTS[-1]].clear()

            # Filter → Shared → Next page → last show → Title details → Back.
            ok, screen = client.invoke('?action=search_catalogue', search_text='synthetic title',
                                       search_answers=[22, 3, 20, 4, 0, -1], on_search_select=changed)
            self.assertTrue(ok)
            self.assertFalse(screen.folders)
            dialogs = [event for event in screen.events if event[0] == 'search_select']
            self.assertIn('Shared (25) — page 2', dialogs[-1][1])
            self.assertEqual(dialogs[-1][1:3], dialogs[3][1:3])
            self.assertEqual(dialogs[-1][-1], 4)
            [(_, detail)] = screen.details
            self.assertIn(dialogs[-1][2][4], detail)
            self.assertEqual(detail.splitlines()[1:7], ['Lists at search time',
                '1. Personal — Synthetic list 1', '2. Personal — Synthetic list 2',
                '3. Personal — Synthetic list 3', '4. Personal — Synthetic list 4',
                '5. Liked — Synthetic liked a'])
            self.assertEqual(service.requests, [('api.trakt.tv', 'GET', path, None)
                                                for path in benchmark.ACCOUNT + benchmark.PAGES])

    def test_back_from_details_rechecks_selection_before_redisplaying_results(self):
        client = dev.DevelopmentVideoTests()
        self.addCleanup(client.doCleanups)
        client.setUp()
        client.catalogue_fixture()
        original = client.service.hook

        def named(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': 1}, 'name': '[B]Private[/B]'}]
            return original(host, method, path)

        client.service.hook = named

        def setup(screen):
            def details(title, text):
                screen.details.append((title, text))
                client.invoke('?action=choose', setup_screen=lambda ui: setattr(ui, 'answer', [0]))

            screen.textviewer = details

        ok, screen = client.invoke('?action=search_catalogue', search_text='twin', search_answers=[1, 0, -1],
                                   setup_screen=setup)
        self.assertFalse(ok)
        self.assertIn('1. Personal — (B)Private(/B)', screen.details[0][1])
        self.assertEqual(sum(event[0] == 'search_select' for event in screen.events), 2)
        self.assertFalse(screen.folders)

    def test_shared_search_follows_show_into_one_list_then_rejects_same_id_movie(self):
        client = dev.DevelopmentVideoTests()
        self.addCleanup(client.doCleanups)
        client.setUp()
        personal = client.catalogue_fixture()
        start = len(client.service.requests)
        query = 'WiN + mOO'

        def follow(url, *, expected=True, **kwargs):
            parsed = urlsplit(url)
            self.assertEqual((parsed.scheme, parsed.netloc), ('plugin', dev.video.ADDON_ID))
            self.assertNotIn(query.casefold(), unquote_plus(url).casefold())
            ok, screen = client.invoke('?' + parsed.query, **kwargs)
            self.assertEqual(ok, expected)
            return screen

        success, menu = client.invoke()
        self.assertTrue(success)
        search, = [url for url, item, folder in menu.rows
                   if not folder and item.label == 'Search selected lists (local match)']
        # Filter results → Shared → show → Show containing lists.
        results = follow(search, search_text=query, search_answers=[2, 3, 0, 1])
        dialogs = [event[2] for event in results.events if event[0] == 'search_select']
        self.assertEqual(dialogs[1][3], 'Shared (1)')
        self.assertTrue(dialogs[2][0].startswith('Show — Twin + Moon'))
        self.assertEqual(dialogs[3][1], 'Show containing lists')
        target, = results.folders

        # The search filter ends here. The show has left the personal list,
        # which still contains a movie with the same title and numeric ID.
        personal.pop()
        containing = follow(target)
        (saved, item, folder), = containing.rows
        self.assertTrue(folder)
        self.assertEqual(item.label, '2. Liked — Synthetic liked a')
        before = follow(saved)
        self.assertIn(('tvshow', '20'), [(tile.tag.values['type'], tile.tag.values['ids'][0]['trakt'])
                                         for _, tile, _ in before.rows])

        # Now the show leaves its last list. The selected list itself remains
        # valid, but the original search handoff must not fall back to the movie.
        original = client.service.hook

        def without_show(host, method, path):
            response = original(host, method, path)
            if response:
                status, rows = response
                return status, [row for row in rows if row['type'] != 'show']

        client.service.hook = without_show
        stale = follow(target, expected=False)
        self.assertEqual(stale.rows, [])
        self.assertEqual(stale.ends, [(False, False)])
        self.assertEqual(stale.details, [])
        after = follow(saved)
        self.assertEqual([tile.tag.values['ids'][0]['trakt'] for _, tile, _ in after.rows], ['31'])

        # Only catalogue GETs are allowed, including after both folder handoffs.
        client.assert_catalogue_reads(start)
        for path in client.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.lower().encode(), path.read_bytes().lower())

    def test_change_search_at_both_limits_after_miss_and_on_last_page_without_new_reads(self):
        for action, pages, answers, last in (
                ('search_catalogue', benchmark.PAGES, [0, 21, 499, 23, 23, 0, 0, -1], 500),
                ('search_list', benchmark.PAGES[-20:], [4, 0, 21, 99, 23, 23, 0, -1], 100)):
            with self.subTest(action=action), benchmark._saved_lists() as client:
                service = client.service
                service.requests.clear()
                queries = iter(['synthetic title', '  ', 'tItLe 9999'])
                reads = []

                def configure(screen):
                    reads.append(len(service.requests))
                    screen.input = lambda _: next(queries)

                ok, screen = client.invoke('?action=' + action, search_text='private-miss',
                                           search_answers=answers, on_search_select=configure)
                self.assertTrue(ok)
                dialogs = [event for event in screen.events if event[0] == 'search_select']
                if action == 'search_list':
                    dialogs = dialogs[1:]
                    reads = reads[1:]
                self.assertEqual(dialogs[0][2], ('Change search',))
                self.assertIn('page ' + str(last), dialogs[3][1])
                self.assertEqual(dialogs[3][1:3], dialogs[4][1:3])
                self.assertEqual(dialogs[4][-1], 23)
                self.assertIn('All (1) — page 1', dialogs[5][1])
                self.assertIn('Synthetic title 9999', screen.details[0][1])
                if action == 'search_catalogue':
                    self.assertIn('5. Liked', screen.details[0][1])
                self.assertEqual(service.requests, [('api.trakt.tv', 'GET', path, None)
                                                    for path in benchmark.ACCOUNT + pages])
                self.assertEqual(reads, [len(service.requests)] * len(dialogs))
                self.assertNotIn('private-miss', repr(screen.events))
                for path in client.profile.rglob('*'):
                    if path.is_file():
                        self.assertNotRegex(path.read_bytes().lower(), b'private-miss|title 9999')
