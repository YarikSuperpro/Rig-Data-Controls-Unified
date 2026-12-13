"""Build matching root/dist install ZIPs. Run: python tools/build_release.py"""
import ast
import hashlib
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'rigsdata_controls_unified'
DEST = ROOT / 'dist' / 'RigDataControlsUnified.zip'
ROOT_ZIP = ROOT / 'RigDataControlsUnified.zip'

def build():
    source = (PACKAGE / '__init__.py').read_text(encoding='utf-8')
    tree = ast.parse(source, filename='__init__.py')
    info = next(ast.literal_eval(node.value) for node in tree.body
                if isinstance(node, ast.Assign) and
                any(isinstance(target, ast.Name) and target.id == 'bl_info'
                    for target in node.targets))
    compile(source, '__init__.py', 'exec')
    version = '.'.join(map(str, info['version']))
    DEST.parent.mkdir(parents=True, exist_ok=True)
    files = [('__init__.py', PACKAGE / '__init__.py'),
             ('assets/logo.png', PACKAGE / 'assets' / 'logo.png')]
    # Keep the license selected by the repository owner with the distributed
    # code. Blender's add-on remains one Python module plus its bundled assets.
    license_path = ROOT / 'LICENSE'
    if license_path.is_file():
        files.append(('LICENSE', license_path))
    for _, path in files:
        if not path.is_file():
            raise FileNotFoundError(f'Required release file is missing: {path.relative_to(ROOT)}')
    with zipfile.ZipFile(DEST, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, path in files:
            # Stable metadata makes rebuilding the same source reproducible.
            entry = zipfile.ZipInfo('rigsdata_controls_unified/' + name,
                                    date_time=(2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, path.read_bytes())
    with zipfile.ZipFile(DEST) as archive:
        assert archive.testzip() is None
    shutil.copyfile(DEST, ROOT_ZIP)
    print(f'Built dist/{DEST.name} — version {version}')
    print(f'Synced {ROOT_ZIP.name} at the repository root')
    print('SHA256:', hashlib.sha256(DEST.read_bytes()).hexdigest())
    return DEST

if __name__ == '__main__':
    build()
