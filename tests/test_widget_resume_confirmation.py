"""A saved Video row pick cannot silently approve seeking across editions."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_widget_provider_resume as provider
import test_widget_restart_comparison as restart
import test_widget_resume as local
from tools.widget_resume import observe_landing, resume_local, resume_provider


class VideoConfirmationTests(TestCase):
    def fixture(self, case):
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.addCleanup(case.tearDown)
        return case

    def setUp(self):
        self.case = self.fixture(local.WidgetResumeTests())
        self.confirm = Mock(return_value=True)

    def offer(self):
        case = self.case
        return resume_local(case.menu, case.handle, started_ns=0, as_of=local.NOW,
                            read=case.read, prompt=case.prompt, confirm=self.confirm)

    def test_review_recorded_stop_and_remote_pause_then_land_the_second_row(self):
        case = self.case
        case.replay()
        case.view = replace(case.view, edition='alternate', duration=7400)
        case.prompt.return_value = 1
        self.assertEqual(self.offer(), ('resume', 2400))
        choice, actions, times = case.prompt.call_args.args
        self.assertEqual(choice.options, (('local', 3900), ('trakt', 2400)))
        self.assertEqual(actions, ('beginning', 'cancel'))
        self.confirm.assert_called_once_with(choice, times, 1)
        self.assertEqual(case.read.call_count, 3)
        self.assertIsNone(case.menu._menu._local.current.snapshot().position)
        case.handle.sample(2400, 7400)()
        self.assertTrue(observe_landing(case.menu, case.handle, 1))
        self.assertEqual(case.read.call_count, 4)

    def test_same_cut_keeps_one_prompt_and_two_reads(self):
        self.case.start()
        self.assertEqual(self.offer(), ('resume', 2400))
        self.assertEqual(self.case.read.call_count, 2)
        self.confirm.assert_not_called()

    def test_decline_spends_offer_without_a_landing(self):
        case = self.case
        case.start()
        case.view = replace(case.view, duration=7400)
        self.confirm.return_value = False
        self.assertEqual(self.offer(), ('cancelled', None))
        self.assertEqual(self.offer(), local.STALE)
        self.assertEqual(case.read.call_count, 2)
        self.confirm.assert_called_once()
        self.assertFalse(observe_landing(case.menu, case.handle, 1))

    def test_combined_confirmation_without_separate_dialog_is_unchanged(self):
        case = self.case
        case.start()
        case.view = replace(case.view, edition='alternate')
        case.prompt.return_value = ('confirm', 0)
        self.assertEqual(case.decide(), ('resume', 2400))
        self.assertEqual(case.read.call_count, 2)
        case.sample(2400)
        self.assertTrue(observe_landing(case.menu, case.handle, 1))

    def test_account_loss_during_confirmation_blocks_approval_and_landing(self):
        case = self.case
        case.start()
        case.view = replace(case.view, edition='alternate')

        def switch(*_):
            case.generation += 1
            return True

        self.confirm.side_effect = switch
        self.assertEqual(self.offer(), local.STALE)
        self.confirm.assert_called_once()
        self.assertEqual(case.read.call_count, 2)
        case.generation = 4
        self.assertFalse(observe_landing(case.menu, case.handle, 1))

    def test_failed_confirmation_cannot_repeat_or_land(self):
        case = self.case
        case.start()
        case.view = replace(case.view, edition='alternate')
        self.confirm.side_effect = RuntimeError('private')
        self.assertEqual(self.offer(), local.STALE)
        self.assertEqual(self.offer(), local.STALE)
        self.confirm.assert_called_once()
        self.assertEqual(case.read.call_count, 2)
        self.assertFalse(observe_landing(case.menu, case.handle, 1))

    def test_prompt_cannot_supply_approval_or_out_of_range_row(self):
        for answer in (('confirm', 0), True, -1, 1):
            with self.subTest(answer=answer):
                case = self.case
                case.start()
                case.view = replace(case.view, edition='alternate')
                case.prompt.return_value = answer
                self.assertEqual(self.offer(), local.STALE)
                self.confirm.assert_not_called()

    def test_changed_pause_between_dialogs_hides_second_prompt(self):
        case = self.case
        case.start()
        case.view = replace(case.view, edition='alternate')

        def change(*_):
            case.view = replace(case.view, trakt=replace(case.view.trakt, position=2100))
            return 0

        case.prompt.side_effect = change
        self.assertEqual(self.offer(), local.STALE)
        self.confirm.assert_not_called()
        self.assertEqual(case.read.call_count, 2)

    def test_restart_replacement_of_private_stop_blocks_confirmation(self):
        flow = self.fixture(restart.RestartComparisonTests())
        case = flow.case
        flow.remote = replace(flow.remote, edition='alternate')

        saved = []

        def rewind(*_):
            flow.replay.save(3100)
            saved.append(True)
            return 0

        case.prompt.side_effect = rewind
        self.assertEqual(resume_local(case.menu, case.handle, started_ns=0, as_of=local.NOW,
                                      read=case.read, prompt=case.prompt, confirm=self.confirm,
                                      restart=flow.replay.restart, read_trakt=flow.read_trakt), local.STALE)
        case.prompt.assert_called_once()
        self.assertEqual(saved, [True])
        self.confirm.assert_not_called()

    def test_provider_review_requires_original_route_after_approval(self):
        flow = self.fixture(provider.WidgetProviderResumeTests())
        for route in ('direct', 'cloud'):
            with self.subTest(route=route):
                flow.start(route)
                flow.view = replace(flow.view, edition='alternate')
                self.confirm.reset_mock()

                def approve(*_):
                    if route == 'cloud':
                        flow.view = replace(flow.view, route='direct')
                    return True

                self.confirm.side_effect = approve
                result = resume_provider(flow.source, flow.handle, started_ns=0, as_of=local.NOW,
                                         read=flow.read, prompt=flow.prompt, confirm=self.confirm)
                self.assertEqual(result, local.STALE if route == 'cloud' else ('resume', 2400))
                self.confirm.assert_called_once()
                flow.sample()
                self.assertEqual(observe_landing(flow.source, flow.handle, 1), route == 'direct')
                flow.handle.callback('onPlayBackStopped')()
