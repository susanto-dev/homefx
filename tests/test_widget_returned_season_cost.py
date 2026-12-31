"""Reuse the checked season order without caching access or watched state."""
from unittest import TestCase
from unittest.mock import patch

import test_widget_returned_folder as returned
from tools import episode_origin


class ReturnedSeasonCostTests(TestCase):
    def setUp(self):
        self.case = returned.ReturnedFolderTests()
        self.addCleanup(self.case.doCleanups)
        self.case.open(season=True)

    def test_redraw_and_last_choice_only_build_one_new_series_index(self):
        data = self.case.data
        data.episodes = [data.episode(i, '2026-11-01T00:00:00Z') for i in range(1, 501)]
        data.progress = [dict(number=i, completed=False) for i in range(1, 501)]
        folder = self.case.folder()
        self.assertEqual(len(self.case.calls), 7)
        self.case.calls.clear()
        with patch.object(episode_origin, '_series_rows', wraps=episode_origin._series_rows) as series:
            view, focus = folder.display()
            self.assertEqual(len(view['items']), 500)
            self.assertEqual(view['items'][focus]['episode'], 3)
            series.assert_not_called()
            selected = folder.select(499, requested=True)
            self.assertEqual(selected.identity['episode'], view['items'][499]['episode'])
            series.assert_called_once()
        self.assertEqual(self.case.calls, [])

    def test_intervening_correction_blocks_before_an_owner_probe_can_restore_it(self):
        folder = self.case.folder()
        view, _ = folder.display()
        row = view['items'][0]
        calls = []

        def change():
            calls.append('owner')
            row.update(watched=len(calls) == 1, aired_unwatched=len(calls) != 1)
            return True

        folder._retained = change
        self.assertIsNone(folder.select(0, requested=True))
        self.assertEqual(calls, ['owner'])

    def test_last_library_guard_can_still_withdraw_a_sibling(self):
        folder = self.case.folder()
        view, _ = folder.display()
        original = self.case.current._library_guard

        def withdraw():
            original()
            view['items'].pop()

        self.case.current._library_guard = withdraw
        self.assertIsNone(folder.display())
        self.assertEqual(len(view['items']), 2)

    def test_same_number_replacement_and_equal_looking_noninteger_are_rejected(self):
        folder = self.case.folder()
        view, _ = folder.display()
        row = view['items'][0]
        original = row.copy()
        row.update(trakt_id=801, id='trakt:episode:801')
        self.assertIsNone(folder.display())
        row.update(original, season=True)
        self.assertIsNone(folder.display())

    def test_both_live_view_guards_remain_reserved_and_check_access_on_each_redraw(self):
        folder = self.case.folder()
        original = self.case.current._guard
        checks = []

        def interactive():
            checks.append((folder.display(), self.case.current.valid()))
            return original()

        self.case.current._guard = interactive
        self.assertIsNotNone(folder.display())
        self.assertEqual(checks, [(None, False), (None, False)])
        self.case.data.library.select_lists([])
        self.assertIsNone(folder.display())
