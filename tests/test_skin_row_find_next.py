"""Repeat a successful title Find without another keyboard submission."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote_source as video
from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote


class RowFindNextTests(TestCase):
    def open_row(self, kind, *, prefix='Night'):
        self.scope = ('viewer', 1)
        self.probe = Mock(return_value=self.scope)
        items = tuple(Title('movie', i, f'{prefix} {i}') for i in range(1, 1984))
        self.source = PlaylistCatalogue(*self.scope, [Playlist(1, 'Row', 'viewer', True, items)], self.probe)
        rows = HomeRows(self.source)
        rows.pin(1)
        remote = kind(rows)
        remote.press('down')
        if kind is ListRemote:
            remote.press('down')
            remote.press('select')
        self.probe.reset_mock()
        return remote

    def position(self, view):
        self.assertTrue(view.matched)
        if view.state == 'card':
            return view.window.page, view.window.rows[view.row].cards[view.card][1]
        self.assertEqual(view.state, 'preview')
        return view.page, view.preview.cards[view.focus][1]

    def test_five_repeats_wrap_with_one_query_and_only_destination_reads(self):
        for kind in (HomeRemote, ListRemote):
            for shortcut in (False, True):
                remote = self.open_row(kind)
                with (self.subTest(kind=kind, shortcut=shortcut),
                      patch.object(self.source, 'preview', wraps=self.source.preview) as read,
                      patch.object(remote, 'find_title', wraps=remote.find_title) as keyboard):
                    first = remote.find_title(' Night 198 ')
                    results = [first] + [remote.find_next() if shortcut else remote.find_title('night 198')
                                         for _ in range(5)]
                    self.assertEqual([self.position(view) for view in results],
                                     [(10, 198), (99, 1980), (100, 1981), (100, 1982), (100, 1983), (10, 198)])
                    self.assertEqual(keyboard.call_count, 1 if shortcut else 6)
                    self.assertEqual([call.kwargs['page'] for call in read.call_args_list], [10, 99, 100, 10])
                    self.assertEqual(self.probe.call_count, 48 if kind is HomeRemote else 28)

    def test_miss_or_navigation_retires_the_last_hit_and_close_discards_the_session(self):
        for kind in (HomeRemote, ListRemote):
            remote = self.open_row(kind)
            self.assertEqual(remote.find_next().state, 'invalid')
            remote.find_title('Night 198')
            self.assertFalse(remote.find_title('Absent').matched)
            self.assertEqual(remote.find_next().state, 'invalid')
            remote.find_title('Night 198')
            remote.press('right')
            self.assertEqual(remote.find_next().state, 'invalid')
            remote.find_title('Night 198')
            remote.press('back')
            self.assertEqual(remote.find_next().state, 'invalid')
            remote.close()
            self.assertEqual(remote.find_next().state, 'closed')

    def test_normalization_can_expand_past_the_keyboard_limit(self):
        for kind in (HomeRemote, ListRemote):
            remote = self.open_row(kind, prefix='ß' * 128)
            self.assertEqual(self.position(remote.find_title('ß' * 128)), (1, 1))
            self.assertEqual(self.position(remote.find_next()), (1, 2))

    def test_withdrawal_while_advancing_blocks_nested_input_and_drops_the_search(self):
        for kind in (HomeRemote, ListRemote):
            remote = self.open_row(kind)
            remote.find_title('Night 198')
            nested = []

            def withdraw():
                nested.append(remote.find_next().state)
                self.source.revoke(1)
                return self.scope

            self.probe.side_effect = withdraw
            self.assertEqual(remote.find_next().state, 'selection_lost')
            self.assertEqual(set(nested), {'busy'})
            self.assertEqual(remote.find_next().state, 'invalid')

    def test_home_details_and_recorded_stop_keep_the_find_until_focus_changes(self):
        case = video.RemoteSourceTests()
        case.setUp()
        case.press('down')
        first = case.remote.find_title('e')
        case.press('select')
        self.assertEqual(case.remote.find_next().state, 'invalid')
        self.assertEqual(case.press('back'), first)
        self.assertEqual(case.request(case.press('select').panel), 'accepted')
        handle = case.source.local_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.assertEqual(case.remote.find_next().state, 'busy')
        stop()
        self.assertEqual(case.remote.take_focus(handle), first)
        second = case.remote.find_next()
        self.assertEqual(second.window.rows[second.row].cards[second.card][:2], ('show', 8))
        self.assertEqual(case.remote.find_next(), first)
        case.press('down')
        self.assertEqual(case.remote.find_next().state, 'invalid')
        case.reader.assert_called_once()
