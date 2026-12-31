"""Keep both season checks around binding, without an extra pass after the last reply."""
from unittest import TestCase
from unittest.mock import patch

import test_widget_episode_picker as picker
import test_widget_returned_folder as returned
from tools import widget_local


class EpisodePreflightTests(TestCase):
    def child(self, size=12):
        case = picker.VideoEpisodePickerTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case, case.season(size)

    def folder(self):
        case = returned.ReturnedFolderTests()
        self.addCleanup(case.doCleanups)
        case.open(season=True)
        return case, case.folder()

    def test_500_episodes_check_each_reply_and_the_new_origin_without_an_extra_read(self):
        case, season = self.child(500)
        events = []
        current, bind = season._current, widget_local._selected_episode

        def check():
            events.append('check')
            return current()

        def reply(labels):
            events.append(len(labels))
            return len(labels) - 1

        def select(*args):
            events.append('bind')
            return bind(*args)

        with patch.object(season, '_current', check), patch.object(widget_local, '_selected_episode', select):
            named = season.choose_episode(reply, requested=True, title_query='episode 500')
            self.assertEqual(events, ['check', 1, 'check', 'bind', 'check'])
            events.clear()
            numbered = season.choose_episode(reply, requested=True)
            self.assertEqual(events, ['check', 5, 'check', 10, 'check', 10, 'check', 'bind', 'check'])
            events.clear()
            self.assertIsNone(season.choose_episode(lambda _: None, requested=True))
            self.assertEqual(events, ['check'])
            events.clear()
            direct = season.select(499, requested=True)
            self.assertEqual(events, ['check', 'bind', 'check'])
        self.assertEqual(named.identity['episode'], 500)
        self.assertEqual(numbered.identity, named.identity)
        self.assertEqual(direct.identity, named.identity)
        self.assertEqual(case.flow.data.calls, [])

    def test_returned_folder_rechecks_siblings_after_binding_and_before_restoring_focus(self):
        case, folder = self.folder()
        view, focus = folder.display()
        case.calls.clear()
        with patch.object(folder, '_current', wraps=folder._current) as check:
            chosen = folder.choose_episode(lambda _: 0, requested=True, title_query='episode 7')
            self.assertEqual(check.call_count, 3)
            self.assertEqual(chosen.identity, case.other.identity)
        self.assertEqual(folder.display()[1], focus)
        original = widget_local._selected_episode

        def swap(*args):
            result = original(*args)
            view['items'].reverse()
            return result

        with patch.object(widget_local, '_selected_episode', swap):
            self.assertIsNone(folder.choose_episode(lambda _: 0, requested=True))
        self.assertEqual(case.calls, [])

    def test_withdrawal_in_last_prompt_never_reaches_binding(self):
        case, season = self.child()

        def withdraw(_):
            case.flow.data.library.select_lists([])
            return 0

        with patch.object(widget_local, '_selected_episode') as bind:
            self.assertIsNone(season.choose_episode(withdraw, requested=True, title_query='episode 12'))
            bind.assert_not_called()
        self.assertIsNone(season.display())

    def test_new_title_match_during_binding_vetoes_selection_even_with_identical_ids(self):
        _, season = self.child()
        view = season.display()
        original = widget_local._selected_episode

        def rename(*args):
            result = original(*args)
            view['items'][0]['title'] = 'Another episode 12'
            return result

        with patch.object(widget_local, '_selected_episode', rename):
            self.assertIsNone(season.choose_episode(lambda _: 0, requested=True, title_query='episode 12'))
