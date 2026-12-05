"""Offline integrity check. Run: python verify_brand.py [branding/fileunfold/v1]."""
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else pathlib.Path(__file__).resolve().parent/'branding/fileunfold/v1'
m=json.loads((root/'MANIFEST.sha256.json').read_text())['files']
actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}-{'MANIFEST.sha256.json'}
assert actual==set(m), f'Missing: {set(m)-actual}; unexpected: {actual-set(m)}'
for name,expected in m.items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==expected, f'Hash mismatch: {name}'
print(f'PASS: {len(m)} files')
