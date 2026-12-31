"""Direct selection on a focused Home row with no fixture playback activation."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote as remote
from test_skin_source import MOVIE, local
from tools.skin_remote import RemoteView
from tools.skin_source import SkinSource


class HomeTitlePickerTests(TestCase):
    def setUp(self):
        self.case = remote.RemoteTests()
        self.case.setUp()
        self.home = self.case.remote
        self.press = self.case.press
        self.catalogue = self.case.catalogue

    def test_last_visible_title_matches_nineteen_right_and_select(self):
        first = self.press('down')
        second = self.press('down')
        prompt = Mock(side_effect=[1, 9])
        with (patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as preview,
              patch.object(self.catalogue, '_probe', wraps=self.catalogue._probe) as probe):
            direct = self.home.pick_title(prompt)
            direct_cost = probe.call_count, preview.call_count
            self.assertEqual(prompt.call_count, 2)
            self.assertEqual(prompt.call_args.args[0][-1], '20 · Series · (B)show 10')
            self.assertEqual(direct.actions, ('Choose episode',))
            selected = replace(second, card=19)
            self.assertEqual(self.press('back'), selected)
            self.assertEqual(self.press('up'), first)
            self.assertEqual(self.press('down'), selected)
            self.assertEqual(self.press('back', 'down', 'down'), second)
            probe.reset_mock()
            preview.reset_mock()
            self.assertEqual(self.press(*(['right'] * 19), 'select'), direct)
            self.assertEqual((direct_cost, (probe.call_count, preview.call_count)), ((15, 2), (47, 2)))

    def test_pick_movie_opens_details_only_and_explicit_recording_returns_exact_slot(self):
        view = self.press('down')
        source = SkinSource(self.case.rows, lambda: False)
        panel = self.home.pick_title(Mock(side_effect=[1, 4])).panel
        self.assertEqual(panel.title, '(B)movie 8')
        self.assertEqual(source.recorded, ())
        reader = Mock(return_value=[dict(local(MOVIE), generation=1)])
        self.assertEqual(self.home.request_sources(panel, source, requested=True, local=reader,
                                                  scope='local', picker=lambda *_: 0), 'accepted')
        reader.assert_called_once_with(MOVIE)
        self.assertEqual(self.home.pick_title(Mock()), RemoteView('busy'))
        callbacks = source.local_callbacks
        callbacks.callback('onAVStarted')()
        callbacks.callback('onPlayBackStopped')()
        self.assertEqual(self.home.take_focus(callbacks), replace(view, card=14))

    def test_filter_and_page_survive_back_and_dialog_cancellation(self):
        self.press('select', 'left', 'down')
        last = self.home.pick_page(lambda *_: 2)
        prompt = Mock(return_value=9)
        self.assertEqual(self.home.pick_title(prompt).panel.title, '(B)show 50')
        prompt.assert_called_once()
        self.assertEqual(len(prompt.call_args.args[0]), 10)
        selected = replace(last, card=9)
        self.assertEqual(self.press('back'), selected)
        with patch.object(self.catalogue, 'preview', side_effect=AssertionError):
            for answer in (None, -1, True, 10, RuntimeError()):
                prompt = Mock(side_effect=[answer])
                self.assertEqual(self.home.pick_title(prompt), selected)
                self.assertEqual(prompt.call_args.args[1], 9)
                self.assertIsNone(self.home.panel)

    def test_stale_display_cannot_replace_private_labels_or_choose_another_row(self):
        first = self.press('down')
        second = self.press('down')
        object.__setattr__(second.window.rows[1], 'cards', (('show', 8, 'Other'),))
        object.__setattr__(second, 'row', 0)
        prompt = Mock(side_effect=[0, 0])
        self.assertEqual(self.home.pick_title(prompt).panel.title, '(B)movie 1')
        self.assertEqual(prompt.call_args.args[0][0], '1 · Movie · (B)movie 1')
        self.assertEqual(self.press('back').row, 1)
        self.assertEqual(self.press('up'), first)

    def test_withdrawal_during_range_blocks_second_dialog_and_nested_input(self):
        self.press('down')
        seen = []

        def withdraw(*_):
            seen.extend([self.home.pick_title(Mock()), self.home.press('right'), self.home.pick_page(Mock())])
            self.catalogue.revoke(4)
            return 1

        prompt = Mock(side_effect=withdraw)
        self.assertEqual(self.home.pick_title(prompt), RemoteView('selection_lost'))
        prompt.assert_called_once()
        self.assertEqual(seen, [RemoteView('busy')] * 3)
        self.assertIsNone(self.home.panel)

    def test_profile_loss_during_cancel_cannot_redisplay_private_cards(self):
        self.press('down')

        def cancel(*_):
            self.case.scope = ('other', 2)

        self.assertEqual(self.home.pick_title(cancel), RemoteView('selection_lost'))
        self.assertIsNone(self.home.panel)

    def test_only_cards_offer_title_choice(self):
        prompt = Mock()
        self.assertEqual(self.home.pick_title(prompt), RemoteView('invalid'))
        self.press('down', 'select')
        self.assertEqual(self.home.pick_title(prompt), RemoteView('invalid'))
        self.home.close()
        self.assertEqual(self.home.pick_title(prompt), RemoteView('closed'))
        prompt.assert_not_called()
