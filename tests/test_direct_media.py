"""Explicit direct media in the synthetic picker and native recording session."""
import unittest
from unittest.mock import Mock

from tools.native_playback import EventResult
from tools.source_handoff import SourceHandoff


TITLE = {'kind': 'movie', 'trakt_id': 6}
MEDIA = 'https://media.example/movie.mp4'
OTHER = 'https://media.example/other.mkv'


def row(url):
    return dict(identity=TITLE.copy(), authorized=True, fixture=url, generation=2)


class SuppliedMediaTests(unittest.TestCase):
    def setUp(self):
        self.generation = 2
        self.cancelled = False
        self.player = Mock()
        self.player.play.return_value = None
        self.player.getPlayingFile.return_value = MEDIA
        self.provider = Mock()
        self.host = Mock()
        self.local = Mock()
        self.menu = SourceHandoff(2, lambda: self.cancelled, lambda: self.generation,
                                  local_player=self.local, provider=self.provider,
                                  host_player=self.host, media_player=self.player)

    def choose(self, **changes):
        options = dict(local=[], supplied=[row(MEDIA)], cloud=[], picker=lambda *_: 0)
        return self.menu.choose(TITLE, **dict(options, **changes))

    def tearDown(self):
        self.assertEqual(self.provider.mock_calls, [])
        self.host.assert_not_called()
        self.local.play.assert_not_called()

    def test_selected_url_goes_unchanged_to_recorder_with_synchronous_av_start(self):
        observed = []
        self.player.getPlayingFile.return_value = OTHER

        def play(*, item):
            observed.append(self.menu.media_callbacks.callback('onAVStarted')())
            observed.append(self.choose())

        self.player.play.side_effect = play
        self.assertEqual(self.choose(supplied=[row(OTHER), row(MEDIA)]), ('accepted', None))
        self.player.play.assert_called_once_with(item=OTHER)
        self.assertEqual(observed, [EventResult.ACCEPTED, ('busy', None)])
        self.assertEqual(self.menu.media_callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)

    def test_invalid_or_unauthorized_rows_do_not_trigger_discovery(self):
        search = Mock()
        for entry in (row(MEDIA + '?id=5'), row(MEDIA.replace('media.', 'other.')),
                      dict(row(MEDIA), authorized=False), dict(row(MEDIA), generation=1),
                      dict(row(MEDIA), identity=dict(TITLE, trakt_id=7))):
            with self.subTest(entry=entry):
                self.assertEqual(self.choose(supplied=[entry], search=search, reviewed=True,
                                             configured=True, enabled=True), ('invalid', None))
        search.assert_not_called()
        self.player.play.assert_not_called()

    def test_external_result_is_not_a_user_supplied_link(self):
        self.assertEqual(self.choose(supplied=[], reviewed=True, enabled=True, configured=True,
                                     search=lambda _: [row(MEDIA)]), ('unavailable', None))
        self.player.play.assert_not_called()

    def test_cancellation_or_account_change_in_menu_prevents_dispatch(self):
        def cancel(*_):
            self.cancelled = True
            return 0

        def replace(*_):
            self.generation += 1
            return 0

        self.assertEqual(self.choose(picker=cancel), ('cancelled', None))
        self.cancelled = False
        self.assertEqual(self.choose(picker=replace), ('session_changed', None))
        self.player.play.assert_not_called()

    def test_switched_file_invalidates_delayed_progress_and_ends_only_on_tagged_stop(self):
        self.assertEqual(self.choose(), ('accepted', None))
        handle = self.menu.media_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        delayed = handle.sample(5, 60)
        self.player.getPlayingFile.return_value = 'https://other.example/movie.mp4'
        self.assertEqual(delayed(), EventResult.STALE)
        self.player.getPlayingFile.return_value = MEDIA
        self.assertEqual(handle.callback('onPlayBackEnded')(), EventResult.STALE)
        stop = handle.callback('onPlayBackStopped')
        self.assertEqual(self.choose(), ('busy', None))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(), ('accepted', None))
        self.assertIsNot(handle, self.menu.media_callbacks)

    def test_replaced_file_reader_retires_progress_but_tagged_stop_still_releases(self):
        self.assertEqual(self.choose(), ('accepted', None))
        handle = self.menu.media_callbacks
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.ACCEPTED)
        delayed = handle.sample(5, 60)
        original = self.player.getPlayingFile
        self.player.getPlayingFile = Mock(return_value=OTHER)
        self.assertEqual(delayed(), EventResult.STALE)
        self.player.getPlayingFile.assert_not_called()
        self.player.getPlayingFile = original
        self.assertEqual(handle.callback('onPlayBackEnded')(), EventResult.STALE)
        self.assertEqual(handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.choose(), ('accepted', None))

    def test_reader_replaced_during_probe_cannot_authorize_same_url(self):
        self.assertEqual(self.choose(), ('accepted', None))
        handle = self.menu.media_callbacks

        def switch():
            self.player.getPlayingFile = Mock(return_value=MEDIA)
            return MEDIA

        self.player.getPlayingFile.side_effect = switch
        self.assertEqual(handle.callback('onAVStarted')(), EventResult.STALE)
        self.player.getPlayingFile.assert_not_called()

    def test_lost_acknowledgement_blocks_other_routes_without_fallback(self):
        self.player.play.side_effect = TimeoutError('private')
        self.assertEqual(self.choose(), ('start_uncertain', None))
        self.assertEqual(self.choose(local=[row('/homefx-rehearsal/movie.mp4')]), ('busy', None))
        self.assertEqual(self.choose(supplied=[row('https://host.example/demo')]), ('busy', None))
        self.player.play.assert_called_once_with(item=MEDIA)
