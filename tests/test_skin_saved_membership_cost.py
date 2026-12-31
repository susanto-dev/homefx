"""Bound repeated membership work inside a single saved Home or Search read."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_local_progress as movies
import test_skin_saved_search as search
from tools import skin_folder
from tools.skin_progress import ProgressView


def large_view(case):
    data = case.read(case.video.ref)
    data['items'].extend(
        dict(kind='show', trakt_id=i, id=f'trakt:show:{i}', title='Other',
             item_ref=f'{i:064x}', playable=False, watched=None) for i in range(100, 2098)
    )
    return data


class SavedMembershipCostTests(TestCase):
    def setUp(self):
        self.saved = search.SavedSearchTests()
        self.addCleanup(self.saved.doCleanups)
        self.saved.open()
        self.case = self.saved.case

    def test_full_list_index_once_per_comparison_without_skipping_guards(self):
        data = large_view(self.case)
        guard = data['guard'] = Mock(wraps=data['guard'])
        read = Mock(return_value=data)
        activity = Mock(wraps=self.case.activity)
        with patch.object(skin_folder, '_snapshot', wraps=skin_folder._snapshot) as index:
            for count in (1, 2):
                view = self.case.view(read_list=read, as_of=movies.LATER, read_trakt=activity)
                self.assertEqual(view, ProgressView('resume', 'Resume at 0:40 · Trakt'))
                self.assertEqual((read.call_count, index.call_count), (count, count))
                self.assertEqual((guard.call_count, activity.call_count), (6 * count, 2 * count))

    def test_hidden_late_duplicate_after_first_probe_denies_resume(self):
        data = large_view(self.case)

        def change():
            data['items'][-1]['item_ref'] = data['items'][0]['item_ref']
            return self.case.activity()

        probe = Mock(side_effect=change)
        view = self.case.view(read_list=lambda ref: data, as_of=movies.LATER, read_trakt=probe)
        self.assertEqual(view, movies.DENIED)
        probe.assert_called_once_with()

    def test_valid_hidden_reorder_rebuilds_once_and_keeps_filtered_movie(self):
        data = large_view(self.case)
        items = data['items']

        def reorder():
            if activity.call_count == 1:
                items[-1], items[-2] = items[-2], items[-1]
            return self.case.activity()

        activity = Mock(side_effect=reorder)
        with patch.object(skin_folder, '_snapshot', wraps=skin_folder._snapshot) as index:
            view = self.case.view(read_list=lambda ref: data, as_of=movies.LATER, read_trakt=activity)
        self.assertEqual(view, ProgressView('resume', 'Resume at 0:40 · Trakt'))
        self.assertEqual((activity.call_count, index.call_count), (2, 2))

    def test_search_rechecks_live_title_and_order_after_callback(self):
        for change in (lambda items: items.reverse(), lambda items: items[0].update(title=''),
                       lambda items: items[0].update(trakt_id=10.0)):
            with self.subTest(change=change):
                data = self.case.read(self.case.video.ref)

                def mutate():
                    change(data['items'])
                    return self.case.activity()

                probe = Mock(side_effect=mutate)
                panel = self.saved.panel(read_list=lambda ref: data, as_of=movies.LATER, read_trakt=probe)
                self.assertEqual(panel, search.DENIED)
                probe.assert_called_once_with()
                self.assertEqual(self.saved.details.return_focus(self.saved.rows), (self.saved.page, 0))
