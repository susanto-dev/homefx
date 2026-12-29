"""R9C from synthetic provider recordings without bookmarks, seeks or retries."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from test_debrid_readiness import ACCOUNT, DebridFixture, download_page
from test_native_playback import MOVIE
from test_resume_prompt import NOW, REMOTE
from tools.cloud_handoff import CloudFixture
from tools.native_playback import EventResult
from tools.resume_prompt import ResumeView
from tools.source_discovery import SourceDiscovery


STALE = ('stale', None)
KEY = '/homefx-rehearsal/42.mkv'


class ProviderResumeTests(DebridFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.generation = self.initial.generation
        self.owner = object()
        self.rights = Mock(return_value=True)
        self.media, self.cloud = Mock(), Mock()
        self.media.play.return_value = self.cloud.play.return_value = None
        self.media.getPlayingFile.return_value = 'https://media.example/42.mkv'
        self.cloud.getPlayingFile.return_value = 'https://cdn.example/private/42'
        fixture = CloudFixture(self.cloud, self.owner, lambda: self.owner, self.rights)
        self.menu = SourceDiscovery(self.generation, lambda: False, lambda: self.generation,
                                    media_player=self.media, provider=self.open().session,
                                    cloud_fixture=fixture, resume_account='profile_A')
        self.view = ResumeView('profile_A', KEY, 'cut', 7200, None,
                               replace(REMOTE, generation=self.generation))
        self.read = Mock(side_effect=lambda: self.view)
        self.prompt = Mock(return_value=0)
        self.expected = len(self.network.calls)

    def tearDown(self):
        self.media.seekTime.assert_not_called()
        self.cloud.seekTime.assert_not_called()
        self.assertEqual(len(self.network.calls), self.expected)
        super().tearDown()

    def start(self, cloud=False):
        if cloud:
            self.network.responses.extend([ACCOUNT, download_page([42], 1), download_page([42], 1)])
            self.expected += 3
        row = dict(identity=MOVIE.copy(), fixture='cloud:42' if cloud else 'https://media.example/42.mkv',
                   generation=self.generation, authorized=True)
        self.assertEqual(self.menu.choose(MOVIE, local=self.fail, supplied=lambda _: [row],
                         cloud=self.fail, scope='supplied', picker=lambda *_: 0,
                         confirm_cloud=lambda *_: (True, True)), ('accepted', None))
        self.handle = self.menu.cloud_callbacks if cloud else self.menu.media_callbacks
        self.assertEqual(self.handle.callback('onAVStarted')(), EventResult.ACCEPTED)

    def decide(self):
        return self.menu.resume_provider(self.handle, started_ns=0, as_of=NOW,
                                         read=self.read, prompt=self.prompt)

    def sample(self, position):
        self.assertEqual(self.handle.sample(position, 7200)(), EventResult.ACCEPTED)

    def stop(self):
        self.assertEqual(self.handle.callback('onPlayBackStopped')(), EventResult.ACCEPTED)

    def test_direct_replay_cannot_reuse_prior_bookmark_even_for_identical_fixture(self):
        self.start()
        previous = self.menu._media.current
        self.sample(3800)
        self.stop()
        self.assertEqual(previous.stopped_bookmark()['position'], 3800)
        self.start()
        self.assertEqual(self.decide(), ('resume', 2400))
        self.assertEqual(self.prompt.call_args.args[0].options, (('trakt', 2400),))
        self.assertEqual(self.decide(), STALE)
        self.assertIsNone(self.menu._media.current.snapshot().position)
        self.sample(2400)
        self.assertFalse(self.menu.observe_local_landing(self.handle, 1))
        self.assertTrue(self.menu.observe_provider_landing(self.handle, 1))
        self.assertFalse(self.menu.observe_provider_landing(self.handle, 2))
        self.assertEqual(self.read.call_count, 3)

    def test_cloud_and_media_same_native_key_still_need_distinct_handles(self):
        self.start()
        self.assertEqual(self.decide(), ('resume', 2400))
        old = self.handle
        self.stop()
        self.start(cloud=True)
        self.prompt.return_value = 'beginning'
        self.assertEqual(self.decide(), ('beginning', None))
        self.sample(0)
        self.assertFalse(self.menu.observe_provider_landing(old, 1))
        self.assertTrue(self.menu.observe_provider_landing(self.handle, 1))
        self.assertFalse(self.menu.observe_provider_landing(self.handle, 2))

    def test_no_prompt_for_local_stop_fields_wrong_fixture_or_unverified_progress(self):
        original = self.view
        for changes in (dict(trakt=None), dict(stopped_at=NOW), dict(stopped_edition='cut'),
                        dict(fixture='https://media.example/42.mkv'),
                        dict(trakt=replace(original.trakt, verified=1)),
                        dict(trakt=replace(original.trakt, identity=dict(MOVIE, trakt_id=999)))):
            self.start()
            self.view = replace(original, **changes)
            self.assertIn(self.decide()[0], ('unavailable', 'stale'))
            self.assertEqual(self.decide(), STALE)
            self.stop()
        self.prompt.assert_not_called()

    def test_prompt_reentry_and_pending_stop_prevent_acceptance(self):
        self.start()
        nested = []

        def stop(*args):
            nested.append(self.decide())
            self.handle.callback('onPlayBackStopped')
            return 0

        self.prompt.side_effect = stop
        self.assertEqual(self.decide(), STALE)
        self.assertEqual(nested, [('busy', None)])
        self.assertFalse(self.menu.observe_provider_landing(self.handle, 1))

    def test_cloud_rights_lost_during_progress_read_veto_dialog(self):
        self.start(cloud=True)

        def withdraw():
            self.rights.return_value = False
            return self.view

        self.read.side_effect = withdraw
        self.assertEqual(self.decide(), STALE)
        self.prompt.assert_not_called()

    def test_changed_cloud_account_blocks_landing_before_another_progress_read(self):
        self.start(cloud=True)
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample(2400)
        self.owner = object()
        self.assertFalse(self.menu.observe_provider_landing(self.handle, 1))
        self.assertEqual(self.read.call_count, 2)

    def test_file_change_or_queued_stop_spends_landing_without_retry(self):
        for cloud in (False, True):
            self.start(cloud)
            self.assertEqual(self.decide(), ('resume', 2400))
            self.sample(2400)
            if cloud:
                self.handle.callback('onPlayBackStopped')
            else:
                self.media.getPlayingFile.return_value = 'https://media.example/43.mkv'
            self.assertFalse(self.menu.observe_provider_landing(self.handle, 1))
            self.assertFalse(self.menu.observe_provider_landing(self.handle, 2))
            if not cloud:
                self.stop()

    def _switch_during_file_check(self, count):
        def current():
            if self.read.call_count == count:
                self.menu._resume_account = 'profile_B'
            return 'https://media.example/42.mkv'
        self.media.getPlayingFile.side_effect = current

    def test_profile_switch_in_file_check_hides_prompt(self):
        self.start()
        self._switch_during_file_check(1)
        self.assertEqual(self.decide(), STALE)
        self.prompt.assert_not_called()

    def test_profile_switch_after_landing_read_rejects_sample(self):
        self.start()
        self._switch_during_file_check(3)
        self.assertEqual(self.decide(), ('resume', 2400))
        self.sample(2400)
        self.assertFalse(self.menu.observe_provider_landing(self.handle, 1))
        self.menu._resume_account = 'profile_A'
        self.assertFalse(self.menu.observe_provider_landing(self.handle, 2))
