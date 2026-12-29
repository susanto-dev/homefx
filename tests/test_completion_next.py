"""From a recorded episode through a simulated stop response to explicit Next."""
import unittest
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from test_native_series_offer import rows
from tools.completion_next import review_and_offer
from tools.completion_review import CompletionReview
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class CompletionNextTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.generation = Mock(return_value=4)
        self.session = RecordingSession(self.player, 4, lambda: False, self.generation,
                                        playing_file=lambda: FIXTURE)
        self.exclusive = Mock(return_value=True)
        self.unchanged = Mock(return_value=True)
        self.played = Mock(return_value=True)
        self.reply = Mock(return_value='scrobble')
        self.review = CompletionReview(self.session, exclusive=self.exclusive, unmodified=self.unchanged,
                                       played_through=self.played, outcome=self.reply)
        self.read = Mock(return_value=rows())
        self.prompt = Mock(return_value=True)

    def report(self):
        return review_and_offer(self.review, self.episode, NEXT, self.read, self.prompt)

    def finish(self, event='onPlayBackEnded'):
        self.assertEqual(self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        self.episode = self.session.current
        callbacks = self.session.callbacks
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.report(), ('recorded', False))
        self.assertEqual(callbacks.sample(80, 100)(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.callback(event)(), EventResult.ACCEPTED)

    def pick(self, picker=lambda _: 0):
        return self.session.choose_next(self.episode, [source(SECOND, NEXT)], picker)

    def test_only_one_offer_then_separate_choice_with_three_fresh_reads(self):
        self.finish()
        nested = []

        def accept(identity):
            nested.append(self.report())
            return True

        self.prompt.side_effect = accept
        self.assertEqual(self.report(), ('watched', True))
        self.assertEqual(nested, [('duplicate', False)])
        self.assertEqual(self.report(), ('duplicate', False))
        self.prompt.assert_called_once_with(NEXT)
        self.reply.assert_called_once()
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(self.player.items, [FIXTURE])
        self.assertEqual(self.pick(), PlaybackResult.ACCEPTED)
        self.assertEqual(self.read.call_count, 3)
        self.assertEqual(self.player.items, [FIXTURE, SECOND])

    def test_same_position_never_implies_completion_or_an_offer(self):
        for event, played, reply, expected in (
                ('onPlayBackEnded', True, 'pause', 'resume'),
                ('onPlayBackEnded', True, None, 'pending'),
                ('onPlayBackEnded', False, 'scrobble', 'unverified'),
                ('onPlayBackStopped', True, 'scrobble', 'watched'),
                ('onPlayBackError', True, 'scrobble', 'ignored')):
            with self.subTest(event=event, reply=reply):
                self.finish(event)
                self.played.return_value = played
                self.reply.return_value = reply
                self.assertEqual(self.report(), (expected, False))
                self.assertEqual(self.pick(), PlaybackResult.ALREADY_ATTEMPTED)
        self.read.assert_not_called()
        self.prompt.assert_not_called()

    def test_series_must_independently_confirm_completion(self):
        self.finish()
        self.read.return_value[0].update(watched=False, aired_unwatched=True)
        self.assertEqual(self.report(), ('watched', False))
        self.read.return_value = rows()
        self.assertEqual(self.report(), ('duplicate', False))
        self.prompt.assert_not_called()

    def test_correction_during_read_vetoes_even_still_watched_rows(self):
        self.finish()

        def corrected(show):
            self.unchanged.return_value = False
            return rows()

        self.read.side_effect = corrected
        self.assertEqual(self.report(), ('watched', False))
        self.prompt.assert_not_called()

    def test_correction_during_prompt_blocks_approval(self):
        self.finish()
        self.prompt.side_effect = lambda _: setattr(self.unchanged, 'return_value', False) or True
        self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(self.pick(), PlaybackResult.ALREADY_ATTEMPTED)
        self.read.assert_called_once()

    def test_approval_cannot_survive_loss_of_reporting_ownership_during_picker(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        self.assertEqual(self.pick(lambda _: setattr(self.exclusive, 'return_value', False) or 0),
                         PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_correction_during_last_read_consumes_source_approval(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))

        def corrected(show):
            self.unchanged.return_value = False
            return rows()

        self.read.side_effect = corrected
        self.assertEqual(self.pick(), PlaybackResult.CANCELLED)
        self.assertEqual(self.pick(), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_owner_probe_after_last_series_read_can_invalidate_completion(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))

        def generation():
            if self.read.call_count >= 3:
                self.unchanged.return_value = False
            return 4

        self.generation.side_effect = generation
        self.assertEqual(self.pick(), PlaybackResult.CANCELLED)
        self.assertEqual(self.read.call_count, 3)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_correction_in_owner_probe_after_approval_read_cannot_publish_next(self):
        self.finish()

        def generation():
            if self.read.call_count == 2:
                self.unchanged.return_value = False
            return 4

        self.generation.side_effect = generation
        self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(self.pick(self.fail), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_correction_after_episode_guard_vetoes_publication_without_another_read(self):
        self.finish()
        offer = self.episode._offer_next

        def correct(*args, **kwargs):
            approved = offer(*args, **kwargs)
            self.assertEqual(approved, NEXT)
            self.unchanged.return_value = False
            return approved

        self.episode._offer_next = correct
        self.assertEqual(self.report(), ('watched', False))
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(self.pick(self.fail), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_loss_of_reporting_ownership_before_choice_never_opens_source_picker(self):
        self.finish()
        self.assertEqual(self.report(), ('watched', True))
        self.exclusive.return_value = False
        picker = Mock(return_value=0)
        self.assertEqual(self.pick(picker), PlaybackResult.CANCELLED)
        picker.assert_not_called()
        self.assertEqual(self.read.call_count, 2)
        self.exclusive.return_value = True
        self.assertEqual(self.pick(picker), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])
