"""Video number choices show only the names needed in the final dialog."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_episode_picker as picker
from tools import widget_episode_picker as choices


class VideoEpisodeTitleTests(TestCase):
    def setUp(self):
        self.case = picker.VideoEpisodePickerTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.flow = self.case.flow
        self.season = self.case.season(500)
        self.items = self.season.display()['items']

    def test_number_and_range_confirm_same_title_then_return_to_the_saved_folder(self):
        self.items[-1]['title'] = 'Finale [Part $2]'
        prompt = Mock(side_effect=[4, 9, 9])
        with patch.object(choices, '_match', wraps=choices._match) as names:
            selected = self.season.choose_episode(prompt, requested=True, show_titles=True)
            self.assertEqual(names.call_count, 30)  # Ten names and two freshness checks.
            self.assertEqual([len(c.args[0]) for c in prompt.call_args_list], [5, 10, 10])
            self.assertEqual(prompt.call_args.args[0][-1], 'S1E500 · Finale (Part ＄2)')
            names.reset_mock()
            exact = Mock(return_value=0)
            same = self.season.choose_episode(exact, requested=True, episode_number=500, show_titles=True)
            self.assertEqual(names.call_count, 3)
            exact.assert_called_once_with(('S1E500 · Finale (Part ＄2)',))
        self.assertEqual(selected.identity, same.identity)
        self.assertEqual(self.flow.data.calls, [])
        video, tags = self.flow.flow.record(selected, 98, save=True)
        self.flow.data.library.clear()
        folder = video.take_folder(self.flow.read, requested=True, origins=tags)
        self.flow.data.calls.clear()
        view, focus = folder.display()
        view['items'][focus]['title_unknown'] = True
        self.assertEqual(folder.choose_episode(exact, requested=True, episode_number=500,
                                               show_titles=True).identity, same.identity)
        self.assertEqual(exact.call_args.args[0], ('S1E500',))
        self.assertEqual(folder.display()[1], focus)
        self.assertEqual(self.flow.data.calls, [])

    def test_renamed_selection_is_rejected_during_dialog_and_during_binding(self):
        self.items[-1]['title'] = 'Old'

        def change(labels):
            self.assertEqual(labels, ('S1E500 · Old',))
            self.items[-1]['title'] = 'New'
            return 0

        def choose(prompt):
            return self.season.choose_episode(prompt, requested=True, episode_number=500, show_titles=True)

        self.assertIsNone(choose(change))
        bind = self.season._select_current

        def rename(index):
            result = bind(index)
            self.items[index]['title'] = 'Revised'
            return result

        with patch.object(self.season, '_select_current', rename):
            self.assertIsNone(choose(lambda labels: 0))
        self.assertIsNone(self.season.choose_episode(self.fail, requested=True, show_titles=1))
        self.assertEqual(self.flow.data.calls, [])
