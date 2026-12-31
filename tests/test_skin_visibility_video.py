"""Viewer-requested visibility on the Home and Search recording player."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_skin_discovery import MEDIA
from test_skin_source import local
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_subtitles import SubtitleView
from tools.skin_tabs import SkinTabs


class VisibilityTests(TestCase):
    def open(self, *, search=False, tracks=None, supplied=False):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.scope = ('viewer', 4)
        listing = Playlist(5, 'Private', 'viewer', True, (Title('movie', 8, 'Sample'),))
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        editor = SavedHome(folder.name, self.catalogue)
        editor.rows.pin(5)
        self.cancel = Mock(return_value=False)
        self.tabs = SkinTabs(editor, cancelled=self.cancel, tracks=tracks)
        self.video = self.tabs.video
        self.source = self.video._source
        if search:
            for key in ('right', 'right', 'down'):
                self.tabs.press(key)
            self.tabs.active.edit(402, 'Sample')
            self.card = self.tabs.active.flush()
        else:
            self.card = self.tabs.press('down')
        options = (dict(scope='supplied', supplied=lambda title: [local(title, MEDIA)]) if supplied
                   else dict(scope='local', local=lambda title: [local(title)]))
        self.choose(**options)

    def choose(self, **options):
        panel = self.tabs.press('select').panel
        status, self.handle = self.video.request(panel, requested=True, prompt=lambda menu: 0, **options)
        self.assertEqual(status, 'accepted')

    def change(self, visible, requested=True):
        return self.video.set_subtitle_visibility(self.handle, visible, requested=requested)

    def stop(self):
        self.handle.callback('onPlayBackStopped')()
        self.assertEqual(self.video.take_focus(self.handle), self.card)
        self.assertIsNone(self.video.take_focus(self.handle))

    def test_home_and_search_hide_during_pause_show_after_resume_without_embedded_tracks(self):
        for search in (False, True):
            with self.subTest(search=search):
                self.open(search=search)
                self.assertEqual(self.change(False), SubtitleView('stale'))
                self.handle.callback('onAVStarted')()
                self.handle.sample(27, 90)()
                self.handle.callback('onPlayBackPaused')()
                self.assertEqual(self.change(False), SubtitleView('recorded'))
                sample = self.handle._selection.snapshot()
                self.assertEqual((sample.state, sample.position), ('paused', 27))
                self.handle.callback('onPlayBackResumed')()
                self.assertEqual(self.change(True), SubtitleView('recorded'))
                self.assertEqual(self.source.visibility_requests, (False, True))
                self.assertEqual(self.source.selected_tracks, ())
                self.stop()

    def test_visibility_requires_explicit_boolean_and_does_not_reselect_or_search(self):
        self.open(tracks=('en', 'fr'))
        self.handle.callback('onAVStarted')()
        for value in (1, 0, None, 'hide'):
            self.assertEqual(self.change(value), SubtitleView('invalid'))
            self.assertEqual(self.change(True, value), SubtitleView('ignored'))
        self.assertEqual(self.video.track(self.handle, lambda labels: 1, requested=True).state, 'selected')
        self.assertEqual(self.source.visibility_requests, ())
        self.assertEqual(self.change(False), SubtitleView('recorded'))
        nested = []

        def dialog():
            nested.append(self.change(True))
            return 'cancelled'

        self.assertEqual(self.video.subtitles(self.handle, dialog, requested=True).state, 'cancelled')
        self.assertEqual(nested, [SubtitleView('busy')])
        self.assertEqual(self.source.visibility_requests, (False,))
        self.assertEqual(self.source.selected_tracks, (1,))
        self.stop()

    def test_busy_menu_or_native_offer_never_queues_a_change(self):
        self.open()
        self.handle.callback('onAVStarted')()
        for lock in (self.source._menu._lock, self.handle._selection._offer_lock):
            with lock:
                self.assertEqual(self.change(False), SubtitleView('busy'))
        self.assertEqual(self.source.visibility_requests, ())
        self.assertEqual(self.change(True), SubtitleView('recorded'))
        self.assertEqual(self.source.visibility_requests, (True,))
        self.stop()

    def test_supplied_media_never_records_visibility(self):
        self.open(supplied=True)
        self.handle.callback('onAVStarted')()
        self.assertEqual(self.change(False), SubtitleView('stale'))
        self.assertEqual(self.source.visibility_requests, ())
        self.stop()

    def test_queued_stop_and_replay_of_same_file_require_new_handle(self):
        self.open()
        previous = self.handle
        previous.callback('onAVStarted')()
        pending = previous.callback('onPlayBackStopped')
        self.assertEqual(self.change(True), SubtitleView('stale'))
        self.assertIsNone(self.video.take_focus(previous))
        pending()
        self.assertEqual(self.video.take_focus(previous), self.card)
        self.choose(scope='local', local=lambda title: [local(title)])
        self.handle.callback('onAVStarted')()
        self.assertEqual(self.video.set_subtitle_visibility(previous, False, requested=True), SubtitleView('stale'))
        self.assertEqual(self.change(True), SubtitleView('recorded'))
        self.assertEqual(self.source.visibility_requests, (True,))
        self.stop()

    def test_revocation_or_redirected_recording_never_receives_a_request(self):
        for loss in ('file', 'profile', 'list', 'redirect'):
            with self.subTest(loss=loss):
                self.open(search=True)
                self.handle.callback('onAVStarted')()
                player = self.source._recorder
                if loss == 'file':
                    player.items.clear()
                elif loss == 'profile':
                    self.scope = ('other', 4)
                elif loss == 'list':
                    self.catalogue.revoke(5)
                else:
                    player.visibility = []
                self.assertEqual(self.change(True), SubtitleView('stale'))
                self.assertEqual(self.source.visibility_requests, ())
                self.assertEqual(player.visibility, [])

    def test_stop_after_append_is_uncertain_without_retry_and_preserves_return(self):
        self.open()
        self.handle.callback('onAVStarted')()
        pending = []

        def cancelled():
            if self.source.visibility_requests and not pending:
                pending.append(self.handle.callback('onPlayBackStopped'))
            return False

        self.cancel.side_effect = cancelled
        self.assertEqual(self.change(False), SubtitleView('uncertain'))
        self.assertEqual(self.source.visibility_requests, (False,))
        self.assertIsNone(self.video.take_focus(self.handle))
        pending[0]()
        self.assertEqual(self.video.take_focus(self.handle), self.card)
