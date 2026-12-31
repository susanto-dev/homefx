"""Exercise explicit Home remote choices with synthetic Video recorders."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_native_series import row
from test_skin_discovery import MEDIA
from test_skin_source import EPISODE, FILE, MOVIE, SECOND, local
from tools.skin_episodes import SeriesSnapshot
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote, RemoteView
from tools.skin_source import SkinSource


class RemoteSourceTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        cards = (Title('movie', 8, 'One'), Title('show', 8, 'Series'))
        many = tuple(Title('movie', i, f'Movie {i}') for i in range(10, 31))
        lists = [Playlist(7, 'First', 'viewer', True, cards),
                 Playlist(9, 'Second', 'viewer', True, many + cards)]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(7)
        self.rows.pin(9)
        self.remote = HomeRemote(self.rows)
        self.cancelled = False
        self.source = SkinSource(self.rows, lambda: self.cancelled)
        self.reader = Mock(return_value=[local(MOVIE), local(MOVIE, SECOND)])
        self.picker = Mock(return_value=1)

    def press(self, *keys):
        for key in keys:
            view = self.remote.press(key)
        return view

    def request(self, panel, **changes):
        args = dict(source=self.source, requested=True, scope='local', local=self.reader, picker=self.picker)
        return self.remote.request_sources(panel, **dict(args, **changes))

    def test_filtered_second_page_returns_once_after_matching_delivery_and_keeps_up_trail(self):
        first = self.press('select', 'right', 'down')
        target = self.press('down', *(['right'] * 21))
        self.assertEqual((target.control, target.window.page, target.window.rows[0].list_id, target.card),
                         (202, 2, 9, 1))
        panel = self.press('select').panel
        self.assertEqual(panel.title, 'One')
        self.assertEqual(self.request(panel, requested=1), 'ignored')
        self.reader.assert_not_called()
        self.assertEqual(self.request(panel), 'accepted')
        self.reader.assert_called_once_with(MOVIE)
        self.picker.assert_called_once_with((('local', 'local', 0), ('local', 'local', 1)), (), False)
        self.assertEqual(self.source.recorded, (SECOND,))
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        deliver = handle.callback('onPlayBackStopped')
        self.assertIsNone(self.remote.take_focus(handle))
        self.assertEqual(self.press('back'), RemoteView('busy'))
        self.assertEqual(self.request(panel), 'busy')
        deliver()
        self.assertEqual(self.remote.take_focus(handle), target)
        self.assertIsNone(self.remote.take_focus(handle))
        self.assertEqual(self.press('up'), first)

    def test_stale_panel_and_other_home_cannot_supply_the_target(self):
        card = self.press('down')
        self.assertEqual(self.request(card.panel), 'invalid')
        old = self.press('select').panel
        self.assertEqual(self.press('back'), card)
        panel = self.press('select').panel
        self.assertEqual(old, panel)
        self.assertEqual(self.request(old), 'invalid')
        other = SkinSource(HomeRows(self.catalogue), lambda: False)
        self.assertEqual(self.request(panel, source=other), 'invalid')
        self.reader.assert_not_called()
        self.picker.assert_not_called()

    def test_back_from_picker_preserves_details_and_does_not_fall_back(self):
        card = self.press('down')
        below = self.press('down', *(['right'] * 21))
        self.assertEqual(self.press('up'), card)
        panel = self.press('select').panel
        nested = []

        def back(*_):
            nested.append((self.press('right'), self.request(panel)))
            return -1

        self.assertEqual(self.request(panel, picker=back), 'cancelled')
        self.assertEqual(nested, [(RemoteView('busy'), 'busy')])
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.press('back'), card)
        self.assertEqual(self.press('down'), below)
        self.reader.assert_called_once_with(MOVIE)

    def test_old_local_stop_cannot_claim_supplied_return(self):
        first = self.press('down')
        self.assertEqual(self.request(self.press('select').panel), 'accepted')
        old = self.source.local_callbacks
        old.callback('onPlayBackStopped')()
        self.assertEqual(self.remote.take_focus(old), first)
        second = self.press('down', *(['right'] * 21))
        self.assertEqual(self.request(self.press('select').panel, scope='supplied',
                                      supplied=lambda _: [local(MOVIE, MEDIA)], picker=lambda *_: 0), 'accepted')
        self.reader.assert_called_once()
        self.assertEqual(self.source.media_recorded, (MEDIA,))
        current = self.source.media_callbacks
        current.callback('onAVStarted')()
        current.callback('onPlayBackEnded')()
        self.assertIsNone(self.remote.take_focus(old))
        self.assertEqual(self.remote.take_focus(current), second)

    def test_same_id_show_needs_its_own_episode_and_a_separate_request(self):
        show = self.press('down', 'right')
        panel = self.press('select').panel
        view = SeriesSnapshot(*self.scope, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        pick = Mock(return_value=0)
        self.assertEqual(self.request(panel), 'invalid')
        self.assertTrue(self.remote.choose_episode(panel, lambda: view, pick))
        pick.assert_called_once_with(('S2E3 · Unwatched',))
        self.assertFalse(self.remote.choose_episode(panel, lambda: view, lambda _: -1))
        self.assertEqual(self.request(panel), 'invalid')
        self.assertTrue(self.remote.choose_episode(panel, lambda: view, pick))
        panel = self.press('back', 'select').panel
        self.assertEqual(self.request(panel), 'invalid')
        self.assertTrue(self.remote.choose_episode(panel, lambda: view, pick))
        self.reader.assert_not_called()
        self.assertEqual(self.source.recorded, ())
        self.reader.return_value = [local(EPISODE)]
        self.assertEqual(self.request(panel, picker=lambda *_: 0), 'accepted')
        self.reader.assert_called_once_with(EPISODE)
        self.assertEqual(self.source.recorded, (FILE,))
        handle = self.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.remote.take_focus(handle), show)

    def test_withdrawal_in_picker_prevents_dispatch_and_clears_details_on_back(self):
        panel = self.press('down', 'select').panel

        def withdraw(*_):
            self.catalogue.revoke(7)
            return 0

        self.assertNotEqual(self.request(panel, picker=withdraw), 'accepted')
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.press('back'), RemoteView('selection_lost'))

    def stopped(self):
        panel = self.press('down', 'select').panel
        self.assertEqual(self.request(panel), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        return handle

    def test_cancelled_return_cannot_be_replayed(self):
        handle = self.stopped()
        self.cancelled = True
        self.assertEqual(self.remote.take_focus(handle), RemoteView('selection_lost'))
        self.cancelled = False
        self.assertIsNone(self.remote.take_focus(handle))
        self.assertEqual(self.press('up'), RemoteView('tab'))

    def test_hidden_target_cannot_restore_a_neighbour(self):
        handle = self.stopped()
        self.rows.hide(7)
        self.assertEqual(self.remote.take_focus(handle), RemoteView('selection_lost'))
        self.assertEqual(self.press('down').window.rows[0].list_id, 9)

    def test_profile_change_clears_display_and_trail(self):
        handle = self.stopped()
        self.scope = ('viewer', 5)
        self.assertEqual(self.remote.take_focus(handle), RemoteView('selection_lost'))
        self.assertEqual(self.press('up'), RemoteView('tab'))

    def test_busy_dialog_defers_return_without_consuming_it(self):
        handle = self.stopped()
        with self.rows._dialog_lock:
            self.assertIsNone(self.remote.take_focus(handle))
        self.assertEqual(self.remote.take_focus(handle).state, 'card')
