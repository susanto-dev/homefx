"""Retry a failed group from an open compact page without replaying other readers."""
from unittest import TestCase

import test_skin_source_retry as retry
from test_skin_source import MOVIE, local


class PageRetryTests(TestCase):
    def open(self, *, search=False):
        case = retry.SourceRetryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        if search:
            case.case.open(402)
        else:
            case.case.open()
        files = [local(MOVIE, f'/homefx-rehearsal/local{i}.mkv') for i in range(20)]
        self.options = dict(compact=True, local=case.reader('local', (4, files), (4, files)),
                            supplied=case.reader('supplied', (6, None), (7, retry.MEDIA)))
        return case

    def test_home_page_retry_instead_of_back_and_reopen_needs_one_fresh_reader(self):
        before = self.open()
        self.assertEqual(before.request(0, None, **self.options), ('cancelled', None))
        self.assertEqual(before.views[-1].retries, ())
        before.case.check_return(before.request(2, 0, **self.options))
        self.assertEqual([group for group, _ in before.calls], ['local', 'supplied', 'cloud'] * 2)
        self.assertEqual((len(before.views), before.now), (4, 40_201_000_000))

        case = self.open()
        case.case.check_return(case.request(0, ('retry', 0), 0, retry_on_page=True, **self.options))
        self.assertEqual([group for group, _ in case.calls], ['local', 'supplied', 'cloud', 'supplied'])
        self.assertEqual((len(case.views), case.now), (3, 30_107_000_000))
        self.assertEqual(case.views[1].retries, ('Retry supplied links',))
        fresh = case.views[-1]
        self.assertEqual((fresh.choices, fresh.retries), (('Supplied link 1',), ()))
        self.assertEqual(fresh.wait, 'Sources checked in 7 ms · Total including retry: 107 ms')
        self.assertEqual(case.source.media_recorded, before.source.media_recorded)
        self.assertEqual(case.source.recorded, ())

    def test_corrected_search_page_never_retries_skipped_cloud_or_selects_implicitly(self):
        case = self.open(search=True)
        links = [local(MOVIE, f'https://media.example/link{i}.mp4') for i in range(20)]
        result = case.request(0, ('range', 0), ('retry', 0), None, compact=True, retry_on_page=True,
                              ready_prompt=lambda _: 0, finish_on_page=True,
                              local=case.reader('local', (4, None), (5, retry.FILE)),
                              supplied=case.reader('supplied', (6, links)))
        self.assertEqual(result, ('cancelled', None))
        self.assertEqual([group for group, _ in case.calls], ['local', 'supplied', 'local'])
        corrected, fresh = case.views[-2:]
        self.assertEqual((corrected.retries, corrected.finish), (('Retry local media',), 'Finish checking'))
        self.assertEqual((fresh.choices, fresh.retries, fresh.finish), (('Local file 1',), (), None))
        self.assertEqual((case.source.media_recorded, case.source.recorded), ((), ()))

    def test_failed_retry_drops_old_choices_and_cannot_retry_again(self):
        case = self.open()
        self.options['supplied'] = case.reader('supplied', (6, None), (7, None))
        result = case.request(0, ('retry', 0), ('retry', 0), retry_on_page=True, **self.options)
        self.assertEqual(result, ('unavailable', None))
        self.assertEqual([group for group, _ in case.calls], ['local', 'supplied', 'cloud', 'supplied'])
        self.assertEqual((case.views[-1].choices, case.views[-1].retries), ((), ()))
        self.assertEqual((case.source.media_recorded, case.source.recorded), ((), ()))

    def test_shutdown_during_page_reply_stops_before_another_read(self):
        case = self.open()

        def cancel():
            case.case.cancelled = True
            return 'retry', 0

        self.assertEqual(case.request(1, cancel, retry_on_page=True, **self.options), ('cancelled', None))
        self.assertEqual([group for group, _ in case.calls], ['local', 'supplied', 'cloud'])

    def test_invalid_options_never_read_and_unoffered_indices_never_retry(self):
        case = self.open()
        for options in (dict(compact=False), dict(retry_failed=False), dict(retry_on_page=1)):
            result = case.request(**dict(dict(compact=True, retry_on_page=True), **options))
            self.assertEqual(result, ('invalid', None))
        self.assertEqual(case.calls, [])
        self.assertEqual(case.request(0, ('retry', 1), retry_on_page=True, **self.options), ('unavailable', None))
        self.assertEqual([group for group, _ in case.calls], ['local', 'supplied', 'cloud'])
