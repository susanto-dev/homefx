"""Use one saved Next approval to correct a local range and confirm its exact file."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_next_choice as choices


class NextCompactTests(TestCase):
    def setUp(self):
        flow = self.flow = choices.WidgetNextChoiceTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.approve()
        self.case = flow.case
        row, = flow.local.return_value
        self.files = [dict(row, fixture=f'/homefx-rehearsal/next-{i}.mkv') for i in range(20)]
        flow.local.return_value = self.files

    def choose(self, prompt):
        return self.case.review.choose_next(self.case.handle, self.flow.origin, requested=True,
                                            local=self.flow.local, picker=prompt, compact=True)

    def test_one_read_to_correct_then_return_to_the_successor(self):
        prompt = Mock(side_effect=[0, ('range', 0), 9])
        self.assertEqual(self.choose(prompt), 'accepted')
        self.assertEqual([len(call.args[0].choices) for call in prompt.call_args_list], [2, 10, 10])
        self.assertEqual(prompt.call_args.args[0].choices[-1], '20. Local file')
        self.flow.local.assert_called_once_with(choices.fixture.NEXT)
        self.assertEqual(self.case.read.call_count, 3)
        self.assertEqual(self.case.source.recorded, (choices.fixture.FILE, self.files[-1]['fixture']))
        current = self.case.source.local_callbacks
        current.callback('onAVStarted')()
        current.callback('onPlayBackStopped')()
        view = self.flow.library.widget_episodes(*self.case.route)
        index = self.case.source.take_focus(current, self.case.route, view)
        self.assertEqual(view['items'][index]['trakt_id'], 104)
        self.assertEqual(self.flow.choose(), 'unavailable')

    def test_back_spends_approval_without_dispatch_or_final_series_read(self):
        self.assertEqual(self.choose(Mock(side_effect=[1, ('range', 0), None])), 'cancelled')
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.flow.choose(), 'unavailable')
        self.assertEqual(self.case.source.recorded, (choices.fixture.FILE,))

    def test_changed_local_batch_does_not_open_replacement_page(self):
        def choose(menu):
            if menu.ranges:
                return 0
            self.files[-1]['fixture'] = choices.fixture.FILE
            return ('range', 0)

        prompt = Mock(side_effect=choose)
        self.assertNotEqual(self.choose(prompt), 'accepted')
        self.assertEqual(prompt.call_count, 2)
        self.assertEqual(self.case.source.recorded, (choices.fixture.FILE,))
        self.assertEqual(self.flow.choose(), 'unavailable')

    def test_folder_probe_cannot_restore_lost_reporter_at_any_reply(self):
        for stage in range(3):
            with self.subTest(stage=stage):
                flow = NextCompactTests()
                self.addCleanup(flow.doCleanups)
                flow.setUp()
                original = flow.flow.origin._guard

                def restore():
                    flow.case.exclusive.return_value = True
                    return original()

                flow.flow.origin._guard = restore
                answers = [0, ('range', 0), 9]

                def show(menu):
                    if prompt.call_count == stage + 1:
                        flow.case.exclusive.return_value = False
                    return answers[prompt.call_count - 1]

                prompt = Mock(side_effect=show)
                self.assertNotEqual(flow.choose(prompt), 'accepted')
                self.assertEqual(prompt.call_count, stage + 1)
                self.assertEqual(flow.case.source.recorded, (choices.fixture.FILE,))
                self.assertEqual(flow.case.read.call_count, 2)
                self.assertEqual(flow.flow.choose(), 'unavailable')
