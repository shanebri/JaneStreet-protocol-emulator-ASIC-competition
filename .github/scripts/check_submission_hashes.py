"""Check that Tiny Tapeout submission views are the qualified release bytes."""
import hashlib
import json
from pathlib import Path
import sys

manifest = json.loads(Path(sys.argv[1]).read_text())
submission = Path(sys.argv[2])
for extension in ('gds', 'lef', 'v'):
    name = f'tt_um_shanebri_top.{extension}'
    actual = hashlib.sha256((submission / name).read_bytes()).hexdigest()
    expected = manifest['files_sha256'][f'layout/{name}']
    if actual != expected:
        raise SystemExit(f'Submission hash mismatch for {name}: {actual} != {expected}')
    print(f'{name} SHA-256 {actual}')
