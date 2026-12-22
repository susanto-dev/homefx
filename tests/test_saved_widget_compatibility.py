"""Compatibility of saved Development Video links with an unchanged synthetic profile."""
from contextlib import closing
from pathlib import Path
import sqlite3
import unittest

from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_auth import TokenSet
from resources.lib.trakt_client import Response
from resources.lib.trakt_widget_ui import WidgetDirectoryUI


BASE = 'plugin://plugin.video.homefx.development/?'
# Frozen outputs of the 0.17.41 picker for synthetic-a, epoch zero and bytes(range(32)).
# Include feed choices retained from 0.17.33, both Next routes, and the original
# unfiltered Continue and calendar links. Keep these inputs independent of the
# URL builder, reference generator and current menu order when adding new views.
LIST_1 = BASE + 'route=trakt_list&ref=e4d026e156b9b5d5ad0edaa2df35f2371557e1d161e7451a20c8329deae21252'
LIST_2 = BASE + 'route=trakt_list&ref=ae88db2f5504cea4448c11a3c20c5173ffd551efa1e2faa9eee539b12df13a8d'
SAVED = {
    'trakt_continue_sources': (
        'route=trakt_continue&ref=b9dd587ab13fc7a1776bab25f5203b5bba6f862e91fde8c9e6d4ad055edd981c',
        'route=trakt_continue&ref=bf9e3d1ff9383c52edc8415d333c978d1b3412a24d9a722d94c0678956d41e67&feed=continue_movies',
        'route=trakt_continue&ref=cae639d05957bd74a7fc0cab3a545a50e8fd0abb2d1440ac61b7a7d666bec210&feed=continue_episodes',
    ),
    'trakt_next_sources': (
        'route=trakt_next&ref=c662c2f6b6e452f48dfc857767ed0e38ee538a731a29c2fcf712fead8bbd666b',
    ),
    'trakt_calendar_sources': (
        'route=trakt_calendar&ref=8eb40c3cef980e257c872278456b290ac9390425e9f018d58a2cccff6a552556',
        'route=trakt_calendar&ref=b6320d9db0ed3e277a8b7364b2772a192d64920d14ea584c1051480a8fd9f1c6&feed=calendar_selected',
    ),
    'trakt_combined_sources': (
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=all',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=unwatched',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=released_unwatched',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=unfinished',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=upcoming',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=watched',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=released_no_pause',
        'route=trakt_combined_movies&ref=1ffb6bb2f7f256737cab2a883845940c7a904e522e56535f14fcd7b8ea72d188&filter=undated_unwatched',
    ),
    'trakt_selected_sources': (
        'route=trakt_selected_episodes&feed=selected_continue&ref=eb4d48270e8eedff8d76ee87ea0e763798ec16dfb59683903e99c5db14a87580',
        'route=trakt_selected_episodes&feed=next&ref=c662c2f6b6e452f48dfc857767ed0e38ee538a731a29c2fcf712fead8bbd666b',
        'route=trakt_selected_episodes&feed=selected_upcoming&ref=76b719caf075e89cc888d099b624e5056b004b428671e54976a783ee4f078347',
        'route=trakt_selected_episodes&feed=selected_unwatched&ref=6bbb27766ec47124e8b4c72a8b5c181b9e374f90e14838ab3eeea6442bd6e8a5',
        'route=trakt_selected_episodes&feed=selected_recent_7&ref=0293e241c3c6d4964124c90ad8de858b783e548a2517b71e3bfa55f0c150e358',
        'route=trakt_selected_episodes&feed=selected_recent_30&ref=b85e83c9935668e343368170b55ec19bd55609817feb16ea276e080ed2f7ede7',
        'route=trakt_selected_episodes&feed=selected_upcoming_7&ref=312a50327a5126900574b353cb30e79ca9dec6f0651119d22c73792752e9ec01',
        'route=trakt_selected_episodes&feed=selected_today&ref=ccd1396d08ba443d70b09d545eeb075974b585ef4f6003c0d97ff32d32a04ea2',
    ),
    'trakt_dashboard_sources': (
        'route=trakt_dashboard_shows&feed=dashboard_all&ref=f1fbcbcd2bfb79938b209993138b8875543e9ac8061f101440bde3aaf59f0576',
        'route=trakt_dashboard_shows&feed=dashboard_started&ref=b511eb365512faca6af238fd8fbd2a56e4aef90c4976effb214f2af8a03f77e8',
        'route=trakt_dashboard_shows&feed=dashboard_new&ref=15b102affae1d59dc93f98cb9f6c47d799144761b7a4b247359920fcaeb79391',
        'route=trakt_dashboard_shows&feed=dashboard_current&ref=9f537f38c1bdce31ce17849fc48f4875792158b7cf30903c23b884d2ba5f0c5d',
        'route=trakt_dashboard_shows&feed=dashboard_upcoming&ref=b62c7fb911f934ba95ddee517e1555bf7e40bd4aba16fc76095abefd46b2956d',
        'route=trakt_dashboard_shows&feed=dashboard_paused&ref=e2eb17561dae0f1d1a45805cf161771fcb6480a98105868a340b239063ff5234',
        'route=trakt_dashboard_shows&feed=dashboard_unknown_watch&ref=320b3acd5032f94db68c04d855a0e4bea90402dc5d292f06c68ed56b31def51f',
        'route=trakt_dashboard_shows&feed=dashboard_no_aired&ref=f3f784a768a31c4346833857aed55cd2df93f8ed19b3b2b2760703e129ed4382',
    ),
    'trakt_catalogue_sources': (
        'route=trakt_catalogue&feed=catalogue_all&ref=c48df8eec7b7d59910f7e54def927c371efe6e35073eba55f53dd3f1b7d43103',
        'route=trakt_catalogue&feed=catalogue_movies&ref=c782c148e5cac86c6ed5ff561961f045c92a8961f6d76dd3f3cc1eccd778b03d',
        'route=trakt_catalogue&feed=catalogue_shows&ref=b172a1a9a5d00147e5932b7aa2552b3ba88e994d0956ad7a0a9bfef542f389c1',
        'route=trakt_catalogue&feed=catalogue_shared&ref=3d656b55462bead3c8886bfca6ec7c5f85b3de6a0f9eac5667750043a6aef7ea',
        'route=trakt_catalogue&feed=catalogue_released&ref=0aa3c0a0caf19dbb6af1cc65658b7245eefd3af4f8b32a260e537a9d4c349262',
        'route=trakt_catalogue&feed=catalogue_upcoming&ref=0e82684bd814842d081a0094682894236184a6e3fbd3ce38298c4ba10d7409ad',
        'route=trakt_catalogue&feed=catalogue_next_30&ref=2991e4786c01349a337d8d8bc450812b9212f33f30ba9649e0ee660c9be6fb42',
        'route=trakt_catalogue&feed=catalogue_undated&ref=5948b8c0ae1dab35dd4750ea74276c746ccdf20afa1ca5d0342243f0b4f3bf7b',
        'route=trakt_catalogue&feed=catalogue_single&ref=512153f1cffefb4145da713716da9fde7362744dac851f888c0f35239eb7199d',
        'route=trakt_catalogue&feed=catalogue_released_movies&ref=57d14bea9687f9bc04b6c5c7d008297b55315c5e3759985497906ec777e189b7',
        'route=trakt_catalogue&feed=catalogue_released_shows&ref=9cf12f589e5065516a4928079fbab6c253cca6c624e117463f12b310f2e34d70',
        'route=trakt_catalogue&feed=catalogue_upcoming_movies&ref=d2791e6d53273ac49d4dadcddfd0b693475ec2cec93f675c98429a803fac7396',
        'route=trakt_catalogue&feed=catalogue_upcoming_shows&ref=9c214975699db94ef0f1281a3d346146265d13fc11f9d3f5e1f73ec71663271a',
    ),
}


class SavedWidgetCompatibilityTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        with closing(sqlite3.connect(Path(self.profile) / 'trakt/preferences.sqlite3')) as db, db:
            db.execute('UPDATE widget_identity SET secret=?', (bytes(range(32)),))
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self,
                                    addon_id='plugin.video.homefx.development')
        self.intercept = self.synthetic_reads
        self.library = self.reopen()
        self.library.select_lists(['trakt-list:1', 'trakt-list:2'])

    def synthetic_reads(self, path):
        if path.startswith('/users/me/lists?'):
            return Response(200, body=[{'ids': {'trakt': i}, 'name': 'Same name'} for i in (1, 2)])
        if '/items?' in path or path.startswith(('/sync/', '/calendars/')):
            return Response(200, body=[])
        return None

    def picker(self, route):
        self.library = self.reopen()
        self.assertEqual(self.render(BASE + 'route=' + route, widget=True).state, 'ready')
        return [url for url, _, folder in self.rows if folder]

    def test_saved_feeds_still_open_after_reordering_and_allow_new_picker_choices(self):
        self.library.select_lists(['trakt-list:2', 'trakt-list:1'])
        for route, queries in SAVED.items():
            current = self.picker(route)
            for query in queries:
                with self.subTest(query=query):
                    target = BASE + query
                    self.assertIn(target, current)
                    self.library = self.reopen()
                    # An accepted link with zero titles succeeds. An invalid link fails.
                    self.assertEqual(self.render(target, widget=True).state, 'empty')
                    self.assertEqual(self.ends, [(True, False)])
        self.assertEqual(self.events, [])
        self.assertEqual(self.details, [])

    def test_reordering_identically_named_lists_never_changes_a_saved_row_target(self):
        self.assertEqual(self.picker('trakt_sources'), [LIST_1, LIST_2])
        self.library.select_lists(['trakt-list:2', 'trakt-list:1'])
        self.assertEqual(self.picker('trakt_sources'), [LIST_2, LIST_1])
        for ident, saved in enumerate((LIST_1, LIST_2), 1):
            self.library = self.reopen()
            self.calls.clear()
            self.assertEqual(self.render(saved, widget=True).state, 'empty')
            self.assertEqual([path for path in self.calls if '/items?' in path],
                             [f'/users/me/lists/{ident}/items?extended=full&page=1&limit=100'])

    def test_old_links_cannot_select_a_different_account_with_the_same_lists(self):
        self.store.install(TokenSet('synthetic-b', 'synthetic-refresh-b', 10000))
        self.library = self.reopen()
        self.library.select_lists(['trakt-list:1', 'trakt-list:2'])
        for saved in [LIST_1, LIST_2] + [BASE + queries[0] for queries in SAVED.values()]:
            with self.subTest(saved=saved):
                self.library = self.reopen()
                self.calls.clear()
                self.assertEqual(self.render(saved, widget=True).state, 'unavailable')
                self.assertEqual(self.ends, [(False, False)])
                self.assertFalse(self.rows)
                self.assertFalse(any('/items?' in path or path.startswith(('/sync/', '/calendars/'))
                                     for path in self.calls))
