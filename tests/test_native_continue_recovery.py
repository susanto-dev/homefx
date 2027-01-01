"""A recorder probe can invalidate an independently owned Continue feed."""
from unittest import TestCase
from unittest.mock import Mock

from test_continue_widget_library import FeedSession
from test_native_playback import FIXTURE
from test_native_selection import source
from test_resume_prompt import NOW
from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_library import Library
from tools.native_adapter import RecordingAdapter
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult, PlaybackResult
from tools.resume_choice import Activity
from tools.resume_prompt import ResumeView


class ContinueRecoveryTests(WidgetDirectoryFixture, TestCase):
    def start(self, disconnect=None):
        feed = self.feed = FeedSession()
        feed.generation = 4
        library = Library(feed, preferences=self.preferences)
        ref = library.widget_continue_sources()['items'][0]['ref']
        row = ContinueOrigin(ref, library.widget_continue(ref), 1)
        feed.calls.clear()
        record = Mock(return_value=None)
        self.probes = 0
        self.stages = {}

        def playing_file():
            self.probes += 1
            if self.probes == disconnect:
                feed.disconnect()
            return FIXTURE

        def mark(stage, answer):
            def observe(*_):
                self.stages.setdefault(stage, self.probes)
                return answer
            return observe

        self.adapter = RecordingAdapter(4, lambda: False, lambda: 4, record=record, playing_file=playing_file,
                                        position=lambda: 25, duration=lambda: 100, resume_account=feed.account,
                                        record_visibility=mark('setter', None))
        self.assertEqual(self.adapter.session.choose(row.identity, [source(identity=row.identity)],
                                                     lambda _: 0, origin=row), PlaybackResult.ACCEPTED)
        self.tags = (record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=self.tags)(), EventResult.ACCEPTED)
        remote = Activity(feed.account, 4, row.identity, 'cut', 100, NOW, 25, True)
        self.read = mark('read', ResumeView(feed.account, FIXTURE, 'cut', 100, None, remote))
        self.prompt = mark('prompt', 0)

    def decide(self):
        return self.adapter.resume(origins=self.tags, started_ns=0, as_of=NOW, read=self.read, prompt=self.prompt)

    def land(self):
        return self.adapter.observe_landing(1, origins=self.tags)

    def show(self):
        return self.adapter.set_subtitle_visibility(True, requested=True, origins=self.tags)

    def test_disconnect_on_final_file_probe_withdraws_resume_at_each_boundary(self):
        self.start()
        self.assertEqual(self.decide(), ('resume', 25))
        boundaries = dict(self.stages, decision=self.probes)
        self.assertTrue(self.land())
        boundaries['landing'] = self.probes
        self.assertEqual(self.feed.calls, [])

        for stage, tick in boundaries.items():
            with self.subTest(stage=stage):
                self.start(tick)
                if stage == 'landing':
                    self.assertEqual(self.decide(), ('resume', 25))
                    self.assertFalse(self.land())
                else:
                    decision = self.decide()
                    if stage in ('read', 'prompt'):
                        self.assertNotIn(stage, self.stages)
                    self.assertEqual(decision, ('stale', None))
                self.assertFalse(self.feed.connected)
                self.assertFalse(self.land())
                self.assertEqual(self.feed.calls, [])

    def test_disconnect_before_visibility_change_prevents_recording(self):
        self.start()
        self.assertEqual(self.show(), 'recorded')
        self.start(self.stages['setter'])
        self.assertEqual(self.show(), 'stale')
        self.assertNotIn('setter', self.stages)
        self.assertFalse(self.feed.connected)
        self.assertEqual(self.feed.calls, [])
        self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=self.tags)(), EventResult.ACCEPTED)
