"""Retry one failed fixture group under the original Home or Search selection."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

import test_skin_source_groups as groups
from test_native_series import row
from test_skin_discovery import CLOUD, MEDIA
from test_skin_source import EPISODE, FILE, MOVIE, local
from tools.skin_episodes import SeriesSnapshot


class SourceRetryTests(TestCase):
    def setUp(self):
        self.case = groups.SourceGroupTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.source = self.case.video._source
        self.now = 0
        self.source._menu._clock = lambda: self.now
        self.calls = []
        self.views = []

    def reader(self, group, *attempts):
        replies = iter(attempts)

        def read(title):
            self.calls.append((group, title))
            elapsed, fixture = next(replies)
            self.now += elapsed * 1_000_000
            if fixture is None:
                raise TimeoutError('private')
            if type(fixture) is list:
                return fixture
            return [local(title, fixture)]

        return read

    def request(self, *replies, **options):
        answers = iter(replies)

        def choose(menu):
            self.views.append(menu)
            self.now += 10_000_000_000
            answer = next(answers)
            return answer() if callable(answer) else answer

        defaults = dict(group_prompt=None, retry_failed=True, prompt=choose,
                        local=self.reader('local', (4, FILE)), supplied=self.reader('supplied', (6, None), (7, MEDIA)),
                        cloud=self.reader('cloud', (90, CLOUD)))
        return self.case.request(**dict(defaults, **options))

    def test_home_rechecks_only_failed_group_then_requires_choice_and_restores_focus(self):
        self.case.open()
        self.case.check_return(self.request(('retry', 0), 0))
        self.assertEqual(self.calls, [(key, MOVIE) for key in ('local', 'supplied', 'cloud', 'supplied')])
        first, second = self.views
        self.assertEqual(first.choices, ('Local file 1',))
        self.assertEqual(first.retries, ('Retry supplied links',))
        self.assertEqual(first.wait, 'First match in 4 ms · Sources checked in 100 ms')
        self.assertEqual((second.choices, second.retries, second.notices), (('Supplied link 1',), (), ()))
        self.assertEqual(second.wait, 'Sources checked in 7 ms · Total including retry: 107 ms')
        self.assertNotIn('private', repr(self.views))
        self.assertEqual((self.source.timing.manual_calls, self.source.timing.automatic_calls), (0, 0))
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), (MEDIA,)))

    def test_search_second_failed_group_index_and_back_then_fresh_scoped_request(self):
        self.case.open(402)
        self.assertEqual(self.request(('retry', 1), None, local=self.reader('local', (5, None))),
                         ('cancelled', None))
        self.assertEqual(self.views[0].retries, ('Retry local media', 'Retry supplied links'))
        self.assertEqual(self.calls, [(key, MOVIE) for key in ('local', 'supplied', 'cloud', 'supplied')])
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
        self.assertIs(self.case.tabs.active.panel, self.case.panel)
        self.case.check_return(self.request(0, scope='local'))
        self.assertEqual(self.calls[4:], [('local', MOVIE)])
        self.assertEqual(self.views[-1].wait, 'Sources checked in 4 ms')
        self.assertEqual(self.source.recorded, (FILE,))

    def test_scoped_search_shares_original_lock_and_never_repeats_group_prompt(self):
        self.case.open(402)
        observed = []

        def retry():
            observed.append((self.case.tabs.press('back').state, self.case.tabs.active.press('back').state,
                             self.case.request()))
            return 'retry', 0

        self.case.check_return(self.request(retry, 0, group_prompt=self.case.group,
                                            local=self.reader('local', (7, None), (3, FILE))))
        self.case.group.assert_called_once()
        self.assertEqual(observed, [('busy', 'busy', ('busy', None))])
        self.assertEqual(self.calls, [('local', MOVIE)] * 2)
        self.assertEqual(self.source.recorded, (FILE,))

    def test_retry_from_compact_range_has_fresh_range_indices_and_no_old_choices(self):
        self.case.open()
        files = [local(MOVIE, f'/homefx-rehearsal/local{i}.mkv') for i in range(12)]
        links = [local(MOVIE, f'https://media.example/link{i}.mp4') for i in range(13)]
        self.case.check_return(self.request(('retry', 0), 1, 2, compact=True,
                                            local=self.reader('local', (2, files)),
                                            supplied=self.reader('supplied', (3, None), (4, links))))
        first, second, third = self.views
        self.assertTrue(first.ranges and second.ranges)
        self.assertEqual(first.retries, ('Retry supplied links',))
        self.assertEqual((second.retries, third.retries), ((), ()))
        self.assertEqual(second.wait, third.wait)
        self.assertEqual(third.choices[-1], 'Supplied link 13')
        self.assertEqual(self.source.media_recorded, (links[-1]['fixture'],))

    def test_only_one_retry_even_on_repeated_failure_no_fallback_or_implicit_recording(self):
        self.case.open()
        failed = self.reader('supplied', (6, None), (8, None))
        self.assertEqual(self.request(('retry', 0), ('retry', 0), scope='supplied', supplied=failed),
                         ('unavailable', None))
        self.assertEqual(self.calls, [('supplied', MOVIE)] * 2)
        self.assertEqual(self.views[-1].retries, ())
        self.assertEqual(self.views[-1].notices, ('Could not check supplied links',))
        self.assertEqual(self.views[-1].wait, 'Sources checked in 8 ms · Total including retry: 14 ms')
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))

    def test_back_bad_index_missing_reader_and_disabled_option_never_reread(self):
        self.case.open()
        for answer in (None, -1, ('retry', False), ('retry', 1), ('retry', -1), 'retry'):
            self.calls.clear()
            self.assertIsNone(self.request(answer, scope='supplied')[1])
            self.assertEqual(self.calls, [('supplied', MOVIE)])
        self.assertIsNone(self.request(('retry', 0), scope='local', local=None)[1])
        self.assertEqual(self.views[-1].retries, ())
        self.assertIsNone(self.request(('retry', 0), scope='supplied', retry_failed=False)[1])
        self.assertEqual(self.views[-1].retries, ())
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))

    def test_withdrawn_episode_after_first_failure_cannot_be_disclosed_again(self):
        self.case.open(403)
        view = SeriesSnapshot(*self.case.owner, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        self.assertTrue(self.case.tabs.active.choose_episode(self.case.panel, lambda: view, lambda _: 0))
        self.case.panel = self.case.tabs.active.panel

        def withdraw():
            view.series.clear()
            return 'retry', 0

        self.assertIsNone(self.request(withdraw, scope='supplied')[1])
        self.assertEqual(self.calls, [('supplied', EPISODE)])
        self.assertEqual(self.source.media_recorded, ())

    def test_cancel_during_retry_consent_discloses_no_second_title(self):
        self.case.open()

        def shutdown():
            self.case.cancelled = True
            return 'retry', 0

        self.assertEqual(self.request(shutdown, scope='supplied'), ('cancelled', None))
        self.assertEqual(self.calls, [('supplied', MOVIE)])

    def test_empty_retry_never_reuses_a_known_local_result(self):
        self.case.open()
        reader = self.reader('supplied', (1, None), (2, []))
        self.assertEqual(self.request(('retry', 0), supplied=reader), ('empty', None))
        self.assertEqual(self.calls, [(key, MOVIE) for key in ('local', 'supplied', 'cloud', 'supplied')])
        self.assertEqual(len(self.views), 1)
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), ()))
        self.assertIs(self.case.tabs.active.panel, self.case.panel)

    def test_replaced_search_panel_cannot_recheck_a_title(self):
        self.case.open(402)

        def invalidate():
            self.case.tabs.active._panel = None
            return 'retry', 0

        self.assertEqual(self.request(invalidate, scope='supplied'), ('cancelled', None))
        self.assertEqual(self.calls, [('supplied', MOVIE)])

    def test_missing_initial_time_does_not_imply_zero_wait(self):
        self.case.open()
        self.source._menu._clock = Mock(side_effect=[0, -1, 1, 1_000_001])
        self.case.check_return(self.request(('retry', 0), 0, scope='supplied'))
        self.assertEqual(self.views[0].wait, 'Source check time unavailable')
        self.assertEqual(self.views[1].wait, 'Sources checked in 1 ms · Total including retry: unavailable')
