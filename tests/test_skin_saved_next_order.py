"""Veto impossible saved successors early and reconcile all plausible pairs."""
from unittest import TestCase

import test_skin_preview_next as preview
import test_skin_saved_next as saved
from test_native_series import row


class SavedNextOrderTests(TestCase):
    def open(self, origin):
        if origin == 'preview':
            fixture = preview.PreviewNextTests()
            self.addCleanup(fixture.doCleanups)
            flow = fixture.open()
            flow.options['use_preview'] = True
            return flow, fixture.preview
        flow = saved.SavedNextTests()
        self.addCleanup(flow.doCleanups)
        flow.open(search=origin == 'search')
        return flow, flow.card

    def test_impossible_pair_leaves_private_evidence_closed_and_back_returns_to_origin(self):
        for origin, change in (('home', 'repeat'), ('search', 'earlier'), ('preview', 'foreign'),
                               ('home', 'movie'), ('search', 'special')):
            with self.subTest(origin=origin, change=change):
                flow, card = self.open(origin)
                candidate = {
                    'repeat': flow.identity,
                    'earlier': dict(flow.identity, episode=1),
                    'foreign': dict(flow.successor, show_trakt_id=999),
                    'movie': dict(kind='movie', trakt_id=flow.identity['show_trakt_id']),
                    'special': dict(flow.successor, season=0),
                }[change]
                flow.case.series.reset_mock()
                self.assertFalse(flow.choose(successor=candidate))
                flow.case.read.assert_not_called()
                flow.case.restart.read.assert_not_called()
                flow.activity.assert_not_called()
                flow.case.series.assert_not_called()
                flow.full.assert_not_called()
                flow.confirm.assert_not_called()
                self.assertEqual(flow.request()[0], 'invalid')
                flow.reader.assert_not_called()
                self.assertEqual(flow.video._source.recorded, ())
                self.assertEqual(flow.tabs.press('back'), card)

    def test_explicit_later_number_survives_reorder_but_not_a_new_earlier_gap(self):
        flow, card = self.open('search')
        following = dict(flow.identity, episode=9)
        series = flow.full.return_value.series
        series[-1] = dict(row(following, False, 40), title='Crossing')
        series.reverse()

        def confirm(panel):
            series.reverse()
            return True

        flow.confirm.side_effect = confirm
        self.assertTrue(flow.choose(successor=following, show_titles=True))
        flow.confirm.assert_called_once()
        panel = flow.confirm.call_args.args[0]
        self.assertEqual((panel.progress, panel.episode_title), ('Next · S1E9', 'Crossing'))
        flow.reader.assert_not_called()
        series.append(row(dict(flow.identity, episode=7), False, 41))
        self.assertEqual(flow.request()[0], 'invalid')
        flow.reader.assert_not_called()
        self.assertEqual(flow.video._source.recorded, ())
        self.assertEqual(flow.tabs.press('back'), card)
