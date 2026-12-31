"""Confirm a synthetic successor through the Home and Search remotes."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE
from test_native_series import row
from test_skin_source import SECOND, local
from tools.resume_choice import Activity
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_remote import HomeRemote
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource


class RemoteNext:
    def setUp(self):
        scope = ('viewer', 4)
        titles = (Title('show', 8, 'Series A'), Title('show', EPISODE['show_trakt_id'], 'Series B'))
        listing = Playlist(5, 'Private', 'viewer', True, titles)
        self.catalogue = PlaylistCatalogue(*scope, [listing], lambda: scope)
        rows = HomeRows(self.catalogue)
        rows.pin(5)
        self.source = SkinSource(rows, lambda: False)
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        activity = Activity(*scope, EPISODE, 'cut', 600, now, None, True, completed=True)
        self.series = [row(EPISODE, True, 31), row(NEXT, False, 32)]
        self.read = Mock(return_value=ProgressSnapshot(*scope, EPISODE.copy(), 'cut', 600, now,
                         local=activity, successor=NEXT.copy(), series=self.series))
        self.local = Mock(return_value=[local(NEXT), local(NEXT, SECOND)])
        self.pick = Mock(return_value=1)
        self.remote = self.open_series(rows, titles)
        self.card = self.remote.press('right')
        self.panel = self.remote.press('select').panel
        self.assertEqual(self.panel.title, 'Series B')

    def request(self, requested=True):
        return self.remote.request_sources(self.panel, self.source, requested=requested,
                                           scope='local', local=self.local, picker=self.pick)

    def test_confirm_then_choose_source_and_restore_exact_card_once(self):
        def confirm(offer):
            observed.append((offer.progress, self.remote.press('back').state, self.request()))
            return True

        observed = []
        self.assertEqual(self.request(), 'invalid')
        self.assertTrue(self.remote.choose_next(self.panel, self.read, confirm))
        self.assertEqual(observed, [('Next · S3E1', 'busy', 'busy')])
        self.assertEqual(self.request(False), 'ignored')
        self.local.assert_not_called()
        self.pick.assert_not_called()
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.request(), 'accepted')
        self.local.assert_called_once_with(NEXT)
        self.pick.assert_called_once()
        self.assertEqual(self.source.recorded, (SECOND,))
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        stop = handle.callback('onPlayBackStopped')
        self.assertIsNone(self.remote.take_focus(handle))
        stop()
        self.assertEqual(self.remote.take_focus(handle), self.card)
        self.assertIsNone(self.remote.take_focus(handle))

    def test_reopening_retires_old_panel_and_decline_clears_previous_choice(self):
        old = self.panel
        self.assertEqual(self.remote.press('back'), self.card)
        self.panel = self.remote.press('select').panel
        self.assertEqual(old, self.panel)
        self.assertFalse(self.remote.choose_next(old, self.read, lambda _: True))
        self.read.assert_not_called()
        self.assertTrue(self.remote.choose_next(self.panel, self.read, lambda _: True))
        self.assertFalse(self.remote.choose_next(self.panel, self.read, lambda _: False))
        self.assertEqual(self.request(), 'invalid')
        self.local.assert_not_called()

    def test_history_correction_in_source_picker_withdraws_confirmed_next(self):
        def correct(*_):
            self.series[0].update(watched=False, aired_unwatched=True)
            return 0

        self.assertTrue(self.remote.choose_next(self.panel, self.read, lambda _: True))
        self.pick.side_effect = correct
        self.assertNotEqual(self.request(), 'accepted')
        self.pick.assert_called_once()
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.remote.press('back'), self.card)


class HomeRemoteNextTests(RemoteNext, TestCase):
    def open_series(self, rows, titles):
        remote = HomeRemote(rows)
        remote.press('select')
        remote.press('left')
        remote.press('down')
        return remote

    def test_withdrawn_pin_during_confirmation_blocks_further_progress_reads(self):
        def revoke(_):
            self.catalogue.revoke(5)
            return True

        self.assertFalse(self.remote.choose_next(self.panel, self.read, revoke))
        self.read.assert_called_once_with()
        self.assertEqual(self.request(), 'invalid')
        self.local.assert_not_called()
        self.assertEqual(self.remote.press('back').state, 'selection_lost')


class SearchRemoteNextTests(RemoteNext, TestCase):
    def open_series(self, rows, titles):
        remote = SearchRemote(rows)
        remote.edit(403, ' Series ')
        remote.flush()
        remote.press('down')
        self.assertEqual(remote.press('select', fixture=titles).source, 'trakt')
        return remote
