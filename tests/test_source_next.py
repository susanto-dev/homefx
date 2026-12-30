"""From a tagged personal selection to one separately authorized local successor."""
from unittest import TestCase
from unittest.mock import Mock, call

import test_source_adapter as fixture
from test_native_next import NEXT
from test_native_series_offer import rows
from tools.native_playback import EventResult


FILE = '/homefx-rehearsal/successor.mkv'
OTHER = '/homefx-rehearsal/alternative.mp4'


class TaggedNextTests(TestCase):
    def setUp(self):
        case = self.case = fixture.SourceAdapterTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        self.addCleanup(case.media.play.assert_not_called)
        self.adapter = case.adapter
        self.exclusive = Mock(return_value=True)
        self.unchanged = Mock(return_value=True)
        self.reply = Mock(return_value='scrobble')
        self.adapter.bind_review(exclusive=self.exclusive, unmodified=self.unchanged, outcome=self.reply)
        self.series = Mock(return_value=rows())
        self.prompt = Mock(return_value=True)
        self.grants = [fixture.grant(FILE, NEXT)]
        self.picker = Mock(return_value=0)

    def finish(self, event='onPlayBackEnded', *, seek=False):
        self.tags = self.case.start()
        self.assertEqual(self.adapter.report(origins=self.tags), 'recorded')
        self.measure(self.tags, seek=seek)
        self.assertEqual(self.adapter.capture(event, origins=self.tags)(), EventResult.ACCEPTED)

    def measure(self, tags, *, seek=False):
        for position in (0, 95):
            self.case.position.return_value = position
            result = self.adapter.sample(origins=tags, at_ns=position * fixture.NS, seek=seek and position > 0)
            self.assertEqual(result, EventResult.ACCEPTED)

    def review(self):
        return self.adapter.review_and_offer(NEXT, self.series, self.prompt, origins=self.tags)

    def approve(self):
        self.finish()
        self.assertEqual(self.review(), ('watched', True))
        self.assertEqual(self.series.call_count, 2)
        self.case.record.assert_called_once_with(fixture.FIXTURE, self.tags[0])
        self.picker.assert_not_called()

    def choose(self, **changes):
        options = dict(identity=NEXT.copy(), origins=self.tags, local=self.grants, picker=self.picker)
        return self.adapter.choose_next(**dict(options, **changes))

    def test_new_tag_and_attempt_on_same_recorder_and_reporter_after_separate_choice(self):
        self.approve()
        self.assertEqual(self.review(), ('duplicate', False))
        self.prompt.assert_called_once_with(NEXT)
        self.grants.insert(0, fixture.grant(OTHER, NEXT))
        self.picker.return_value = 1
        self.assertEqual(self.choose(), 'accepted')
        self.picker.assert_called_once_with(('Source 1 (MP4)', 'Source 2 (MKV)'))
        self.assertEqual(self.series.call_args_list, [call(NEXT['show_trakt_id'])] * 3)
        new = (self.case.record.call_args.args[1],)
        self.assertNotEqual(new, self.tags)
        self.assertEqual(self.case.record.call_args_list, [call(fixture.FIXTURE, self.tags[0]), call(FILE, new[0])])
        self.assertEqual(self.choose(), 'stale')
        self.assertEqual(self.review(), ('stale', False))
        self.assertEqual(self.adapter.capture('onPlayBackEnded', origins=self.tags)(), EventResult.TERMINAL)
        self.assertEqual(self.case.choose(), ('busy', None))
        self.case.file.return_value = FILE
        self.assertEqual(self.adapter.capture('onAVStarted', origins=new, at_ns=0)(), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.report(origins=new), 'recorded')
        self.measure(new)
        self.assertEqual(self.adapter.capture('onPlayBackEnded', origins=new)(), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.report(origins=new), 'watched')
        self.assertEqual([args.args[:3] for args in self.reply.call_args_list],
                         [(fixture.EPISODE, 4, 1), (NEXT, 4, 2)])
        self.assertIsNone(self.case.menu.local_callbacks)
        self.case.local.assert_called_once()
        self.case.supplied.assert_called_once()
        self.case.cloud.assert_called_once()

    def test_plain_report_cannot_be_replayed_as_an_offer(self):
        self.finish()
        self.assertEqual(self.adapter.report(origins=self.tags), 'watched')
        self.assertEqual(self.review(), ('duplicate', False))
        self.assertEqual(self.choose(), 'already_attempted')
        self.reply.assert_called_once()
        self.series.assert_not_called()
        self.picker.assert_not_called()

    def test_seek_does_not_earn_completion(self):
        self.finish(seek=True)
        self.assertEqual(self.review(), ('unverified', False))
        self.reply.assert_not_called()
        self.series.assert_not_called()

    def test_stop_does_not_offer_even_after_confirmed_report(self):
        self.finish('onPlayBackStopped')
        self.assertEqual(self.review(), ('watched', False))
        self.series.assert_not_called()

    def test_uncertain_outcome_cannot_open_next(self):
        self.finish()
        self.reply.return_value = None
        self.assertEqual(self.review(), ('pending', False))
        self.assertEqual(self.choose(), 'already_attempted')
        self.series.assert_not_called()
        self.picker.assert_not_called()

    def test_decline_and_back_from_intervening_menu_both_retire_the_offer(self):
        self.finish()
        self.prompt.return_value = False
        self.assertEqual(self.review(), ('watched', False))
        self.assertEqual(self.choose(), 'already_attempted')
        self.prompt.return_value = True
        self.finish()
        self.assertEqual(self.review(), ('watched', True))
        self.assertEqual(self.case.choose(picker=lambda *_: -1), ('cancelled', None))
        self.assertEqual(self.choose(), 'stale')
        self.picker.assert_not_called()
        self.assertEqual(self.case.record.call_count, 2)

    def test_wrong_or_ambiguous_tag_cannot_report_or_choose(self):
        self.finish()
        for origins in ((), (object(),), self.tags * 2):
            self.assertEqual(self.adapter.review_and_offer(NEXT, self.series, self.prompt, origins=origins),
                             ('stale', False))
        self.reply.assert_not_called()
        self.assertEqual(self.review(), ('watched', True))
        self.assertEqual(self.choose(origins=self.tags * 2), 'stale')
        self.picker.assert_not_called()
        self.assertEqual(self.choose(), 'accepted')

    def test_one_row_requires_explicit_choice_and_back_spends_approval(self):
        self.approve()
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.picker.return_value = 0
        self.assertEqual(self.choose(), 'stale')
        self.picker.assert_called_once_with(('Source 1 (MKV)',))
        self.assertEqual(self.series.call_count, 2)
        self.case.record.assert_called_once()

    def test_entire_batch_must_be_new_authorized_and_for_the_approved_episode(self):
        for bad in (fixture.grant(fixture.FIXTURE, NEXT), fixture.grant(fixture.SECOND, NEXT),
                    fixture.grant(OTHER), fixture.grant('cloud:one', NEXT),
                    dict(fixture.grant(OTHER, NEXT), generation=5),
                    dict(fixture.grant(OTHER, NEXT), authorized=1)):
            with self.subTest(grant=bad):
                self.finish()
                self.assertEqual(self.review(), ('watched', True))
                self.assertEqual(self.choose(local=self.grants + [bad]), 'invalid_input')
                self.assertEqual(self.choose(), 'stale')
        wrong = dict(NEXT, episode=2)
        self.finish()
        self.assertEqual(self.review(), ('watched', True))
        self.assertEqual(self.choose(identity=wrong, local=[fixture.grant(FILE, wrong)]), 'invalid_input')
        self.picker.assert_not_called()
        self.assertEqual(self.case.record.call_count, self.reply.call_count)

    def test_reservation_spans_prompt_and_source_dialog(self):
        nested = []

        def reenter(answer):
            nested.append((self.review(), self.case.choose(), self.choose()))
            return answer

        self.prompt.side_effect = lambda _: reenter(True)
        self.approve()
        self.picker.side_effect = lambda _: reenter(0)
        self.assertEqual(self.choose(), 'accepted')
        self.assertEqual(nested, [(('busy', False), ('busy', None), 'busy')] * 2)
        self.reply.assert_called_once()

    def test_corrections_after_approval_veto_picker(self):
        self.approve()
        self.unchanged.return_value = False
        self.assertEqual(self.choose(), 'cancelled')
        self.picker.assert_not_called()
        self.case.record.assert_called_once()

    def test_profile_change_at_equal_generation_during_prompt_blocks_approval(self):
        self.finish()
        self.prompt.side_effect = lambda _: setattr(self.adapter._adapter, '_resume_account', 'profile_B') or True
        self.assertEqual(self.review(), ('watched', False))
        self.series.assert_called_once()
        self.assertEqual(self.choose(), 'already_attempted')
        self.picker.assert_not_called()

    def test_recorder_detached_during_final_series_read_cannot_receive_successor(self):
        self.approve()
        replacement = Mock()

        def detach(_):
            self.adapter._adapter._player = replacement
            return rows()

        self.series.side_effect = detach
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.series.call_count, 3)
        self.assertEqual(replacement.mock_calls, [])
        self.case.record.assert_called_once()

    def test_grant_or_view_withdrawn_in_picker_vetoes_final_series_read(self):
        for change in ('grant', 'view', 'owner'):
            with self.subTest(change=change):
                self.finish()
                self.assertEqual(self.review(), ('watched', True))
                visible = Mock(return_value=True)
                grants = self.grants + [fixture.grant(OTHER, NEXT)]

                def change_during_pick(_):
                    if change == 'grant':
                        grants[-1]['authorized'] = False
                    elif change == 'owner':
                        self.case.owner += 1
                    else:
                        visible.return_value = False
                    return 0

                self.picker.side_effect = change_during_pick
                expected = 'session_changed' if change == 'owner' else 'cancelled'
                self.assertEqual(self.choose(local=grants, view_current=visible), expected)
                self.assertEqual(self.choose(), 'stale')
                self.assertEqual(self.series.call_count, 2 * self.reply.call_count)
                self.assertEqual(self.case.record.call_count, self.reply.call_count)

    def test_final_series_read_cannot_withdraw_grant_or_change_eligibility(self):
        for change in ('grant', 'watched', 'reporter'):
            with self.subTest(change=change):
                self.finish()
                self.assertEqual(self.review(), ('watched', True))

                def revise(_):
                    refreshed = rows()
                    if change == 'grant':
                        self.grants[0]['authorized'] = False
                    elif change == 'watched':
                        refreshed[-1].update(watched=True, aired_unwatched=False)
                    else:
                        self.exclusive.return_value = False
                    return refreshed

                self.series.side_effect = revise
                self.assertEqual(self.choose(), 'cancelled')
                self.series.side_effect = None
                self.grants[0]['authorized'] = True
                self.exclusive.return_value = True
                self.assertEqual(self.choose(), 'stale')
                self.assertEqual(self.case.record.call_count, self.reply.call_count)

    def test_lost_ack_after_synchronous_start_reserves_recorder_until_tagged_stop(self):
        self.approve()
        started = []

        def uncertain(item, tag):
            self.grants.clear()
            self.case.file.return_value = item
            started.append(self.adapter.capture('onAVStarted', origins=(tag,), at_ns=0)())
            raise TimeoutError

        self.case.record.side_effect = uncertain
        self.assertEqual(self.choose(), 'start_uncertain')
        self.assertEqual(started, [EventResult.ACCEPTED])
        self.assertEqual(self.choose(), 'stale')
        new = (self.case.record.call_args.args[1],)
        stop = self.adapter.capture('onPlayBackStopped', origins=new)
        self.assertEqual(self.case.choose(), ('busy', None))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.case.choose(picker=lambda *_: -1), ('cancelled', None))
        self.assertEqual(self.case.record.call_count, 2)
