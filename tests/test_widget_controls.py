"""One Video dialog at a time, including when the other control pumps events."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_resume as resume
from tools.widget_source import WidgetSource
from tools.widget_subtitles import select_subtitle


class WidgetControlsTests(TestCase):
    def setUp(self):
        data = self.data = resume.WidgetResumeTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        data.menu = WidgetSource(4, lambda: False, lambda: 4, account=resume.ACCOUNT, tracks=['eng'])
        data.start(replay=True)

    def test_manual_track_selection_closes_the_startup_resume_window(self):
        data = self.data
        nested = []

        def select(*_):
            nested.append(data.decide())
            return 0

        self.assertEqual(select_subtitle(data.menu, data.handle, select, requested=True), 'selected')
        self.assertEqual(nested, [resume.STALE])
        data.read.assert_not_called()
        self.assertEqual(data.decide(), resume.STALE)
        data.prompt.assert_not_called()
        data.read.assert_not_called()
        self.assertFalse(resume.observe_landing(data.menu, data.handle, 1))

    def test_resume_dialog_cannot_open_another_track_picker(self):
        data = self.data
        picker = Mock(return_value=0)
        nested = []

        def prompt(*_):
            nested.append(select_subtitle(data.menu, data.handle, picker, requested=True))
            return 0

        data.prompt.side_effect = prompt
        self.assertEqual(data.decide(), ('resume', 2400))
        self.assertEqual(nested, ['busy'])
        picker.assert_not_called()
        self.assertEqual(data.menu._local.selected, [])
