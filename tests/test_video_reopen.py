"""Saved Development Video links across explicit synthetic account recovery."""
from test_widget_restart import BASE, SavedListFixture


class VideoReopenTests(SavedListFixture):
    def test_original_row_returns_only_to_its_account_after_failed_refresh(self):
        original = self.directory(self.saved)
        self.assertEqual(len(original['rows']), 237)
        detail = original['rows'][-1]['url']

        # A rejected refresh consumes the grant. Waiting out the cooldown
        # alone cannot restore access or trigger an automatic login.
        self.elapsed = 3580
        rejected = self.directory(self.saved, success=False, limit_path='/oauth/token')
        self.assertEqual(rejected['requests'], [['POST', '/oauth/token']])
        self.elapsed += 150
        self.assert_local_status('login required', 'none active')
        self.assert_blocked_without_network()

        # Unlike local disconnect, explicit replacement preserves choices.
        # Both accounts use list 1 and the same numeric movie identifiers.
        self.account = 'b'
        self.login()
        other = self.directory(self.sources)['rows'][0]['url']
        self.assertNotEqual(other, self.saved)
        replacement = self.directory(other)
        self.assertEqual(replacement['requests'], original['requests'])
        self.assertIn('Private fixture b 236', replacement['rows'][-1]['label'])
        self.assert_foreign_links_blocked(self.saved, detail)

        # Reconnect A without running the list chooser. Each invocation
        # loads the packaged entry point again with the same Kodi profile.
        self.account = 'a'
        connected = self.invoke(BASE + '?action=connect')
        self.assertIn('Connection: authorized.', str(connected['details']))
        self.assertNotIn('select', connected['events'])
        reopened = self.directory(self.saved)
        self.assertEqual(reopened['requests'], original['requests'])
        self.assertEqual(reopened['rows'], original['rows'])
        restored = self.invoke(detail)
        self.assertIn('Private fixture a 236', str(restored['details']))
        self.assertTrue(all(method == 'GET' for method, _ in restored['requests']))
        self.assert_foreign_links_blocked(other, replacement['rows'][-1]['url'])

    def assert_foreign_links_blocked(self, folder, detail):
        stale = self.directory(folder, success=False)
        title = self.invoke(detail)
        self.assertIn('unavailable', str(title['details']))
        for result in (stale, title):
            self.assertTrue(all(method == 'GET' and '/items?' not in path
                                for method, path in result['requests']))
            self.assertNotIn('Private fixture', str(result))
