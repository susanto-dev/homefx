"""Keep only the current explicit result page's verified Search labels."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_saved_pin_flow as saved
import test_skin_search_journey as journey
from tools import skin_unified_search as search
from tools.skin_playlists import PlaylistError, Title


class ResponseLabelTests(TestCase):
    def setUp(self):
        self.case = saved.SavedPinFlowTests()
        self.addCleanup(self.case.doCleanups)
        self.flow = self.case.open()
        self.remote = self.case.remote
        self.local = self.flow.tabs.press('back')
        self.action = self.flow.tabs.press('down')
        self.name = 'Movie [Alias] $' + ' É [film] $' * 20
        self.titles = tuple(Title('movie', i, f'{self.name} {i}') for i in range(100, 2099))
        self.titles += (Title('movie', 10, self.name),)
        self.lookup = Mock(return_value=self.titles)

    def open(self):
        self.remote.search_trakt(read=self.lookup, cancelled=lambda: False)
        self.remote.find_title('Movie')
        self.flow.card = self.remote.find_previous()
        self.assertEqual((self.flow.card.page, self.flow.card.card), (100, 19))

    def test_alias_to_saved_resume_and_exact_return_formats_only_displayed_pages(self):
        self.open()
        with patch.object(search, '_plain', wraps=search._plain) as labels:
            panel = self.flow.tabs.press('select').panel
            self.assertEqual(panel.title, 'Movie (Alias) ＄' + ' É (film) ＄' * 20)
            self.case.resume_and_return()
            self.assertEqual(labels.call_count, 0)
        self.lookup.assert_called_once()
        self.assertEqual(self.flow.tabs.press('back'), self.action)
        self.assertEqual(self.flow.tabs.press('up'), self.local)


class ResponseLabelLifetimeTests(TestCase):
    def setUp(self):
        self.case = journey.SearchJourneyTests()
        self.case.setUp()
        self.page = self.case.movies()
        self.selected = self.page.select(self.case.rows, 'movie', 29)

    def test_even_a_change_with_the_same_escaped_text_cannot_redirect_a_selection(self):
        original = self.page._items[8]
        self.assertEqual(original.title, 'Night [29]')
        object.__setattr__(original, 'title', 'Night (29)')
        with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
            self.selected.card(self.case.rows)
        with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
            self.selected.return_focus(self.case.rows)

    def test_cancel_on_last_profile_probe_discards_all_response_labels(self):
        case = self.case
        case.probe.reset_mock()

        def cancel():
            if case.probe.call_count == 2:
                case.session.close()
            return case.scope

        case.probe.side_effect = cancel
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.selected.return_focus(case.rows)
        self.assertIsNone(case.session._response_labels)

    def test_turn_page_retires_first_selection_and_back_clears_last_page(self):
        case = self.case
        last = case.session.next_page(case.rows)
        self.assertEqual(last.cards, (('movie', 41, 'Night (41)'),))
        self.assertEqual(len(case.session._response_labels), 1)
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.selected.card(case.rows)
        self.assertEqual(last.back(case.rows), case.local)
        self.assertIsNone(case.session._response_labels)


class ResponseOriginTests(TestCase):
    def test_edit_drops_the_alias_before_typed_and_list_preview_selections(self):
        from test_skin_preview_details import PreviewDetailsTests

        case = PreviewDetailsTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        remote = case.search
        remote.edit(402, 'Alias')
        remote.flush()
        remote.press('down')
        remote.press('select', fixture=(Title('movie', 8, 'Alias'),))
        self.assertEqual(remote.press('select').panel.title, 'Alias')
        session = remote._typing._session
        self.assertTrue(remote.edit(402, 'Other'))
        self.assertIsNone(session._response_labels)
        remote.flush()
        self.assertEqual(remote.press('select').panel.title, 'Other name')
        case.open()
        panel = remote.press('select').panel
        self.assertEqual((panel.title_id, panel.title), (8, 'Missing'))
        self.assertIn('Chosen description', panel.description)
