"""A reopened Home checkpoint needs its own cards and current neighbouring headers."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_local_progress as saved
from tools.skin_details import open_details
from tools.skin_panel import details_panel
from tools.skin_playlists import PlaylistCatalogue
from tools.skin_restart import SavedHome
from tools.skin_view import home_window


class SavedFocusTests(TestCase):
    def setUp(self):
        case = self.case = saved.SavedMovieProgressTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        lists = [replace(case.pin, id=i, name=f'List {i}') for i in (2, 3, 1, 4)]
        self.probe = Mock(return_value=case.scope)

        def fresh():
            return PlaylistCatalogue(*case.scope, lists, self.probe)

        case.home.rows.refresh(fresh())
        for key in (2, 3, 4):
            case.home.rows.pin(key)
        case.home.rows.move(1, 2)
        case.home.save()
        self.catalogue = fresh()
        case.home = SavedHome(case.video.path, self.catalogue)
        self.rows = case.home.rows
        self.window = home_window(self.rows, 202, count=4)
        case.selection = open_details(self.rows, self.window, 1, 'movie', case.pin.items[0].id)
        self.probe.reset_mock()

    def test_details_and_saved_stop_read_one_row_each_then_back_renders_all(self):
        case = self.case
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as read:
            self.assertEqual(details_panel(self.rows, case.selection).title, 'Private movie')
            self.assertEqual(case.view().label, 'Resume at 2:07 · Local')
            case.read.assert_called_once_with(case.video.ref)
            self.assertEqual([call.args[0] for call in read.call_args_list], [1, 1])
            self.assertEqual(self.probe.call_count, 35)
            read.reset_mock()
            self.assertEqual(case.selection.return_focus(self.rows), (self.window, 2, 0))
            self.assertEqual([call.args[0] for call in read.call_args_list], [2, 3, 1, 4])

    def test_neighbour_lost_after_target_prevents_saved_video_read(self):
        def withdraw():
            if self.probe.call_count == 10:
                self.catalogue.revoke(4)
            return self.case.scope

        self.probe.side_effect = withdraw
        self.assertEqual(self.case.view(), saved.DENIED)
        self.case.read.assert_not_called()
