"""Range selection through Home and Search against synthetic personal readers."""
from datetime import datetime, timezone
from unittest import TestCase

import test_skin_source_groups as groups
from test_native_series import row
from test_skin_discovery import HOST
from test_skin_source import EPISODE, MOVIE, local
from tools.skin_episodes import SeriesSnapshot
from tools.source_discovery import DiscoveryTiming


class CompactSourcesTests(TestCase):
    def setUp(self):
        self.case = groups.SourceGroupTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.source = self.case.video._source
        self.now = 0
        self.source._menu._clock = lambda: self.now
        self.files = [local(MOVIE, f'/homefx-rehearsal/film{i}.mkv') for i in range(20)]
        self.links = [local(MOVIE, f'https://media.example/film{i}.mp4') for i in range(20)]
        self.calls = []
        self.views = []

    def reader(self, name, delay, rows):
        def read(title):
            self.calls.append(name)
            self.now += delay * 1_000_000
            if rows is None:
                raise TimeoutError('sensitive')
            return rows
        return read

    def request(self, *responses, **options):
        decisions = iter(responses)

        def prompt(menu):
            self.now += 5_000_000_000
            self.views.append(menu)
            reply = next(decisions)
            return reply() if callable(reply) else reply

        inputs = dict(compact=True, prompt=prompt, group_prompt=None, local=self.reader('local', 4, self.files),
                      supplied=self.reader('supplied', 6, self.links), cloud=self.reader('cloud', 90, None))
        return self.case.request(**dict(inputs, **options))

    def test_home_last_of_forty_uses_one_read_per_group_and_preserves_wait_and_failure(self):
        self.case.open()
        self.case.check_return(self.request(3, 9))
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.source.timing, DiscoveryTiming(4_000_000, 100_000_000, 100_000_000, 100_000_000))
        first, last = self.views
        self.assertTrue(first.ranges)
        self.assertFalse(last.ranges)
        self.assertEqual(first.choices, ('Local file 1 – Local file 10', 'Local file 11 – Local file 20',
                                         'Supplied link 1 – Supplied link 10', 'Supplied link 11 – Supplied link 20'))
        self.assertEqual(last.choices, tuple(f'Supplied link {i}' for i in range(11, 21)))
        for menu in self.views:
            self.assertEqual(menu.notices, ('Could not check RD Cloud',))
            self.assertEqual(menu.wait, 'First match in 4 ms · Sources checked in 100 ms')
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.source.media_recorded, (self.links[-1]['fixture'],))

    def test_last_choice_with_down_and_select_from_the_first_item_of_each_dialog(self):
        self.case.open()
        actions = []

        def last(menu):
            actions.extend(['down'] * (len(menu.choices) - 1))
            actions.append('select')
            return len(menu.choices) - 1

        # A flat menu reaches the same recording without a second prompt.
        self.case.check_return(self.request(prompt=last, compact=False))
        self.assertEqual(len(actions), 40)
        self.case.panel = self.case.tabs.press('select').panel
        actions.clear()
        self.case.check_return(self.request(prompt=last))
        self.assertEqual((actions.count('down'), actions.count('select')), (12, 2))
        self.assertEqual(self.source.media_recorded, (self.links[-1]['fixture'],) * 2)
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'] * 2)

    def test_search_keeps_scoped_reader_and_maps_filtered_visible_index(self):
        self.case.open(402)
        self.links[0] = local(MOVIE, HOST)
        self.case.check_return(self.request(1, 8, group_prompt=lambda _: 1))
        self.assertEqual(self.calls, ['supplied'])
        self.assertEqual(self.views[1].choices[0], 'Supplied link 12')
        self.assertEqual(self.views[1].notices, ('Supplied host links unavailable here (1)',))
        self.assertEqual(self.views[0].notices, self.views[1].notices)
        self.assertEqual(self.source.media_recorded, (self.links[-1]['fixture'],))
        self.assertEqual(self.source.timing.total_ns, 6_000_000)

    def test_small_or_default_menus_keep_one_prompt_and_still_require_a_choice(self):
        self.case.open()
        self.assertEqual(self.request(compact=1), ('invalid', None))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.request(None, compact=False), ('cancelled', None))
        self.files = self.files[:10]
        self.assertEqual(self.request(None, scope='local'), ('cancelled', None))
        self.files = self.files[:1]
        self.case.check_return(self.request(0, scope='local'))
        self.assertEqual([(len(view.choices), view.ranges) for view in self.views],
                         [(40, False), (10, False), (1, False)])

    def test_last_singleton_requires_confirmation_and_invalid_index_never_maps_to_a_source(self):
        self.case.open()
        self.files = self.files[:11]
        for answers, status in (((None,), 'cancelled'), ((1, -1), 'cancelled'), ((2,), 'unavailable'),
                                ((1, 1), 'unavailable'), ((True,), 'unavailable'), ((1, False), 'unavailable')):
            self.views.clear()
            self.assertEqual(self.request(*answers, scope='local'), (status, None))
            self.assertEqual(len(self.views), len(answers))
            self.assertIs(self.case.tabs.active.panel, self.case.panel)
            self.assertEqual(self.source.recorded, ())
        self.case.check_return(self.request(1, 0, scope='local'))
        self.assertEqual(self.views[-1].choices, ('Local file 11',))
        self.assertEqual(self.source.recorded, (self.files[-1]['fixture'],))

    def test_withdrawal_of_unselected_supplied_grant_blocks_second_dialog(self):
        self.case.open(402)

        def withdraw():
            self.links[-1]['authorized'] = False
            return 0

        self.assertIsNone(self.request(withdraw, 0)[1])
        self.assertEqual(len(self.views), 1)
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))

    def test_cancel_during_first_prompt_vetoes_second_prompt_and_nested_input(self):
        self.case.open()
        nested = []

        def cancel():
            nested.append((self.case.tabs.press('back').state, self.case.request()[0]))
            self.case.cancelled = True
            return 0

        self.assertEqual(self.request(cancel, 0), ('cancelled', None))
        self.assertEqual(nested, [('busy', 'busy')])
        self.assertEqual(len(self.views), 1)
        self.assertEqual(self.source.recorded, ())

    def test_home_pin_removed_between_dialogs_no_longer_exposes_choices(self):
        self.case.open()

        def remove():
            self.case.editor.rows.unpin(5)
            return 1

        self.assertIsNone(self.request(remove, 0)[1])
        self.assertEqual(len(self.views), 1)
        self.assertEqual(self.source.recorded, ())

    def test_final_selection_still_checks_its_original_grant(self):
        self.case.open()

        def withdraw():
            self.files[10]['authorized'] = False
            return 0

        self.assertIsNone(self.request(1, withdraw)[1])
        self.assertEqual(len(self.views), 2)
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))

    def test_episode_was_corrected_during_range_dialog(self):
        self.case.open(403)
        view = SeriesSnapshot(*self.case.owner, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        self.assertTrue(self.case.tabs.active.choose_episode(self.case.panel, lambda: view, lambda _: 0))
        self.case.panel = self.case.tabs.active.panel
        self.files = [local(EPISODE, item['fixture']) for item in self.files]

        def correct():
            view.series.clear()
            return 1

        self.assertIsNone(self.request(correct, 0, scope='local')[1])
        self.assertEqual(self.calls, ['local'])
        self.assertEqual(len(self.views), 1)
        self.assertEqual(self.source.recorded, ())
