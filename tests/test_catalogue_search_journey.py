"""A filtered local search hands off to current list membership in Development Video."""
import unittest
from urllib.parse import unquote_plus, urlsplit

import test_development_video as dev


class CatalogueSearchJourneyTests(unittest.TestCase):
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
