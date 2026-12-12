"""Validate the staged Qt application before replacing the running installation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pefile


def verify(payload):
    qt = payload / '_internal' / 'PySide6'
    libraries = {p.name.lower() for p in qt.glob('*.dll')}
    for binary in qt.rglob('*'):
        if binary.suffix.lower() not in ('.dll', '.pyd'):
            continue
        with pefile.PE(str(binary), fast_load=True) as pe:
            pe.parse_data_directories(directories=[1, 13])
            for table in ('DIRECTORY_ENTRY_IMPORT', 'DIRECTORY_ENTRY_DELAY_IMPORT'):
                for dependency in getattr(pe, table, ()):
                    name = dependency.dll.decode('ascii').lower()
                    if name.startswith('qt6') and name not in libraries:
                        raise RuntimeError(f'{binary.name} requires missing {name}')
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / 'result.json'
        subprocess.run([str(payload / 'Blackout tracker.exe'), '--self-test', str(report)],
                       env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                       check=True, timeout=45, creationflags=subprocess.CREATE_NO_WINDOW)
        result = json.loads(report.read_text(encoding='utf-8'))
        if not all(result.get(k) for k in ('ok', 'frozen', 'qt_widgets', 'sound_assets')):
            raise RuntimeError(f'Portable self-test failed: {result}')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve())
