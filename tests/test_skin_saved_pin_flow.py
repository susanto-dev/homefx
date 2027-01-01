"""Carry an explicit saved pin from Search details into one local recording."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_saved_startup as startup
from tools.skin_playlists import Title


class SavedPinFlowTests(TestCase):
    def open(self, *, series=False):
        flow = self.flow = startup.SavedStartupTests()
        self.addCleanup(flow.doCleanups)
        flow.open(search=True, series=series)
        del flow.options['list_id']
        self.case = flow.case
        self.remote = flow.tabs.active
        self.prompt = Mock(return_value=0)
        return flow

    def choose(self, **changes):
        options = dict(self.flow.options, pin_prompt=self.prompt)
        options.update(changes)
        return self.remote.saved_details(self.remote.panel, self.case.home, self.case.restart, **options)

    def resume_and_return(self, *, series=False):
        result = self.choose()
        self.assertEqual(result.state, 'details')
        prefix = 'S1E2 · ' if series else ''
        self.assertEqual(result.panel.progress, prefix + 'Resume at 2:07 · Local')
        self.prompt.assert_called_once()
        labels, = self.prompt.call_args.args
        self.assertEqual(len(labels), 1)
        self.case.read.assert_called_once_with(self.case.video.ref)
        self.flow.start()
        self.assertEqual(self.flow.decide(), ('resume', 127))
        self.flow.land(127)
        self.flow.stop()
        self.prompt.assert_called_once()
        self.assertEqual(self.case.read.call_count, 4)

    def test_movie_and_explicit_episode_each_need_only_one_pin_choice(self):
        for series in (False, True):
            with self.subTest(series=series):
                self.open(series=series)
                self.resume_and_return(series=series)

    def test_plain_redraw_cannot_drop_or_renew_a_saved_pin(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                flow = self.open(series=True)
                panel = self.choose().panel
                if changed:
                    self.case.home.save()
                self.assertEqual(self.remote.refresh_details(panel).state, 'invalid')
                self.assertIs(self.remote.panel, panel)
                self.prompt.assert_called_once()
                flow.start()
                self.assertEqual(flow.decide(), startup.STALE if changed else ('resume', 127))
                if not changed:
                    flow.land(127)
                flow.stop()

    def test_explicit_lookup_alias_returns_to_original_result_then_local_card(self):
        flow = self.open()
        local = flow.tabs.press('back')
        action = flow.tabs.press('down')
        results = (Title('movie', 11, 'Other movie'), Title('movie', 10, 'Movie alias'))
        flow.tabs.press('select', fixture=results)
        flow.card = flow.tabs.press('right')
        self.assertEqual((flow.card.source, flow.card.card), ('trakt', 1))
        self.assertEqual(flow.tabs.press('select').panel.title, 'Movie alias')
        self.resume_and_return()
        self.assertEqual(flow.tabs.press('back'), action)
        self.assertEqual(flow.tabs.press('up'), local)

    def test_cancel_even_a_single_pin_keeps_panel_without_authorizing_startup(self):
        flow = self.open()
        panel = self.remote.panel
        self.prompt.return_value = -1
        with patch.object(self.case.restart, 'read') as checkpoint:
            result = self.choose()
            self.assertEqual(result.state, 'details')
            self.assertIs(result.panel, panel)
            self.assertIs(self.remote.panel, panel)
            self.prompt.assert_called_once()
            flow.start()
            self.assertEqual(flow.decide(), startup.STALE)
            checkpoint.assert_not_called()
        self.case.read.assert_not_called()
        flow.picker.assert_not_called()
        flow.stop()

    def test_a_number_and_a_prompt_are_mutually_exclusive(self):
        self.open()
        original = self.remote.panel
        self.assertEqual(self.choose(list_id=1).state, 'invalid')
        self.assertIs(self.remote.panel, original)
        self.prompt.assert_not_called()
        self.case.read.assert_not_called()

    def test_startup_cannot_substitute_a_different_pin(self):
        flow = self.open()
        self.assertEqual(self.choose().state, 'details')
        flow.start()
        self.case.read.reset_mock()
        self.assertEqual(flow.decide(list_id=2), startup.STALE)
        self.case.read.assert_not_called()
        flow.picker.assert_not_called()
        flow.stop()

    def test_resaving_identical_pins_after_dispatch_retires_the_choice(self):
        flow = self.open()
        self.assertEqual(self.choose().state, 'details')
        flow.start()
        self.case.home.save()
        self.case.read.reset_mock()
        self.assertEqual(flow.decide(), startup.STALE)
        self.case.read.assert_not_called()
        flow.picker.assert_not_called()
        flow.stop()

    def test_back_to_card_and_reopening_details_forgets_the_prior_pin(self):
        flow = self.open()
        self.assertEqual(self.choose().state, 'details')
        self.assertEqual(flow.tabs.press('back'), flow.card)
        flow.tabs.press('select')
        flow.start()
        self.assertEqual(flow.decide(), startup.STALE)
        flow.picker.assert_not_called()
        flow.stop()

    def test_show_details_require_an_episode_before_asking_for_a_pin(self):
        flow = self.open(series=True)
        self.assertEqual(flow.tabs.press('back'), flow.card)
        flow.tabs.press('select')
        self.assertEqual(self.choose().state, 'invalid')
        self.prompt.assert_not_called()
        self.case.read.assert_not_called()
        self.assertTrue(self.remote.choose_episode(self.remote.panel, self.case.series, lambda _: 1))
        self.assertEqual(self.choose().state, 'details')

    def test_nested_keys_and_source_choice_stay_blocked_during_pin_dialog(self):
        flow = self.open()
        seen = []
        source = Mock()

        def select(_):
            seen.append((flow.tabs.press('back').state, self.choose().state,
                         flow.video.request(self.remote.panel, requested=True, prompt=source)))
            return 0

        self.prompt.side_effect = select
        self.assertEqual(self.choose().state, 'details')
        self.assertEqual(seen, [('busy', 'busy', ('busy', None))])
        source.assert_not_called()
        self.case.read.assert_called_once_with(self.case.video.ref)

    def test_last_video_read_cannot_substitute_an_identical_new_layout(self):
        self.open()
        saved = []

        def replace_layout(ref):
            result = self.case.read(ref)
            self.case.home.save()
            saved.append(ref)
            return result

        self.assertEqual(self.choose(read_list=replace_layout).state, 'selection_lost')
        self.assertEqual(saved, [self.case.video.ref])
        self.assertIsNone(self.remote.panel)
