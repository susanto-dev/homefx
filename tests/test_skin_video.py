"""A synthetic local recording across Home and Search with a single editor."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_skin_resume import LOCAL, NOW, REMOTE
from test_skin_source import MOVIE, local
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs


class TabVideoTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        listing = Playlist(5, 'Private', 'viewer', True, (Title('movie', 8, 'Sample'),))
        editor = SavedHome(folder.name, PlaylistCatalogue('viewer', 4, [listing], lambda: ('viewer', 4)))
        editor.rows.pin(5)
        self.cancel = Mock(return_value=False)
        self.tabs = SkinTabs(editor, cancelled=self.cancel, tracks=("en", "fr"))
        self.video = self.tabs.video
        self.card = self.tabs.press('down')
        self.panel = self.tabs.press('select').panel
        self.reader = Mock(side_effect=lambda title: [local(title)])
        self.prompt = Mock(return_value=0)

    def request(self, requested=True):
        return self.video.request(self.panel, requested=requested, scope='local',
                                  local=self.reader, prompt=self.prompt)

    def start(self):
        state, handle = self.request()
        self.assertEqual(state, 'accepted')
        handle.callback('onAVStarted')()
        return handle

    def switch(self):
        self.tabs.press('back')
        self.tabs.press('right')
        self.tabs.press('right')
        self.tabs.press('down')
        self.tabs.active.edit(402, 'Sample')
        card = self.tabs.active.flush()
        self.panel = self.tabs.press('select').panel
        return card

    def test_compare_home_stop_in_search_and_return_once(self):
        first = self.start()
        first.sample(3900, 7200)()
        stop = first.callback('onPlayBackStopped')
        self.assertEqual(first.status().terminal, 'pending')
        self.assertIsNone(self.video.take_focus(first))
        stop()
        self.assertEqual(self.video.take_focus(first), self.card)
        self.assertIsNone(self.video.take_focus(first))
        card = self.switch()
        self.assertEqual(self.reader.call_count, 1)
        second = self.start()
        self.assertEqual(self.reader.call_count, 2)
        self.assertIsNone(self.video.take_focus(first))
        dialog = Mock(return_value='selected')
        self.assertEqual(self.video.subtitles(first, dialog, requested=True).state, 'stale')
        dialog.assert_not_called()
        view = ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, local=LOCAL, trakt=REMOTE)
        self.assertEqual(self.video.startup(second, started_ns=0, as_of=NOW, read=lambda: view,
                                            picker=lambda menu: 0), ('resume', 2400))
        second.sample(2400, 7200)()
        self.assertFalse(self.video.landing(first, 1))
        self.assertTrue(self.video.landing(second, 1))
        self.assertEqual(self.video.subtitles(second, dialog, requested=True).state, 'selected')
        second.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(second), card)
        self.assertIsNone(self.video.take_focus(second))

    def test_no_implicit_request_and_back_allows_another_choice(self):
        self.assertEqual(self.request(False), ('ignored', None))
        self.reader.assert_not_called()
        def back(menu):
            self.assertEqual(self.tabs.press('back').state, 'busy')
            self.assertEqual(self.request(), ('busy', None))
            return -1

        self.prompt.side_effect = back
        self.assertIsNone(self.request()[1])
        self.prompt.side_effect = None
        self.start()
        self.assertEqual(self.reader.call_count, 2)

    def test_cancel_before_read(self):
        self.cancel.return_value = True
        self.assertIsNone(self.request()[1])
        self.reader.assert_not_called()
        self.prompt.assert_not_called()

    def test_stop_during_subtitle_dialog_defers_return_on_both_tabs(self):
        for origin in ('home', 'search'):
            card = self.card if origin == 'home' else self.switch()
            handle = self.start()
            nested = []

            def stop():
                handle.callback('onPlayBackStopped')()
                nested.append(self.video.take_focus(handle))
                return 'selected'

            self.assertEqual(self.video.subtitles(handle, stop, requested=True).state, 'stale')
            self.assertEqual(nested, [None])
            self.assertEqual(self.video.take_focus(handle), card)
            self.assertIsNone(self.video.take_focus(handle))

    def test_remote_confirmation_then_manual_track_after_landing(self):
        handle = self.start()
        view = ProgressSnapshot('viewer', 4, MOVIE, 'other', 6600, NOW, trakt=REMOTE)
        nested = []
        picker = Mock(return_value=1)

        def confirm(menu, index):
            nested.append((index, self.video.track(handle, picker, requested=True).state))
            return True

        result = self.video.startup(handle, started_ns=0, as_of=NOW, read=lambda: view,
                                    picker=lambda menu: 0, confirm=confirm)
        self.assertEqual(result, ('resume', 2400))
        self.assertEqual(nested, [(0, 'busy')])
        picker.assert_not_called()
        handle.sample(2400, 6600)()
        self.assertTrue(self.video.landing(handle, 1))
        self.assertEqual(self.video.track(handle, picker, requested=True, preferred='fr').state, 'selected')
        picker.assert_called_once_with(('1. en', '2. fr (preferred)'))
        self.assertEqual(self.video._source.selected_tracks, (1,))
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(handle), self.card)
        self.assertEqual(self.video.track(handle, picker, requested=True).state, 'stale')
        picker.assert_called_once()
