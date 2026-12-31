"""Explicit bounded title choice from one local Search list preview."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_source import MOVIE, local
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource


class PreviewTitlePickerTests(TestCase):
    def open(self, count=20, control=401):
        scope = 'viewer', 4
        self.profile = Mock(return_value=scope)
        titles = tuple(Title('movie', 100 + n, f'Film {n}') for n in range(count - 2))
        titles += (Title('show', 8, 'Same [title]'), Title('movie', 8, 'Same [title]'))
        listing = Playlist(3, 'Collection', 'viewer', True, titles)
        self.catalogue = PlaylistCatalogue(*scope, [listing], self.profile)
        self.rows = HomeRows(self.catalogue)
        self.source = SkinSource(self.rows, lambda: False)
        self.remote = SearchRemote(self.rows)
        self.remote.edit(control, 'Collection')
        self.card = self.remote.flush()
        self.header = self.remote.matching_lists()
        self.preview = self.remote.press('select')
        self.read = self.enterContext(patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview))
        self.profile.reset_mock()

    def test_twenty_visible_cards_two_prompts_one_page_read_and_exact_recording_return(self):
        self.open()
        prompt = Mock(side_effect=[1, 9])
        with patch.object(self.catalogue, '_preview_match', side_effect=AssertionError), \
                patch.object(self.catalogue, 'search_titles', side_effect=AssertionError):
            panel = self.remote.pick_title(prompt).panel
        self.assertEqual((panel.kind, panel.title_id), ('movie', 8))
        self.assertEqual(prompt.call_args_list[0].args, (('Titles 1–10', 'Titles 11–20'), 0))
        labels, focus = prompt.call_args_list[1].args
        self.assertEqual((len(labels), focus), (10, 0))
        self.assertEqual(labels[-2:], ('19 · Series · Same (title)', '20 · Movie · Same (title)'))
        self.read.assert_called_once_with(3, 'all', page=1)
        self.assertEqual(self.profile.call_count, 13)
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.remote.pick_title(prompt).state, 'invalid')
        read = Mock(return_value=[local(MOVIE)])
        self.assertEqual(self.remote.request_sources(panel, self.source, requested=True, local=read,
                                                     scope='local', picker=lambda *_: 0), 'accepted')
        read.assert_called_once_with(MOVIE)
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        restored = self.remote.take_focus(handle)
        self.assertEqual(restored, replace(self.preview, focus=19))
        retry = Mock(side_effect=[1, -1])
        self.assertEqual(self.remote.pick_title(retry), restored)
        self.assertEqual([call.args[1] for call in retry.call_args_list], [1, 9])
        self.assertEqual(self.remote.press('select').panel, panel)
        self.assertEqual(self.remote.press('back'), restored)
        self.assertEqual(self.remote.press('back'), self.header)
        self.assertEqual(self.remote.press('back'), self.card)
        self.assertEqual(self.rows.settings(), ())

    def test_short_filtered_last_page_skips_ranges_and_back_restores_slot(self):
        self.open(25, 402)
        page = self.remote.press('right')
        self.read.reset_mock()
        self.profile.reset_mock()
        prompt = Mock(return_value=3)
        panel = self.remote.pick_title(prompt).panel
        self.assertEqual((panel.kind, panel.title_id), ('movie', 8))
        prompt.assert_called_once()
        self.assertEqual(prompt.call_args.args[0][-1], '4 · Movie · Same (title)')
        self.assertEqual(self.profile.call_count, 11)
        self.assertEqual(self.remote.press('back'), replace(page, focus=3))
        self.read.assert_called_once_with(3, 'movie', page=2)

    def test_single_series_requires_selection_and_only_offers_episode_choice(self):
        self.open(2, 403)
        prompt = Mock(side_effect=[None, 0])
        self.assertEqual(self.remote.pick_title(prompt), self.preview)
        self.read.assert_not_called()
        panel = self.remote.pick_title(prompt).panel
        self.assertEqual(panel.actions, ('Choose episode',))
        self.assertEqual(prompt.call_count, 2)
        self.assertEqual(prompt.call_args.args, (('1 · Series · Same (title)',), 0))

    def test_eleventh_title_is_labelled_and_chosen_in_one_prompt(self):
        self.open(11)
        prompt = Mock(return_value=1)
        self.assertEqual(self.remote.pick_title(prompt).panel.title_id, 8)
        prompt.assert_called_once_with(('Titles 1–10', '11 · Movie · Same (title)'), 0)

    def test_cancel_or_failed_prompt_preserves_find_and_never_reads_another_page(self):
        self.open()
        hit = self.remote.find_title('Same')
        for answers in ([True], [-1], [0, None], [1, 10], [1, RuntimeError()]):
            self.assertEqual(self.remote.pick_title(Mock(side_effect=answers)), hit)
        self.read.assert_not_called()
        self.assertEqual(self.remote.press('select').panel.kind, 'show')
        self.assertEqual(self.remote.press('back'), hit)
        self.assertEqual(self.remote.find_title('Same').focus, 19)

    def test_nested_commands_ignore_input_and_withdrawal_blocks_second_prompt(self):
        self.open()
        seen = []

        def withdraw(*_):
            seen.append(self.remote.press('back').state)
            seen.append(self.remote.pick_title(Mock()).state)
            self.catalogue.revoke(3)
            return 1

        prompt = Mock(side_effect=withdraw)
        self.assertEqual(self.remote.pick_title(prompt).state, 'selection_lost')
        self.assertEqual(seen, ['busy', 'busy'])
        prompt.assert_called_once()
        self.read.assert_not_called()
        self.assertIsNone(self.remote.panel)

    def test_profile_change_during_cancel_cannot_restore_a_private_preview(self):
        self.open()

        def cancel(*_):
            self.profile.return_value = 'other', 5

        self.assertEqual(self.remote.pick_title(cancel).state, 'selection_lost')
        self.assertEqual(self.remote.pick_title(Mock()).state, 'invalid')
        self.read.assert_not_called()
