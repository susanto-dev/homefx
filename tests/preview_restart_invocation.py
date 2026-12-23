"""Run a single current-build Preview invocation against a temporary demo profile."""
import json
from pathlib import Path
import runpy
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit


def main():
    root, profile = map(Path, sys.argv[1:])
    options = json.load(sys.stdin)
    target = urlsplit(options['target'])
    check = unittest.TestCase()
    check.assertEqual((target.scheme, target.netloc, target.path, target.fragment),
                      ('plugin', 'plugin.video.homefx', '/', ''))
    # Bind the regular package before test_adapter puts the source tree on its path.
    sys.path.insert(0, str(root))
    import resources.lib
    check.assertTrue(Path(resources.lib.__file__).is_relative_to(root))
    with patch.object(sys, 'path', [*sys.path, str(Path(__file__).parent)]):
        from test_adapter import ListItem

    result = dict(rows=[], ends=[], messages=[], notifications=[], selections=[], refreshes=0)

    class Addon:
        def getAddonInfo(self, key):
            return {'profile': str(profile), 'path': str(root)}[key]

    class Dialog:
        def ok(self, title, text):
            result['messages'].append(text)

        def notification(self, title, text):
            result['notifications'].append(text)

        def yesno(self, title, text):
            return options.get('confirm', False)

        def multiselect(self, title, labels, preselect):
            result['selections'].append(dict(labels=labels, preselect=preselect))
            return options.get('choice')

    def execute(command):
        check.assertEqual(command, 'Container.Refresh')
        result['refreshes'] += 1

    def add(handle, url, item, folder):
        check.assertEqual(handle, 1)
        result['rows'].append(dict(url=url, label=item.label, folder=folder, actions=dict(item.menu),
                                   title=item.tag.values.get('title'), playcount=item.tag.values.get('playcount')))
        return True

    def end(handle, succeeded, cacheToDisc=True):
        check.assertEqual(handle, 1)
        result['ends'].append([succeeded, cacheToDisc])

    sys.modules.update(
        xbmcaddon=SimpleNamespace(Addon=Addon), xbmcvfs=SimpleNamespace(translatePath=lambda path: path),
        xbmc=SimpleNamespace(executebuiltin=execute), xbmcgui=SimpleNamespace(Dialog=Dialog, ListItem=ListItem),
        xbmcplugin=SimpleNamespace(addDirectoryItem=add, endOfDirectory=end, SORT_METHOD_NONE=0,
                                   setPluginCategory=lambda *_: None, setContent=lambda *_: None,
                                   addSortMethod=lambda *_: None))
    sys.argv = ['plugin://plugin.video.homefx/', '1', '?' + target.query]
    runpy.run_path(str(root / 'default.py'), run_name='__main__')
    for name, module in sys.modules.items():
        if name.startswith('resources.'):
            check.assertTrue(Path(module.__file__).is_relative_to(root))
    json.dump(result, sys.stdout)


if __name__ == '__main__':
    with patch.object(socket, 'socket', side_effect=AssertionError) as network, \
            patch.object(socket, 'getaddrinfo', side_effect=AssertionError) as dns:
        main()
        network.assert_not_called()
        dns.assert_not_called()
