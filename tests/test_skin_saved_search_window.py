"""Keep full Video identity validation while projecting only the visible mixed page."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_local_progress as movies
import test_skin_saved_search as search
from test_skin_saved_membership_cost import large_view
from tools import skin_folder
from tools.skin_playlists import Title
from tools.skin_typing import TypingSearch


class SavedSearchWindowTests(TestCase):
    def setUp(self):
        self.saved = search.SavedSearchTests()
        self.addCleanup(self.saved.doCleanups)
        self.saved.open()
        case = self.saved.case
        self.view = large_view(case)
        self.items = self.view['items']
        self.items[:] = self.items[2:] + self.items[:2]
        prefix = tuple(Title('show', item['trakt_id'], item['title']) for item in self.items[:-2])
        case.pin = replace(case.pin, items=prefix + case.pin.items)
        case.home.refresh(case.catalogue())
        self.saved.tab = tab = TypingSearch(case.home.rows)
        tab.edit(402, 'movie')
        self.saved.details = tab.flush().select(case.home.rows, 'movie', 10)
        self.read = Mock(return_value=self.view)

    def panel(self, probe):
        return self.saved.panel(read_list=self.read, read_trakt=probe, as_of=movies.LATER)

    def test_search_page_one_rechecks_only_twenty_labels_on_mixed_video_page_100(self):
        probe = Mock(wraps=self.saved.case.activity)
        guard = self.view['guard'] = Mock(wraps=self.view['guard'])
        with patch.object(skin_folder, '_window', wraps=skin_folder._window) as project:
            self.assertEqual(self.panel(probe).progress, 'Resume at 0:40 · Trakt')
            self.assertEqual([len(call.args[0]) for call in project.call_args_list], [20] * 4)
        self.assertEqual((self.read.call_count, guard.call_count, probe.call_count), (1, 6, 2))

    def test_late_offscreen_corruption_or_visible_label_change_still_denies_progress(self):
        for index, field, value in ((0, 'trakt_id', True), (1, 'item_ref', self.items[0]['item_ref']),
                                    (2, 'title', None), (-1, 'title', '')):
            with self.subTest(index=index, field=field):
                item = self.items[index]
                original = item[field]

                def mutate():
                    if value is None:
                        del item[field]
                    else:
                        item[field] = value
                    return self.saved.case.activity()

                try:
                    probe = Mock(side_effect=mutate)
                    self.assertEqual(self.panel(probe), search.DENIED)
                    probe.assert_called_once_with()
                finally:
                    item[field] = original
