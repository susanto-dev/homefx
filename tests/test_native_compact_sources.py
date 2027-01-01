"""Range choices never dispatch a local file or approve a successor."""
from unittest import TestCase
from unittest.mock import Mock

from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import source
from test_native_series_offer import rows

from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class CompactSourceTests(TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.generation = 4
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: self.generation)
        self.candidates = [source(f'/homefx-rehearsal/private_{n}.mkv', NEXT) for n in range(20)]
        self.series = Mock(side_effect=lambda _: rows())

    def approve(self):
        self.assertEqual(self.session.choose(EPISODE, [source(identity=EPISODE)], lambda _: 0),
                         PlaybackResult.ACCEPTED)
        for event in ('onAVStarted', 'onPlayBackEnded'):
            self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)
        self.previous = self.session.current
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, self.series, lambda _: True))

    def choose_next(self, picker):
        return self.session.choose_next(self.previous, self.candidates, picker, compact=True)

    def test_choose_last_successor_source_after_range_and_recheck_series(self):
        self.approve()
        picker = Mock(side_effect=[1, 9])
        self.assertEqual(self.choose_next(picker), PlaybackResult.ACCEPTED)
        ranges, final = picker.call_args_list
        self.assertEqual(ranges.args, (('Sources 1–10', 'Sources 11–20'),))
        self.assertEqual(final.args, (tuple(f'Source {i} (MKV)' for i in range(11, 21)),))
        self.assertEqual(self.series.call_count, 4)
        self.assertEqual(self.player.items, [FIXTURE, self.candidates[-1]['fixture']])
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_flat_next_keeps_one_prompt_and_three_series_reads(self):
        self.approve()
        picker = Mock(return_value=19)
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, picker), PlaybackResult.ACCEPTED)
        picker.assert_called_once()
        self.assertEqual(len(picker.call_args.args[0]), 20)
        self.assertEqual(self.series.call_count, 3)

    def test_back_from_single_row_cancels_and_spends_the_offer(self):
        self.approve()
        del self.candidates[11:]
        picker = Mock(side_effect=[1, -1])
        self.assertEqual(self.choose_next(picker), PlaybackResult.CANCELLED)
        self.assertEqual(picker.call_args.args, (('Source 11 (MKV)',),))
        self.assertEqual(self.choose_next(self.fail), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_corrected_episode_between_prompts_cannot_show_sources(self):
        self.approve()
        self.series.side_effect = None
        self.series.return_value = []
        picker = Mock(return_value=0)
        self.assertEqual(self.choose_next(picker), PlaybackResult.CANCELLED)
        picker.assert_called_once()
        self.assertEqual(self.player.items, [FIXTURE])

    def test_owner_change_before_second_prompt_skips_series_read(self):
        self.approve()

        def switch(_):
            self.generation += 1
            return 1

        picker = Mock(side_effect=switch)
        self.assertEqual(self.choose_next(picker), PlaybackResult.SESSION_CHANGED)
        picker.assert_called_once()
        self.assertEqual(self.series.call_count, 2)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_hidden_grant_withdrawal_or_visible_reorder_blocks_file(self):
        for when in ('range', 'final'):
            with self.subTest(when=when):
                def change(labels, when=when):
                    if when == 'range':
                        self.candidates[-1]['authorized'] = False
                    elif len(labels) == 10:
                        self.candidates.reverse()
                    return 0

                self.candidates[-1]['authorized'] = True
                picker = Mock(side_effect=change)
                result = self.session.choose(NEXT, self.candidates, picker, compact=True)
                self.assertEqual(result, PlaybackResult.CANCELLED)
                self.assertEqual(picker.call_count, 1 if when == 'range' else 2)
                self.assertEqual(self.player.items, [])

    def test_bad_range_or_visible_index_never_maps_to_a_real_file(self):
        for answers in ([True], [2], [0, 10], [1, None], [1, False]):
            with self.subTest(answers=answers):
                picker = Mock(side_effect=answers)
                result = self.session.choose(NEXT, self.candidates, picker, compact=True)
                self.assertEqual(result, PlaybackResult.CANCELLED)
                self.assertEqual(picker.call_count, len(answers))
                self.assertEqual(self.player.items, [])


    def test_ten_local_choices_still_need_only_one_prompt(self):
        picker = Mock(return_value=9)
        result = self.session.choose(NEXT, self.candidates[:10], picker, compact=True)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        picker.assert_called_once()
        self.assertEqual(self.player.items, [self.candidates[9]['fixture']])

    def test_final_series_read_cannot_withdraw_an_alternative_and_keep_dispatch(self):
        self.approve()

        def revoke(_):
            if self.series.call_count == 4:
                self.candidates[0]['authorized'] = False
            return rows()

        self.series.side_effect = revoke
        self.assertEqual(self.choose_next(Mock(side_effect=[1, 9])), PlaybackResult.CANCELLED)
        self.assertEqual(self.series.call_count, 4)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_reverse_range_correction_uses_original_numbering(self):
        picker = Mock(side_effect=[1, ('range', 0), 9])
        result = self.session.choose(NEXT, self.candidates, picker, compact=True)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        self.assertEqual(picker.call_args.args[0][-1], 'Source 10 (MKV)')
        self.assertEqual(self.player.items, [self.candidates[9]['fixture']])

    def test_correction_requires_a_different_offered_range_and_a_final_index(self):
        for count, answers in ((10, [('range', 1)]), (20, [('range', 0)]), (20, [1, ('range', 1)]),
                               (20, [0, ('range', True)]), (20, [1, ('range', 2)]),
                               (20, [0, ('range', 1), ('range', 0)]), (11, [0, ('range', 1), 1])):
            with self.subTest(count=count, answers=answers):
                picker = Mock(side_effect=answers)
                result = self.session.choose(NEXT, self.candidates[:count], picker, compact=True)
                self.assertEqual(result, PlaybackResult.CANCELLED)
                self.assertEqual(picker.call_count, len(answers))
                self.assertEqual(self.player.items, [])
