"""A manual scrub without a separate seek callback still interrupts Resume."""
from dataclasses import replace
from unittest import TestCase

import test_native_adapter_resume as resume
from tools.native_playback import EventResult


class ManualSeekTests(TestCase):
    def setUp(self):
        self.case = resume.AdapterResumeTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.adapter = self.case.adapter
        self.tags = self.case.start()

    def measure(self, seconds):
        self.case.position.return_value = seconds
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.ACCEPTED)

    def test_unmeasured_scrub_cannot_offer_old_position_on_replay(self):
        self.measure(30)
        self.case.position.return_value = None
        self.assertEqual(self.adapter.sample(origins=self.tags, seek=True), EventResult.INVALID)
        self.case.stop(self.tags)
        self.assertIsNone(self.adapter.session.current.stopped_bookmark())
        self.case.read.return_value = replace(self.case.read.return_value, trakt=None)
        self.assertEqual(self.case.decide(self.case.start()), ('empty', None))
        self.case.prompt.assert_not_called()

    def test_failed_scrub_cannot_confirm_resume_even_if_next_position_matches(self):
        self.assertEqual(self.case.decide(self.tags), ('resume', 25))
        self.case.position.return_value = None
        self.assertEqual(self.adapter.sample(origins=self.tags, seek=True, at_ns=11), EventResult.INVALID)
        self.case.position.return_value = 25
        self.assertFalse(self.adapter.observe_landing(12, origins=self.tags))
        self.case.position.assert_called_once()
        self.measure(41)
        self.case.stop(self.tags)
        self.assertEqual(self.adapter.session.current.stopped_bookmark()['position'], 41)

    def test_scrub_during_position_read_rejects_both_nested_poll_and_interrupted_pair(self):
        self.measure(30)
        nested = []

        def scrub():
            nested.append(self.adapter.sample(origins=self.tags, seek=True))
            return 31

        self.case.position.side_effect = scrub
        self.assertEqual(self.adapter.sample(origins=self.tags), EventResult.STALE)
        self.assertEqual(nested, [EventResult.BUSY])
        self.case.stop(self.tags)
        self.assertIsNone(self.adapter.session.current.stopped_bookmark())

    def test_explicit_hint_cannot_acknowledge_a_queued_seek_on_its_behalf(self):
        deliver = self.adapter.capture('onPlayBackSeek', origins=self.tags)
        self.assertEqual(self.adapter.sample(origins=self.tags, seek=True), EventResult.STALE)
        self.case.position.assert_not_called()
        self.assertEqual(deliver(), EventResult.ACCEPTED)
        self.measure(62)
        self.case.stop(self.tags)
        self.assertEqual(self.adapter.session.current.stopped_bookmark()['position'], 62)
