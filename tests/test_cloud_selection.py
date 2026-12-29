"""Real-Debrid download decisions using fabricated account reads only."""
import unittest
from unittest.mock import Mock

from tools.cloud_selection import cloud_choice
from tools.personal_sources import choose_source
from test_debrid_readiness import DebridFixture, download_page
from resources.lib.debrid_client import Download

TITLE = dict(kind='episode', show_trakt_id=12, season=2, episode=3)
REFERENCE = 'cloud:42'


class CloudMenu(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.session = self.open().session
        self.confirm = Mock(return_value=(True, True))

    def group(self):
        return cloud_choice(TITLE, self.initial.generation, REFERENCE, session=self.session,
                            cancelled=lambda: False, confirm=self.confirm)

    def menu(self, cloud):
        selected = Mock()
        search = Mock()
        result = choose_source(TITLE, self.initial.generation, local=[], supplied=[], cloud=cloud,
                               picker=lambda labels, *_: 0 if labels else -1, selected=selected,
                               cancelled=lambda: False, current_generation=self.session.current_generation,
                               search=search, reviewed=True, configured=True, enabled=True)
        search.assert_not_called()
        return result, selected

    def test_exact_reference_survives_page_reordering_without_leaking_capability(self):
        self.network.responses.extend([download_page([1, 42], 2), download_page([42, 1], 2)])
        group = self.group()
        self.confirm.assert_called_once_with(TITLE, REFERENCE, 100)
        self.assertNotRegex(repr((group, self.confirm.call_args)), 'cdn.example|synthetic-file')
        result, selected = self.menu(group)
        self.assertEqual(result, 'selected')
        selected.assert_called_once_with(TITLE, self.initial.generation, 'cloud', 'cloud', REFERENCE)
        for sock in self.network.sockets[-2:]:
            self.assertTrue(b''.join(sock.sent).startswith(b'GET /rest/1.0/downloads?'))

    def test_missing_reference_disables_automatic_external_search(self):
        self.network.responses.append(download_page([1], 1))
        group = self.group()
        self.assertIsNone(group)
        self.confirm.assert_not_called()
        result, selected = self.menu(group)
        self.assertEqual(result, 'cancelled')
        selected.assert_not_called()

    def test_disappearing_download_discards_confirmation(self):
        self.network.responses.extend([download_page([42], 1), download_page([], 0)])
        self.assertIsNone(self.group())
        self.confirm.assert_called_once()

    def test_replacement_during_prompt_prevents_second_read(self):
        self.network.responses.append(download_page([42], 1))

        def switch(*_):
            self.login('second')
            return True, True

        self.confirm.side_effect = switch
        self.assertIsNone(self.group())
        self.assertGreater(self.snapshot().generation, self.initial.generation)


class CloudGuards(unittest.TestCase):
    entry = Download('42', 'https://cdn.example/private/42', 'demo.mkv', 123)

    def setUp(self):
        self.session = Mock()
        self.session.current_generation.return_value = 2
        self.session.downloads.return_value = (self.entry,)
        self.title = TITLE.copy()
        self.confirm = Mock(return_value=(True, True))
        self.cancelled = False

    def group(self, reference=REFERENCE):
        return cloud_choice(self.title, 2, reference, session=self.session,
                            cancelled=lambda: self.cancelled, confirm=self.confirm)

    def test_invalid_reference_or_stale_generation_never_reads(self):
        for ref in ('demo.mkv', 'cloud:', 'cloud:42/3', 'https://cdn.example/private/42'):
            self.assertIsNone(self.group(ref))
        self.session.current_generation.return_value = 3
        self.assertIsNone(self.group())
        self.session.downloads.assert_not_called()

    def test_ambiguous_or_nonfixture_data_cannot_reach_prompt(self):
        for rows in ((self.entry, self.entry), (self.entry, None),
                     (Download('42', 'https://other.example/file', 'demo.mkv', 123),)):
            self.session.downloads.return_value = rows
            self.assertIsNone(self.group())
        self.confirm.assert_not_called()

    def test_changed_episode_in_prompt_cannot_approve_original_download(self):
        def approve(metadata, *_):
            metadata['episode'] += 1
            return True, True

        self.confirm.side_effect = approve
        self.assertIsNone(self.group())
        self.assertEqual(self.title, TITLE)
        self.session.downloads.assert_called_once_with()

    def test_dialog_title_reused_during_download_readback_discards_approval(self):
        def downloads():
            if self.confirm.called:
                self.confirm.call_args.args[0].clear()
            return (self.entry,)

        self.session.downloads.side_effect = downloads
        self.assertIsNone(self.group())
        self.assertEqual(self.title, TITLE)
        self.assertEqual(self.session.downloads.call_count, 2)

    def test_both_title_and_rights_require_explicit_approval(self):
        for reply in (None, True, (False, True), (True, 1), (True, False)):
            self.confirm.return_value = reply
            self.assertIsNone(self.group())
        self.assertEqual(self.session.downloads.call_count, 5)

    def test_different_file_same_id_and_late_account_change_are_rejected(self):
        other = Download('42', self.entry.url, 'another.mkv', 123)
        self.session.downloads.side_effect = [(self.entry,), (other,)]
        self.assertIsNone(self.group())
        self.session.downloads.side_effect = None
        self.session.current_generation.side_effect = [2, 2, 2, 3]
        self.assertIsNone(self.group())

    def test_cancel_or_new_episode_during_confirmation_blocks_readback(self):
        for change in (lambda: setattr(self, 'cancelled', True), lambda: self.title.update(episode=4)):
            self.cancelled = False
            self.confirm.side_effect = lambda *_: change() or (True, True)
            self.assertIsNone(self.group())
        self.assertEqual(self.session.downloads.call_count, 2)
