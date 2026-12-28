"""A synthetic bookmark may prompt one explicit seek on the selected file."""
import unittest
from unittest.mock import Mock

from test_native_playback import EPISODE, FIXTURE, MOVIE, RecordingPlayer
from test_native_selection import SECOND, source

from tools.native_playback import EventResult, LocalSelection, PlaybackResult
from tools.native_resume import ResumeTransfer


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.generation, self.cancelled = 4, False
        self.bookmark = {'identity': EPISODE, 'generation': 4, 'fixture': FIXTURE, 'position': 42, 'duration': 120}
        self.seeks = []

    def selection(self, start=True, owner=None, attempt=1):
        selected = LocalSelection(RecordingPlayer(), attempt, 4, lambda: self.cancelled, owner or (lambda: self.generation),
                                  confirmed=EPISODE, candidates=[source(FIXTURE, EPISODE), source(SECOND, EPISODE)])
        self.assertEqual(selected.choose(lambda _: 0), PlaybackResult.ACCEPTED)
        if start:
            self.assertEqual(selected.observe(attempt, 4, 1, 'av_started'), EventResult.ACCEPTED)
        return selected

    def test_wait_for_start_then_seek_once_without_inventing_progress(self):
        selected = self.selection(start=False)
        prompt = Mock(return_value=True)
        self.assertFalse(selected.offer_resume(self.bookmark, prompt, self.seeks.append))
        self.assertEqual(selected.observe(1, 4, 1, 'av_started'), EventResult.ACCEPTED)
        self.assertTrue(selected.offer_resume(self.bookmark, prompt, self.seeks.append))
        self.assertFalse(selected.offer_resume(self.bookmark, prompt, self.seeks.append))
        prompt.assert_called_once_with(42)
        self.assertEqual(self.seeks, [42])
        self.assertIsNone(selected.snapshot().position)

    def test_unrelated_or_invalid_bookmarks_never_prompt(self):
        prompt = Mock(return_value=True)
        for change in ({'identity': MOVIE}, {'identity': dict(EPISODE, season=1)}, {'generation': 3},
                       {'fixture': SECOND}, {'position': True}, {'position': 0}, {'position': 120},
                       {'position': float('nan')}, {'duration': None}, {'duration': float('inf')}):
            with self.subTest(change=change):
                self.assertFalse(self.selection().offer_resume(dict(self.bookmark, **change), prompt, self.seeks.append))
        prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_no_replay_on_decline_malformed_response_or_uncertain_seek(self):
        for answer in (False, None, 1, RuntimeError(), True):
            with self.subTest(answer=answer):
                selected = self.selection()
                prompt, seek = Mock(side_effect=[answer]), Mock(side_effect=TimeoutError())
                self.assertFalse(selected.offer_resume(self.bookmark, prompt, seek))
                self.assertFalse(selected.offer_resume(self.bookmark, prompt, seek))
                prompt.assert_called_once_with(42)
                self.assertEqual(seek.call_count, int(answer is True))

    def test_player_activity_or_owner_change_during_dialog_blocks_seek(self):
        for change in ('sample', 'pause_resume', 'stopped', 'cancel', 'switch'):
            with self.subTest(change=change):
                self.generation, self.cancelled = 4, False
                selected = self.selection()

                def confirm(_, action=change, player=selected):
                    if action == 'cancel':
                        self.cancelled = True
                    elif action == 'switch':
                        self.generation += 1
                    elif action == 'sample':
                        player.observe(1, 4, 2, 'sample', 30, 120)
                    elif action == 'pause_resume':
                        player.observe(1, 4, 2, 'paused')
                        player.observe(1, 4, 3, 'resumed')
                    else:
                        player.observe(1, 4, 2, 'stopped')
                    return True

                self.assertFalse(selected.offer_resume(self.bookmark, confirm, self.seeks.append))
        self.assertEqual(self.seeks, [])

    def test_guard_probe_cannot_open_a_nested_prompt(self):
        nested, other = [], Mock(return_value=True)

        def owner():
            if probing:
                nested.append(selected.offer_resume(self.bookmark, other, self.seeks.append))
            return self.generation

        probing = False
        selected = self.selection(owner=owner)
        probing = True
        self.assertTrue(selected.offer_resume(self.bookmark, lambda _: True, self.seeks.append))
        self.assertTrue(nested)
        self.assertFalse(any(nested))
        other.assert_not_called()
        self.assertEqual(self.seeks, [42])

    def test_source_probe_cannot_reenter_destination_with_older_progress(self):
        current = self.selection(attempt=2)
        nested, stale_prompt = [], Mock(return_value=True)
        armed = False

        def owner():
            if armed and not nested:
                nested.append(current.offer_resume(self.bookmark, stale_prompt, self.seeks.append))
            return self.generation

        previous = self.selection(owner=owner)
        self.assertEqual(previous.observe(1, 4, 2, 'sample', 80, 120), EventResult.ACCEPTED)
        self.assertEqual(previous.observe(1, 4, 3, 'stopped'), EventResult.ACCEPTED)
        armed = True
        prompt = Mock(return_value=True)
        accepted = ResumeTransfer(previous).offer(current, prompt, self.seeks.append)
        self.assertEqual(nested, [False])
        self.assertTrue(accepted)
        stale_prompt.assert_not_called()
        prompt.assert_called_once_with(80)
        self.assertEqual(self.seeks, [80])

    def test_transfer_never_prompts_if_ownership_changes_while_checking_replay(self):
        previous = self.selection()
        previous.observe(1, 4, 2, 'sample', 80, 120)
        previous.observe(1, 4, 3, 'stopped')
        armed = False

        def owner():
            # The replay still owns its file, but the stopped source was replaced.
            if armed:
                self.generation = 5
            return 4

        current = self.selection(attempt=2, owner=owner)
        armed = True
        prompt = Mock(return_value=True)
        self.assertFalse(ResumeTransfer(previous).offer(current, prompt, self.seeks.append))
        prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_transfer_skips_prompt_if_source_recheck_observes_replay_progress(self):
        checking_replay = False

        def source_owner():
            if checking_replay:
                current.observe(2, 4, 2, 'sample', 7, 120)
            return 4

        previous = self.selection(owner=source_owner)
        previous.observe(1, 4, 2, 'sample', 80, 120)
        previous.observe(1, 4, 3, 'stopped')
        armed = False

        def replay_owner():
            nonlocal checking_replay
            checking_replay = armed
            return 4

        current = self.selection(attempt=2, owner=replay_owner)
        armed = True
        prompt = Mock(return_value=True)
        self.assertFalse(ResumeTransfer(previous).offer(current, prompt, self.seeks.append))
        self.assertEqual(current.snapshot().position, 7)
        prompt.assert_not_called()
        self.assertEqual(self.seeks, [])

    def test_end_during_dialog_cannot_nest_next_or_resume(self):
        selected = self.selection()
        candidate = {'generation': 4, 'completed': EPISODE, 'next': dict(EPISODE, episode=4),
                     'aired': True, 'watched': False}
        nested, other_prompt = [], Mock(return_value=True)

        def confirm(_):
            nested.append(selected.offer_resume(self.bookmark, other_prompt, self.seeks.append))
            nested.append(selected.observe(1, 4, 2, 'ended'))
            nested.append(selected.offer_next(candidate, other_prompt))
            return True

        self.assertFalse(selected.offer_resume(self.bookmark, confirm, self.seeks.append))
        self.assertEqual(nested, [False, EventResult.ACCEPTED, None])
        other_prompt.assert_not_called()
        self.assertEqual(self.seeks, [])
        self.assertEqual(selected.offer_next(candidate, other_prompt), candidate['next'])

    def test_seek_rejects_a_nested_sample_but_allows_terminal_events(self):
        for event in ('stopped', 'error'):
            with self.subTest(event=event):
                selected = self.selection()
                results = []

                def seek(_):
                    results.append(selected.observe(1, 4, 2, 'sample', 2, 120))
                    results.append(selected.observe(1, 4, 3, event))

                selected.offer_resume(self.bookmark, lambda _: True, seek)
                self.assertEqual(results, [EventResult.STALE, EventResult.ACCEPTED])
                self.assertEqual(selected.snapshot().state, event)
                self.assertIsNone(selected.stopped_bookmark())
