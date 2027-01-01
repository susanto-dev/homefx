"""Retry a single timed-out personal reader from a saved Video result."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_discovery as discovery


class SavedSourceRetryTests(TestCase):
    def setUp(self):
        self.case = case = discovery.WidgetDiscoveryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.source = case.source_menu
        self.menus = []
        self.groups = []
        self.local_rows = []

    def local(self, title):
        self.local_rows = self.case.reader('local', 3_000_000, discovery.FILE)(title)
        return self.local_rows

    def supplied(self, title):
        rows = self.case.reader('supplied', 7_000_000, discovery.MEDIA)(title)
        if self.groups.count('supplied') == 1:
            raise TimeoutError('private')
        return rows

    def choose(self, *answers, **changes):
        replies = iter(answers)

        def select(menu):
            self.menus.append(menu)
            self.case.now += 10_000_000_000
            reply = next(replies)
            return reply() if callable(reply) else reply

        def progress(group):
            self.groups.append(group)
            return True

        options = dict(compact=True, retry_failed=True, picker=select, before_group=progress,
                       local=self.local, supplied=self.supplied,
                       cloud=self.case.reader('cloud', 90_000_000, 'cloud:one'))
        return self.case.discover(**dict(options, **changes))

    def test_back_and_reopen_rechecks_three_groups(self):
        self.assertEqual(self.choose(None, retry_failed=False), 'cancelled')
        self.assertEqual(self.menus[0].retries, ())
        self.assertEqual(self.choose(1, retry_failed=False), 'accepted')
        self.assertEqual(self.source.media_recorded, (discovery.MEDIA,))
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud'] * 2)
        self.assertEqual((len(self.case.reads), self.case.now - 20_000_000_000), (6, 200_000_000))

    def test_retry_then_explicit_new_choice_and_return_to_reordered_movie(self):
        def retry():
            self.case.assert_no_recording()
            self.assertEqual(self.case.discover(), 'busy')
            return 'retry', 0

        self.assertEqual(self.choose(retry, 0), 'accepted')
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud', 'supplied'])
        self.assertEqual((len(self.case.reads), self.case.now - 20_000_000_000), (4, 107_000_000))
        first, final = self.menus
        self.assertEqual(first.retries, ('Retry supplied links',))
        self.assertEqual(first.wait, 'First match in 3 ms · Sources checked in 100 ms')
        self.assertEqual((final.choices, final.retries), (('1. Supplied link',), ()))
        self.assertEqual(final.wait, 'Sources checked in 7 ms · Total including retry: 107 ms')
        self.assertNotIn('private', repr(self.menus))
        self.assertEqual(self.source.waits_ns, {'supplied': 7_000_000})
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), (discovery.MEDIA,)))
        self.assertEqual(self.case.calls, [])
        handle = self.source.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.case.items.reverse()
        fresh = self.case.reopen().widget_list(self.case.ref)
        self.assertEqual(self.source.take_focus(handle, self.case.ref, fresh), 1)
        self.assertIsNone(self.source.take_focus(handle, self.case.ref, fresh))

    def test_early_menu_never_retries_skipped_readers_or_implies_a_selection(self):
        ready = Mock(return_value=0)

        def local(title):
            if self.groups.count('local') == 1:
                raise TimeoutError
            return self.local(title)

        self.assertEqual(self.choose(('retry', 0), None, when_ready=ready, local=local,
                                     supplied=self.case.reader('supplied', 7, discovery.MEDIA)), 'cancelled')
        self.assertEqual(self.groups, ['local', 'supplied', 'local'])
        self.assertEqual((self.menus[0].pending, self.menus[0].retries), (('cloud',), ('Retry local media',)))
        self.assertEqual((self.menus[1].pending, self.menus[1].finish), ((), None))
        ready.assert_called_once()
        self.case.assert_no_recording()

    def test_revoked_grant_in_menu_stops_before_retry(self):
        def revoke():
            self.local_rows.clear()
            return 'retry', 0

        self.assertEqual(self.choose(revoke), 'cancelled')
        self.assertEqual(self.groups, ['local', 'supplied', 'cloud'])
        self.case.assert_no_recording()

    def test_failed_second_pass_never_retries_again(self):
        supplied = Mock(side_effect=TimeoutError)
        self.assertEqual(self.choose(('retry', 0), ('retry', 0), supplied=supplied), 'invalid')
        self.assertEqual(supplied.call_count, 2)
        self.assertEqual((self.menus[1].choices, self.menus[1].retries), ((), ()))
        self.case.assert_no_recording()

    def test_missing_malformed_or_denied_sources_do_not_offer_retry(self):
        self.assertEqual(self.choose(('retry', 0), local=None, supplied=lambda _: [{}],
                                     cloud=Mock(side_effect=PermissionError)), 'invalid')
        self.assertEqual(self.menus[0].retries, ())
        self.case.assert_no_recording()

    def test_range_root_retries_one_timeout_and_preserves_exact_episode(self):
        data, route, origin = self.case.episode_view()
        data.calls.clear()

        def matches(title):
            return [dict(identity=title, fixture=f'/homefx-rehearsal/{i}.mkv', authorized=True, generation=4)
                    for i in range(20)]

        self.assertEqual(self.choose(('retry', 0), 0, local=matches, origin=origin), 'accepted')
        self.assertTrue(self.menus[0].ranges)
        self.assertEqual(self.menus[0].retries, ('Retry supplied links',))
        self.assertEqual(self.menus[1].choices, ('1. Supplied link',))
        self.assertEqual(self.case.reads[-1], ('supplied', origin.identity))
        self.assertEqual(data.calls, [])
        handle = self.source.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        data.pauses.clear()
        data.library.clear()
        fresh = data.library.widget_episodes(*route)
        slot = self.source.take_focus(handle, route, fresh)
        self.assertEqual(fresh['items'][slot]['episode'], origin.identity['episode'])

    def test_withdrawal_at_retry_progress_prevents_fresh_read(self):
        def progress(group):
            self.groups.append(group)
            if len(self.groups) == 4:
                self.case.preferences.save('synthetic-a', [])
            return True

        self.assertEqual(self.choose(('retry', 0), before_group=progress), 'cancelled')
        self.assertEqual((len(self.menus), len(self.case.reads)), (1, 3))
        self.case.assert_no_recording()

    def test_noncompact_or_malformed_opt_in_never_starts_readers(self):
        self.assertEqual(self.choose(compact=False), 'invalid')
        self.assertEqual(self.choose(retry_failed=1), 'invalid')
        self.assertEqual((self.menus, self.case.reads), ([], []))
