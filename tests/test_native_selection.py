"""Explicit source choice with fabricated identities and no media access."""
import unittest
from unittest.mock import Mock

from test_native_playback import EPISODE, FIXTURE, MOVIE, RecordingPlayer
from tools.native_playback import EventResult, LocalSelection, PlaybackResult

SECOND = '/homefx-rehearsal/private_clip.mp4'


def source(path=FIXTURE, identity=MOVIE):
    return {'identity': dict(identity), 'fixture': path, 'authorized': True}


class LocalSelectionTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.cancelled, self.generation, self.now = False, 4, 10

    def selection(self, candidates, confirmed=MOVIE):
        return LocalSelection(self.player, 8, 4, lambda: self.cancelled, lambda: self.generation,
                              confirmed=confirmed, candidates=candidates, clock=lambda: self.now)

    def test_picker_cannot_transfer_approval_to_a_different_player(self):
        selection = self.selection([source()])
        replacement = RecordingPlayer()

        def swap(_):
            selection._player = replacement
            return 0

        self.assertEqual(selection.choose(swap), PlaybackResult.CANCELLED)
        self.assertEqual(selection.choose(lambda _: 0), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [])
        self.assertEqual(replacement.items, [])

    def test_same_player_cannot_redirect_play_during_choice_or_setup(self):
        for stage in ('picker', 'series', 'policy'):
            with self.subTest(stage=stage):
                self.player = RecordingPlayer()
                selection = self.selection([source()])
                replacement = RecordingPlayer()

                def check(point):
                    if stage == point:
                        self.player.play = replacement.play
                    return True

                result = selection.choose(lambda _: 0 if check('picker') else -1,
                                          recheck_series=lambda: check('series'),
                                          local_policy=lambda: check('policy'))
                self.assertEqual(result, PlaybackResult.CANCELLED)
                self.assertEqual(self.player.items, [])
                self.assertEqual(replacement.items, [])

    def test_reader_change_at_final_policy_check_vetoes_local_dispatch(self):
        selection = self.selection([source()])

        def policy():
            selection._playing_file = lambda: FIXTURE
            return True

        self.assertEqual(selection.choose(lambda _: 0, local_policy=policy), PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [])

    def test_picker_sees_only_ordinal_and_container_and_uses_snapshot_order(self):
        candidates = [source(), source(SECOND)]
        selection = self.selection(candidates)
        candidates[1]['fixture'] = FIXTURE
        candidates.clear()
        picker = Mock(return_value=1)
        self.assertEqual(selection.choose(picker), PlaybackResult.ACCEPTED)
        picker.assert_called_once_with(('Source 1 (MKV)', 'Source 2 (MP4)'))
        self.assertEqual(self.player.items, [SECOND])

    def test_reject_entire_batch_for_invalid_or_unconfirmed_candidate(self):
        for bad in (None, source(), source('https://example.invalid/movie.mp4'),
                    source(identity=dict(MOVIE, trakt_id=True)), source(identity=EPISODE),
                    dict(source(SECOND), authorized=False), dict(source(SECOND), authorized=1),
                    dict(source(SECOND), label='private')):
            with self.subTest(candidate=bad), self.assertRaises(ValueError):
                self.selection([source(), bad])
        for field in ('show_trakt_id', 'season', 'episode'):
            changed = dict(EPISODE, **{field: EPISODE[field] + 1})
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.selection([source(identity=changed)], EPISODE)
        self.assertEqual(self.player.items, [])

    def test_source_bounds_and_empty_result(self):
        picker = Mock(return_value=19)
        self.assertEqual(self.selection([]).choose(picker), PlaybackResult.SOURCE_MISSING)
        picker.assert_not_called()
        choices = [source(f'/homefx-rehearsal/{i}.mkv') for i in range(21)]
        with self.assertRaisesRegex(ValueError, '^invalid_candidate_list$'):
            self.selection(choices)
        self.assertEqual(self.selection(choices[:20]).choose(picker), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [choices[19]['fixture']])

    def test_single_candidate_still_requires_explicit_valid_choice(self):
        for choice, expected in ((-1, PlaybackResult.CANCELLED), (-2, PlaybackResult.INVALID_INPUT),
                                 (1, PlaybackResult.INVALID_INPUT), (False, PlaybackResult.INVALID_INPUT),
                                 (None, PlaybackResult.INVALID_INPUT)):
            with self.subTest(choice=choice):
                selection = self.selection([source()])
                picker = Mock(return_value=choice)
                self.assertEqual(selection.choose(picker), expected)
                self.assertEqual(selection.choose(picker), PlaybackResult.ALREADY_ATTEMPTED)
                picker.assert_called_once_with(('Source 1 (MKV)',))
                self.assertIsNone(selection.snapshot())
        self.assertEqual(self.player.items, [])

    def test_account_replacement_or_cancellation_blocks_choice_and_dispatch(self):
        for attr, changed, expected in (('cancelled', True, PlaybackResult.CANCELLED),
                                        ('generation', 5, PlaybackResult.SESSION_CHANGED)):
            for before in (True, False):
                with self.subTest(attr=attr, before=before):
                    self.cancelled, self.generation = False, 4
                    selection = self.selection([source()])
                    if before:
                        setattr(self, attr, changed)

                    def change_during_picker(_, key=attr, value=changed):
                        setattr(self, key, value)
                        return 0

                    picker = Mock(side_effect=change_during_picker)
                    self.assertEqual(selection.choose(picker), expected)
                    self.assertEqual(picker.call_count, 0 if before else 1)
                    self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.STALE)
        self.assertEqual(self.player.items, [])

    def test_picker_reentry_and_failure_cannot_fall_back(self):
        selection = self.selection([source(), source(SECOND)])
        during = []

        def fail(_):
            during.append(selection.choose(lambda _: 1))
            raise RuntimeError('private detail')

        self.assertEqual(selection.choose(fail), PlaybackResult.STATE_UNAVAILABLE)
        self.assertEqual(during, [PlaybackResult.ALREADY_ATTEMPTED])
        self.assertEqual(selection.choose(lambda _: 0), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [])
