#!/usr/bin/env python3
"""Merge one built KNS backend into the release manifest."""
import hashlib
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
previous = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
nevra = (out / 'nevra').read_text().strip()
plugin = out / f'kns-backend-{nevra}.so'
data = plugin.read_bytes()
start = data.find(b'org.kde.discover.')
iid = data[start:data.find(b'\x00', start)].decode()
entry = {'file': plugin.name, 'sha256': hashlib.sha256(data).hexdigest(), 'iid': iid}
manifest = {'bug': '524210', 'plugins': {}}
if previous and previous.is_file():
    manifest = json.loads(previous.read_text())
    if manifest.get('bug') != '524210' or not isinstance(manifest.get('plugins'), dict):
        raise SystemExit('Existing workaround manifest is invalid')
manifest['plugins'][nevra] = entry
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
