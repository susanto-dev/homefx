"""Only an ended, reconciled episode can lead to a single explicit offer."""
import unittest
from unittest.mock import Mock

from test_native_playback import EPISODE, FIXTURE, MOVIE, RecordingPlayer

from tools.native_next import next_identity
from tools.native_playback import EventResult, LocalSelection, PlaybackResult

NEXT = dict(EPISODE, season=3, episode=1)


def evidence():
    return {'completed': dict(EPISODE), 'generation': 4, 'next': dict(NEXT), 'aired': True, 'watched': False}


class SuccessorTests(unittest.TestCase):
    def test_successor_is_explicit_and_detached(self):
        for following in (NEXT, dict(EPISODE, episode=4)):
            pair = evidence()
            pair['next'] = dict(following)
            result = next_identity(EPISODE, pair, 4)
            pair['next'].clear()
            self.assertEqual(result, following)

    def test_missing_or_uncertain_reconciliation_is_insufficient(self):
        pair = evidence()
        for field in pair:
            incomplete = pair.copy()
            del incomplete[field]
            with self.subTest(missing=field):
                self.assertIsNone(next_identity(EPISODE, incomplete, 4))
        for field, values in (('generation', [3, 4.0]), ('aired', [False, None, 1]),
                              ('watched', [True, None, 0]), ('completed', [True, MOVIE, NEXT])):
            for value in values:
                with self.subTest(field=field, value=value):
                    self.assertIsNone(next_identity(EPISODE, dict(pair, **{field: value}), 4))

    def test_reject_movie_special_repeat_backwards_or_other_show(self):
        for current in (MOVIE, dict(EPISODE, season=0)):
            self.assertIsNone(next_identity(current, dict(evidence(), completed=current), 4))
        for following in (MOVIE, EPISODE, dict(EPISODE, episode=1), dict(NEXT, season=0),
                          dict(NEXT, show_trakt_id=22), dict(NEXT, episode=True)):
            with self.subTest(following=following):
                self.assertIsNone(next_identity(EPISODE, dict(evidence(), next=following), 4))


class NextOfferTests(unittest.TestCase):
    def started(self):
        self.generation, self.cancelled = 4, False
        self.player = RecordingPlayer()
        source = {'identity': EPISODE, 'authorized': True, 'fixture': FIXTURE}
        selection = LocalSelection(self.player, 8, 4, lambda: self.cancelled, lambda: self.generation,
                                   confirmed=EPISODE, candidates=[source])
        self.assertEqual(selection.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.ACCEPTED)
        return selection

    def test_full_progress_stop_and_error_never_offer(self):
        prompt = Mock(return_value=True)
        for terminal in ('stopped', 'error'):
            selection = self.started()
            self.assertEqual(selection.observe(8, 4, 2, 'sample', 120, 120), EventResult.ACCEPTED)
            self.assertIsNone(selection.offer_next(evidence(), prompt))
            self.assertEqual(selection.observe(8, 4, 3, terminal), EventResult.ACCEPTED)
            self.assertIsNone(selection.offer_next(evidence(), prompt))
        prompt.assert_not_called()

    def test_ended_requires_reconciliation_and_current_generation(self):
        prompt = Mock(return_value=True)
        for pair in (None, dict(evidence(), generation=3), dict(evidence(), watched=None)):
            selection = self.started()
            self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)
            self.assertIsNone(selection.offer_next(pair, prompt))
        prompt.assert_not_called()

    def test_acceptance_returns_only_metadata_and_blocks_prompt_reentry(self):
        selection = self.started()
        self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)
        nested = Mock(return_value=True)

        def accept(identity):
            self.assertEqual(identity, NEXT)
            identity.clear()
            self.assertIsNone(selection.offer_next(evidence(), nested))
            return True

        self.assertEqual(selection.offer_next(evidence(), accept), NEXT)
        self.assertIsNone(selection.offer_next(evidence(), nested))
        nested.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE])
        self.assertIsNone(selection.snapshot().watched)

    def test_recheck_cannot_reenter_and_returns_detached_choice(self):
        selection = self.started()
        self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)
        fresh, nested, results = evidence(), Mock(return_value=True), []

        def reread():
            results.append(selection.offer_next(evidence(), nested))
            return fresh

        result = selection.offer_next(evidence(), lambda _: True, recheck=reread)
        fresh['next'].clear()
        self.assertEqual(result, NEXT)
        self.assertEqual(results, [None])
        nested.assert_not_called()

    def test_changed_or_unavailable_evidence_consumes_approval_without_fallback(self):
        for change in ('watched', 'next', 'unavailable'):
            with self.subTest(change=change):
                selection = self.started()
                self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)
                pair = evidence()

                def approve(_, field=change, current=pair):
                    if field == 'watched':
                        current['watched'] = True
                    elif field == 'next':
                        current['next']['episode'] += 1
                    return True

                reread = Mock(return_value=pair, side_effect=TimeoutError if change == 'unavailable' else None)
                self.assertIsNone(selection.offer_next(pair, approve, recheck=reread))
                reread.assert_called_once_with()
                self.assertIsNone(selection.offer_next(evidence(), lambda _: True))

    def test_account_change_during_recheck_discards_matching_successor(self):
        selection = self.started()
        self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)

        def replace():
            self.generation += 1
            return evidence()

        self.assertIsNone(selection.offer_next(evidence(), lambda _: True, recheck=replace))
        self.assertEqual(self.generation, 5)

    def test_cancellation_or_account_change_after_end_suppresses_prompt(self):
        prompt = Mock(return_value=True)
        for field, value in (('cancelled', True), ('generation', 5)):
            with self.subTest(field=field):
                selection = self.started()
                self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)
                setattr(self, field, value)
                self.assertIsNone(selection.offer_next(evidence(), prompt))
        prompt.assert_not_called()

    def test_cancellation_or_decline_consumes_the_offer(self):
        for cancel, response in ((True, True), (False, False), (False, 1)):
            with self.subTest(cancel=cancel, response=response):
                selection = self.started()
                self.assertEqual(selection.observe(8, 4, 2, 'ended'), EventResult.ACCEPTED)

                def decide(_, stopped=cancel, answer=response):
                    self.cancelled = stopped
                    return answer

                prompt = Mock(side_effect=decide)
                reread = Mock(return_value=evidence())
                self.assertIsNone(selection.offer_next(evidence(), prompt, recheck=reread))
                self.assertIsNone(selection.offer_next(evidence(), prompt))
                prompt.assert_called_once_with(NEXT)
                reread.assert_not_called()
                self.assertEqual(self.player.items, [FIXTURE])
