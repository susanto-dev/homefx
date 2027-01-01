"""Keep the confirmed Search successor fresh without redrawing hidden details."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote_next as fixture
from test_native_next import NEXT
from tools import skin_next, skin_unified_search
from tools.skin_playlists import ListingInfo, Title
from tools.skin_search_remote import SearchRemote


class SearchNextProjectionTests(TestCase):
    def setUp(self):
        self.case = fixture.SearchRemoteNextTests()
        self.case.open_series = self.open_last_page
        self.case.setUp()
        self.case.series[1]['title'] = 'Crossing [Part $1]'
        self.confirm = Mock(return_value=True)
        self.probe.reset_mock()

    def open_last_page(self, rows, titles):
        self.probe = Mock(return_value=('viewer', 4))
        self.case.catalogue._probe = self.probe
        info = ListingInfo('Night $ [name] ' * 240)
        shows = tuple(Title('show', i + 1000, f'Series {i}') for i in range(1998))
        shows += (titles[0], Title('show', titles[1].id, 'Series B', info))
        remote = SearchRemote(rows)
        remote.edit(403, ' Series ')
        remote.flush()
        remote.press('down')
        remote.press('select', fixture=shows)
        remote.jump(100)
        remote.find_title('Series A')
        return remote

    def choose(self):
        return self.case.remote.choose_next(self.case.panel, self.case.read, self.confirm, show_titles=True)

    def test_only_the_offer_displays_the_overview_and_named_successor(self):
        case = self.case
        with (patch.object(skin_next, 'search_panel', wraps=skin_next.search_panel) as panels,
              patch.object(skin_unified_search, '_plain', wraps=skin_unified_search._plain) as labels):
            self.assertTrue(self.choose())
            self.confirm.assert_called_once()
            offer = self.confirm.call_args.args[0]
            self.assertEqual((offer.progress, offer.episode_title), ('Next · S3E1', 'Crossing (Part ＄1)'))
            self.assertIn('Night ＄ (name)', offer.description)
            case.local.assert_not_called()
            self.assertEqual(case.request(), 'accepted')
            panels.assert_called_once()
            self.assertEqual((labels.call_count, case.read.call_count, self.probe.call_count), (66, 7, 118))
        case.local.assert_called_once_with(NEXT)
        handle = case.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual((case.card.page, case.card.card), (100, 19))
        self.assertEqual(case.remote.take_focus(handle), case.card)

    def test_correction_inside_last_recheck_probe_blocks_source_without_another_prompt(self):
        def correct():
            if self.probe.call_count == 6:
                self.case.series[1]['title'] = 'Corrected'
            return 'viewer', 4

        def confirm(_):
            self.probe.reset_mock()
            self.probe.side_effect = correct
            return True

        self.confirm.side_effect = confirm
        self.assertFalse(self.choose())
        self.confirm.assert_called_once()
        self.assertEqual(self.case.read.call_count, 2)
        self.assertEqual(self.case.request(), 'invalid')
        self.case.local.assert_not_called()
        self.assertEqual(self.case.source.recorded, ())
