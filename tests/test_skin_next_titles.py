"""Confirm a named successor without weakening any Next or source checks."""
from dataclasses import replace
from unittest import TestCase

import test_skin_next as fixture
from test_native_next import NEXT
from test_skin_source import SECOND
from tools.skin_episodes import EpisodeIndex, SeriesSnapshot
from tools.skin_next import choose_next


class NextTitleTests(TestCase):
    def open(self, *, search=False):
        case = self.case = fixture.HomeNextTests()
        case.setUp()
        if search:
            case.search()
        case.series[0]['title'] = 'Completed'
        case.series[1]['title'] = 'Crossing [Part $1]'
        return case

    def choose(self, show_titles=True):
        case = self.case
        return choose_next(case.rows, case.card, case.read, case.confirm, show_titles=show_titles)

    def test_home_and_search_confirm_only_the_successor_with_no_additional_reads(self):
        for search in (False, True):
            for named in (False, True):
                with self.subTest(search=search, named=named):
                    case = self.open(search=search)
                    choice = self.choose() if named else case.choose()
                    self.assertIsNotNone(choice)
                    offer, = case.confirm.call_args.args
                    self.assertEqual((offer.title, offer.progress), ('Series', 'Next · S3E1'))
                    expected = 'Crossing (Part ＄1)' if named else ''
                    self.assertEqual((offer.episode_title, choice._title_label()), (expected, expected))
                    self.assertEqual(case.read.call_count, 2)
                    self.assertEqual(case.source.recorded, ())
                    case.read.return_value = replace(case.snapshot, series=case.series[::-1])
                    self.assertEqual(case.record(choice), 'accepted')
                    self.assertEqual(case.source.recorded, (SECOND,))
                    self.assertEqual(case.read.call_count, 6)
                    case.confirm.assert_called_once()

    def test_missing_unsafe_or_untrusted_name_keeps_number_and_identity(self):
        for metadata in ({}, {'title': 'Unsafe\n'}, {'title': 'x' * 257}, {'title': '   '},
                         {'title': 'Hidden', 'title_unknown': True}):
            case = self.open()
            del case.series[1]['title']
            case.series[1].update(metadata)
            choice = self.choose()
            panel, = case.confirm.call_args.args
            self.assertEqual((panel.progress, panel.episode_title), ('Next · S3E1', ''))
            self.assertEqual(choice.identity(case.rows, case.card), NEXT)

    def test_invalid_option_and_back_do_not_bind_or_repeat_a_read(self):
        case = self.open(search=True)
        self.assertIsNone(self.choose(1))
        case.read.assert_not_called()
        case.confirm.return_value = False
        self.assertIsNone(self.choose())
        case.read.assert_called_once_with()
        case.confirm.assert_called_once()
        self.assertEqual(case.source.recorded, ())

    def test_raw_title_correction_even_with_identical_rendering_requires_new_confirmation(self):
        case = self.open()

        def correct(panel):
            case.series[1]['title'] = panel.episode_title
            return True

        case.confirm.side_effect = correct
        self.assertIsNone(self.choose())
        self.assertEqual(case.read.call_count, 2)
        self.assertEqual(case.source.recorded, ())

    def test_hidden_name_during_final_probe_invalidates_the_choice(self):
        case = self.open()
        choice = self.choose()

        def withdraw():
            case.series[1]['title_unknown'] = True
            return True

        self.assertIsNone(choice.identity(case.rows, case.card, final_check=withdraw))
        self.assertEqual(choice._title_label(), '')
        self.assertNotEqual(case.record(choice), 'accepted')
        case.pick.assert_not_called()

    def test_republished_series_name_during_source_choice_cannot_retarget_search(self):
        case = self.open(search=True)
        index = EpisodeIndex(*case.scope, NEXT['show_trakt_id'])
        series = SeriesSnapshot(*case.scope, case.snapshot.as_of, case.series)
        self.assertTrue(index.publish(series))
        case.read.side_effect = lambda: replace(case.snapshot, series=index())
        choice = self.choose()
        self.assertEqual(case.confirm.call_args.args[0].episode_title, 'Crossing (Part ＄1)')

        def correct(*args):
            case.series[1]['title'] = 'Corrected'
            index.publish(series)
            return 0

        case.pick.side_effect = correct
        self.assertNotEqual(case.record(choice), 'accepted')
        case.pick.assert_called_once()
        self.assertEqual(case.source.recorded, ())
