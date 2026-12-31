"""A replace-only pair remains tied to its tagged end through the final recorder probe."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_native_adapter as adapter
from test_native_next import NEXT
from test_native_playback import EPISODE
from test_native_selection import source
from test_native_series import row
from test_native_series_offer import rows
from tools.native_playback import EventResult, PlaybackResult
from tools.native_series import NextSeries, trakt_views


class TaggedNextSeriesTests(TestCase):
    def start(self, *, end=True):
        self.case = case = adapter.AdapterJourneyTests()
        case.setUp()
        self.session = session = case.adapter.session
        self.candidates = [source(f'/homefx-rehearsal/private_{n}.mkv', NEXT) for n in range(20)]
        self.assertEqual(session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0), PlaybackResult.ACCEPTED)
        self.previous = session.current
        self.tag = case.record.call_args.args[1]
        self.assertEqual(case.adapter.capture('onAVStarted', origins=(self.tag,))(), EventResult.ACCEPTED)
        self.index = NextSeries(self.previous, NEXT)
        if end:
            self.assertEqual(case.adapter.capture('onPlayBackEnded', origins=(self.tag,))(), EventResult.ACCEPTED)
        self.prompt = Mock(return_value=True)

    def approve(self, **options):
        return self.session.offer_from_series(self.previous, NEXT, self.index, self.prompt, **options)

    def choose(self, picker):
        return self.session.choose_next(self.previous, self.candidates, picker, compact=True)

    def test_tagged_end_to_last_of_twenty_sources_keeps_four_reads_but_validates_once(self):
        large = rows() + [row(dict(EPISODE, season=1, episode=n), True, 100 + n) for n in range(1, 4999)]
        self.assertEqual(len(large), 5000)
        for indexed in (False, True):
            with self.subTest(indexed=indexed):
                self.start()
                reader = Mock(return_value=large)
                with patch.object(trakt_views, 'show_progress', wraps=trakt_views.show_progress) as validate:
                    if indexed:
                        self.assertTrue(self.index.publish(large))
                        reader.side_effect = self.index
                    self.assertTrue(self.session.offer_from_series(self.previous, NEXT, reader, self.prompt))
                    self.prompt.assert_called_once_with(NEXT)
                    self.case.record.assert_called_once()
                    self.assertEqual(self.choose(Mock(side_effect=[1, 9])), PlaybackResult.ACCEPTED)
                self.assertEqual(reader.call_count, 4)
                self.assertEqual(validate.call_count, 1 if indexed else 4)
                fixture, tag = self.case.record.call_args.args
                self.assertEqual(fixture, self.candidates[-1]['fixture'])
                self.case.file.return_value = fixture
                self.assertEqual(self.case.adapter.capture('onAVStarted', origins=(self.tag,))(), EventResult.TERMINAL)
                self.assertEqual(self.case.adapter.capture('onAVStarted', origins=(tag,))(), EventResult.ACCEPTED)

    def test_playing_or_stopped_cannot_publish_and_foreign_end_cannot_approve(self):
        self.start(end=False)
        self.assertFalse(self.index.publish(rows()))
        self.assertEqual(self.case.adapter.capture('onPlayBackStopped', origins=(self.tag,))(), EventResult.ACCEPTED)
        self.assertFalse(self.index.publish(rows()))
        self.start()
        self.assertTrue(self.index.publish(rows()))
        other, keep_alive = self.index, self.case
        self.start()
        self.assertIsNotNone(keep_alive.adapter.session.current)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, other, self.prompt))
        self.prompt.assert_not_called()

    def test_captured_old_revision_or_different_proposal_cannot_prompt(self):
        for stale in (False, True):
            with self.subTest(stale=stale):
                self.start()
                self.assertTrue(self.index.publish(rows()))
                read = Mock(return_value=self.index(EPISODE['show_trakt_id']))
                if stale:
                    self.assertTrue(self.index.publish(rows()))
                proposal = NEXT if stale else dict(NEXT, episode=2)
                self.assertFalse(self.session.offer_from_series(self.previous, proposal, read, self.prompt))
                read.assert_called_once_with(EPISODE['show_trakt_id'])
                self.prompt.assert_not_called()

    def test_range_correction_or_withdrawal_blocks_the_second_prompt(self):
        for change in ('invalid', 'withdraw', 'replace'):
            with self.subTest(change=change):
                self.start()
                self.assertTrue(self.index.publish(rows()))
                self.assertTrue(self.approve())
                refreshed = []

                def correct(_):
                    if change == 'withdraw':
                        self.index.withdraw()
                    else:
                        fresh = rows()
                        if change == 'invalid':
                            fresh.append(row(dict(EPISODE, episode=1), False, 33))
                        refreshed.append(self.index.publish(fresh))
                    return 1

                picker = Mock(side_effect=correct)
                self.assertEqual(self.choose(picker), PlaybackResult.CANCELLED)
                picker.assert_called_once()
                if change != 'withdraw':
                    self.assertEqual(refreshed, [change == 'replace'])
                self.case.record.assert_called_once()

    def test_dispatch_policy_withdrawal_after_last_read_blocks_file(self):
        self.start()
        self.assertTrue(self.index.publish(rows()))

        def withdraw():
            self.index.withdraw()
            return True

        policy = Mock(side_effect=withdraw)
        self.assertTrue(self.approve(dispatch_policy=policy))
        self.assertEqual(self.choose(Mock(side_effect=[1, 9])), PlaybackResult.CANCELLED)
        policy.assert_called_once()
        self.case.record.assert_called_once()
