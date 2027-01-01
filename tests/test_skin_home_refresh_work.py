"""Recheck only pending Home pins across two synthetic catalogue snapshots."""
from collections import UserDict
from dataclasses import replace
from unittest import TestCase

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title


class MeteredRows(UserDict):
    """Count individual and bulk row reads, including searches by name."""

    def __init__(self, source):
        super().__init__(source)
        self.reads = []

    def __getitem__(self, key):
        self.reads.append(key)
        return super().__getitem__(key)


class HomeRefreshWorkTests(TestCase):
    def setUp(self):
        self.lists = [Playlist(i, f'List {i}', 'viewer', True, (Title('movie', i, 'Film'),))
                      for i in range(1, 101)]
        self.probes = []
        self.old = self.catalogue('old')
        self.rows = HomeRows(self.old)

    def catalogue(self, name):
        def check():
            self.probes.append(name)
            return 'viewer', 1

        return PlaylistCatalogue('viewer', 1, self.lists, check)

    def test_refresh_reads_only_visible_and_hidden_pins_and_keeps_custom_order(self):
        self.rows.pin(100)
        self.rows.hide(100)
        self.rows.pin(2)
        self.lists[-1] = replace(self.lists[-1], name='New heading')
        fresh = self.catalogue('new')
        for source in (self.old, fresh):
            source._rows = MeteredRows(source._rows)
        self.probes.clear()
        self.rows.refresh(fresh)
        self.assertEqual(self.probes, ['new', 'new', 'old', 'old'])
        for source in (self.old, fresh):
            self.assertCountEqual(source._rows.reads, [2, 100])
        self.assertEqual([(row.name, visible) for row, visible in self.rows.settings()],
                         [('New heading', False), ('List 2', True)])

    def test_empty_layout_still_retires_on_a_late_old_profile_change(self):
        replies = iter([('viewer', 1), ('viewer', 2)])
        self.old._probe = lambda: next(replies)
        with self.assertRaises(PlaylistError):
            self.rows.refresh(self.catalogue('new'))
        with self.assertRaises(PlaylistError):
            self.rows.playlists()

    def test_old_closing_probe_withdraws_fresh_pins_before_refresh_returns(self):
        for key in (100, 50, 2):
            self.rows.pin(key)
        self.rows.hide(100)
        fresh = self.catalogue('new')

        def withdraw():
            if self.probes[-1] == 'old':
                fresh.revoke(100)
                fresh.revoke(2)
            self.probes.append('old')
            return 'viewer', 1

        self.old._probe = withdraw
        self.rows.refresh(fresh)
        revision = self.rows.revision
        self.assertEqual([row.id for row, _ in self.rows.settings()], [50])
        self.assertIs(self.rows.revision, revision)
        self.rows.refresh(self.catalogue('restored'))
        self.assertEqual([row.id for row, _ in self.rows.settings()], [50])

    def test_expired_fresh_catalogue_cannot_replace_the_old_view(self):
        self.rows.pin(100)
        fresh = self.catalogue('new')

        def expire():
            fresh._probe = lambda: ('viewer', 2)
            fresh.current()
            return 'viewer', 1

        self.old._probe = expire
        with self.assertRaises(PlaylistError):
            self.rows.refresh(fresh)
        with self.assertRaises(PlaylistError):
            self.rows.refresh(self.catalogue('restored'))
