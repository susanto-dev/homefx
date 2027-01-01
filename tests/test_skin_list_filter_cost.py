"""Switch media filters in an open 2,000-title preview without finding the same ID again."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_list_filter_preview as filters


class FilterCostTests(TestCase):
    def setUp(self):
        self.fixture = filters.FilterPreviewTests()
        self.fixture.setUp()
        self.source = self.fixture.catalogue
        self.remote, self.initial = self.fixture.open_last()

    def test_alternate_filters_keep_one_position_without_skipping_account_or_page_reads(self):
        with patch.object(self.source, 'find', wraps=self.source.find) as scan, \
                patch.object(self.source, '_preview_offset', wraps=self.source._preview_offset) as locate, \
                patch.object(self.source, 'preview', wraps=self.source.preview) as read:
            for _ in range(5):
                movies = self.remote.filter_preview(302)
                mixed = self.remote.filter_preview(301)
                self.assertEqual((movies.page, movies.focus), (50, 18))
                self.assertEqual((mixed.page, mixed.focus), (100, 17))
                self.assertEqual(mixed.preview, self.initial.preview)
            self.assertEqual((locate.call_count, read.call_count, self.fixture.probe.call_count), (1, 10, 60))

            header = self.remote.press('back')
            self.assertEqual((header.page, header.focus), (10, 9))
            scan.assert_not_called()

    def test_back_rebuilds_only_the_final_filter_after_an_unrelated_list_disappears(self):
        with patch.object(self.source, 'find', wraps=self.source.find) as scan:
            self.remote.filter_preview(302)
            self.source.revoke(90)
            self.remote.filter_preview(301)
            movies = self.remote.filter_preview(302)
            scan.assert_not_called()
            header = self.remote.press('back')
            scan.assert_called_once_with('Shelf')
            self.assertEqual((header.control, header.page, header.focus), (302, 9, 3))
            self.assertTrue(header.labels[3].startswith('Shelf 100 ·'))
            self.assertEqual(self.remote.press('select'), movies)

    def test_back_rejects_a_missing_selection_even_if_the_filter_changed(self):
        self.remote.filter_preview(302)
        self.source.revoke(100)
        self.assertEqual(self.remote.press('back').state, 'selection_lost')

    def test_find_knows_the_mixed_slot_but_manual_reselection_needs_a_new_lookup(self):
        self.remote.filter_preview(302)
        with patch.object(self.source, '_preview_offset', wraps=self.source._preview_offset) as locate:
            self.remote.find_title('movie 1')
            self.remote.find_next()
            mixed = self.remote.filter_preview(301)
            self.assertEqual(mixed.preview.cards[mixed.focus][:2], ('movie', 10))
            self.remote.filter_preview(302)
            locate.assert_not_called()
            self.remote.pick_title(Mock(side_effect=[0, 0]))
            mixed = self.remote.filter_preview(301)
            self.assertEqual((mixed.page, mixed.focus), (1, 1))
            self.assertEqual(mixed.preview.cards[mixed.focus][:2], ('movie', 1))
            locate.assert_called_once()

    def test_withdrawal_or_profile_change_during_offset_reuse_retires_the_preview(self):
        for change in ('withdraw', 'profile'):
            with self.subTest(change=change):
                self.fixture.reset_rows()
                remote, _ = self.fixture.open_last()
                movies = remote.filter_preview(302)
                probe = self.fixture.probe
                probe.reset_mock()

                def check():
                    if probe.call_count == 4:
                        if change == 'profile':
                            return ('viewer', 2)
                        self.fixture.catalogue.revoke(100)
                    return self.fixture.scope

                probe.side_effect = check
                self.assertEqual(remote.filter_preview(301).state, 'selection_lost')
                self.assertEqual(remote.pin(movies.preview).state, 'invalid')
