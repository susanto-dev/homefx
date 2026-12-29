"""Explicit local source menu to a synthetic R9C decision and measured landing."""
from dataclasses import replace
from datetime import timedelta
import unittest
from unittest.mock import Mock

from test_native_playback import FIXTURE, MOVIE
from test_native_selection import SECOND
from test_resume_prompt import NOW, REMOTE
from tools.native_playback import EventResult
from tools.resume_prompt import ResumeView
from tools.source_discovery import SourceDiscovery


class SourceResumeTests(unittest.TestCase):
    def setUp(self):
        self.player = Mock()
        self.player.play.return_value = None
        self.player.getPlayingFile.return_value = FIXTURE
        self.owner = 4
        self.menu = SourceDiscovery(4, lambda: False, lambda: self.owner, local_player=self.player,
                                    media_player=self.player, resume_account='profile_A')
        self.view = ResumeView('profile_A', FIXTURE, 'cut', 7200, NOW - timedelta(hours=1), REMOTE, 'cut')
        self.prompt = Mock(return_value=0)
        self.start()

    def choose(self, scope='local'):
        def entry(path):
            return dict(identity=MOVIE.copy(), fixture=path, generation=4, authorized=True)
        return self.menu.choose(MOVIE, scope=scope, local=lambda _: [entry(SECOND), entry(FIXTURE)],
                                supplied=lambda _: [entry('https://media.example/other.mp4')], cloud=self.fail,
                                picker=lambda *_: 1 if scope == 'local' else 0)

    def start(self):
        self.assertEqual(self.choose(), ('accepted', None))
        self.handle = self.menu.local_callbacks
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)

    def decide(self):
        return self.menu.resume_local(self.handle, started_ns=0, as_of=NOW, read=lambda: self.view,
                                      prompt=self.prompt)

    def sample(self, offset):
        self.assertEqual(self.handle.sample(offset, 7200)(), EventResult.ACCEPTED)

    def stop(self):
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def tearDown(self):
        self.player.seekTime.assert_not_called()

    def test_suggestion_never_seeks_and_requires_an_independent_landing(self):
        self.player.play.assert_called_once_with(item=FIXTURE)
        self.assertEqual(self.decide(), ('resume', 2400))
        self.assertEqual(self.decide(), ('stale', None))
        self.sample(2400)
        self.assertTrue(self.menu.observe_local_landing(self.handle, 1))
        self.assertFalse(self.menu.observe_local_landing(self.handle, 2))
        self.prompt.assert_called_once()

    def test_same_file_replay_preserves_local_bookmark_without_retained_handle(self):
        self.sample(3900)
        self.stop()
        del self.handle
        self.start()
        self.view = replace(self.view, trakt=None)
        self.assertEqual(self.decide(), ('resume', 3900))
        self.sample(3900)
        self.assertTrue(self.menu.observe_local_landing(self.handle, 2))

    def test_stale_handle_cannot_spend_another_replays_decision(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        old = self.handle
        self.stop()
        self.start()
        self.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(), ('beginning', None))
        self.sample(0)
        self.assertFalse(self.menu.observe_local_landing(old, 1))
        self.assertTrue(self.menu.observe_local_landing(self.handle, 1))

    def test_stop_inside_dialog_prevents_handoff_and_reentry(self):
        nested = []

        def stop(*_):
            self.stop()
            nested.append(self.choose())
            return 0

        self.prompt.side_effect = stop
        self.assertEqual(self.decide(), ('stale', None))
        self.assertEqual(nested, [('busy', None)])
        self.assertFalse(self.menu.observe_local_landing(self.handle, 1))

    def test_changed_edition_invalidates_even_an_exact_offset(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        self.view = replace(self.view, edition='alternate')
        self.sample(2400)
        self.assertFalse(self.menu.observe_local_landing(self.handle, 1))
        self.view = replace(self.view, edition='cut')
        self.assertFalse(self.menu.observe_local_landing(self.handle, 1))

    def test_foreign_activity_never_reaches_prompt(self):
        self.view = replace(self.view, trakt=replace(REMOTE, identity=dict(MOVIE, trakt_id=99999)))
        self.assertEqual(self.decide(), ('unavailable', None))
        self.prompt.assert_not_called()

    def test_intervening_direct_media_breaks_local_bookmark_lineage(self):
        self.sample(3900)
        self.stop()
        previous = self.handle
        self.assertEqual(self.choose('supplied'), ('accepted', None))
        self.assertEqual(self.menu.media_callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.start()
        self.view = replace(self.view, trakt=None)
        self.assertEqual(self.decide(), ('empty', None))
        self.prompt.assert_not_called()
        self.assertTrue(previous.terminal_accepted)

    def test_foreign_account_before_dialog_and_replacement_after_choice(self):
        self.view = replace(self.view, account='other')
        self.assertEqual(self.decide(), ('stale', None))
        self.prompt.assert_not_called()
        self.stop()
        self.start()
        self.view = replace(self.view, account='profile_A')
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample(2400)
        self.owner = 5
        self.assertFalse(self.menu.observe_local_landing(self.handle, 1))

    def test_queued_terminal_event_invalidates_landing_before_delivery(self):
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample(2400)
        stopped = self.handle.callback('onPlayBackStopped')
        self.assertFalse(self.menu.observe_local_landing(self.handle, 1))
        self.assertEqual(stopped(), EventResult.ACCEPTED)
