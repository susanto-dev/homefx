"""Offline portability audit. Run python3 -m tools.platform_readiness from the checkout.

Check declared add-on contracts separately from simulated private storage
prerequisites. Never open a Kodi profile, change permissions or contact a service.
"""
import json
import sys
from types import SimpleNamespace

from tools.package import ROOT, _regular_source, parse_manifest, valid_python_entry

_ADDONS = ROOT / 'addons'
sys.path.insert(0, str(_ADDONS / 'plugin.video.homefx'))
from resources.lib import readiness

_CONTRACTS = {
    'plugin.video.homefx': ('xbmc.python.pluginsource', 'video'),
    'plugin.video.homefx.development': ('xbmc.python.pluginsource', 'video'),
    'script.homefx.development': ('xbmc.python.script', 'executable'),
    'repository.homefx': ('xbmc.addon.repository', None),
}


def manifests(addons=_ADDONS):
    """Reject platform filters, skin dependencies and additional startup extensions."""
    if {p.parent.name for p in addons.glob('*/addon.xml')} != set(_CONTRACTS):
        raise ValueError('unexpected manifest inventory')
    result = {}
    for name, (point, provides) in _CONTRACTS.items():
        path = addons / name / 'addon.xml'
        _regular_source(path)
        with path.open('rb') as stream:
            root = parse_manifest(stream.read(1024 * 1024 + 1))
        main = root.find(f"extension[@point='{point}']")
        metadata = root.findall("extension[@point='xbmc.addon.metadata']")
        if (root.tag != 'addon' or root.get('id') != name or main is None
                or len(root.findall('extension')) != 2 or len(metadata) != 1
                or len(metadata[0].findall('platform')) != 1 or metadata[0].findtext('platform') != 'all'
                or len(metadata[0].find('platform'))):
            raise ValueError(f'invalid platform or extension for {name}')
        requires = root.findall('requires')
        if provides:
            if (len(requires) != 1 or len(requires[0]) != 1 or requires[0][0].tag != 'import'
                    or requires[0][0].attrib != {'addon': 'xbmc.python', 'version': '3.0.1'}
                    or len(requires[0][0]) or not valid_python_entry(main, point, provides)):
                raise ValueError(f'invalid API dependency or entry point for {name}')
        elif (requires or main.attrib != {'point': point} or len(main) != 1
              or main[0].tag != 'dir' or main[0].get('minversion') != '21.0.0'):
            raise ValueError('invalid repository prerequisites')
        result[name] = dict(platform='all', entry=point, requires='xbmc.python 3.0.1' if provides else 'Kodi 21+')
    return result


def _storage(os_name, fchmod, sqlite):
    # Use the shipped preflight with only fabricated local capabilities.
    def importer(module):
        if module == 'sqlite3' and sqlite:
            return SimpleNamespace(sqlite_version_info=(3, 45, 1))
        raise ImportError()

    report = readiness.report(None, None, None, importer=importer,
                              os_name=os_name, private_file_mode=fchmod)
    if 'POSIX private-store prerequisites: unavailable' in report.splitlines():
        return 'blocked by private file prerequisites'
    if 'POSIX private-store prerequisites: available' not in report.splitlines():
        raise ValueError('missing file prerequisite result')
    if 'SQLite version: unavailable' in report.splitlines():
        return 'blocked by missing SQLite'
    if 'SQLite version: 3.45.1' not in report.splitlines():
        raise ValueError('missing SQLite result')
    return 'requires profile permission and SQLite transaction checks'


def audit():
    return {
        'source_manifests': manifests(),
        'simulated_private_storage': {
            'Android or Linux with POSIX, fchmod and SQLite': _storage('posix', True, True),
            'POSIX without fchmod': _storage('posix', False, True),
            'POSIX without SQLite': _storage('posix', True, False),
            'Windows with SQLite': _storage('nt', False, True),
        },
        'device_verified': False,
    }


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
