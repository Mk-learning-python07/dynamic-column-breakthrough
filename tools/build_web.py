"""Assemble the browser build in dist-web/: the same bt.html and static/ files as the desktop app, plus the C engine
as WebAssembly (web/engine), its Web Worker (web/worker.js) and web/bt_web.js, which answers the page's /api/ calls
in the browser. Serve dist-web/ with any static web server (a module worker cannot start from file://).
  python tools/build_web.py [--wasm] [--pack]
     --wasm rebuilds web/engine/bt_core.wasm first (needs zig: pip install ziglang)
     --pack also writes web-site.tar.gz (the site for publish-web.sh to push from anywhere, e.g. a Codespace)
"""
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'dist-web')


def run(*cmd):
    subprocess.run(cmd, cwd=ROOT, check=True)


if '--wasm' in sys.argv or not os.path.exists(os.path.join(ROOT, 'web', 'engine', 'bt_core.wasm')):
    run('bash', 'core/build_wasm.sh')
run(sys.executable, 'tools/gen_web_data.py', '--check')
if os.path.exists(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)
for d in ('static', 'vendor'):
    shutil.copytree(os.path.join(ROOT, d), os.path.join(OUT, d))
os.makedirs(os.path.join(OUT, 'web', 'engine'))
for f in ('bt_web.js', 'worker.js'):
    shutil.copy2(os.path.join(ROOT, 'web', f), os.path.join(OUT, 'web', f))
for f in sorted(os.listdir(os.path.join(ROOT, 'web', 'engine'))):
    if f.endswith(('.js', '.wasm')):
        shutil.copy2(os.path.join(ROOT, 'web', 'engine', f), os.path.join(OUT, 'web', 'engine', f))
html = open(os.path.join(ROOT, 'bt.html'), encoding='utf-8').read()
html = re.sub(r'(href|src)="/(static|vendor)/', r'\1="\2/', html)          # relative, so any sub-path works
head = html.index('<head>') + len('<head>')
html = html[:head] + '\n<script src="web/bt_web.js"></script>' + html[head:]
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8', newline='\n').write(html)
import hashlib
h = hashlib.sha256()
for r, _, fs in sorted(os.walk(OUT)):
    for f in sorted(fs):
        h.update(os.path.relpath(os.path.join(r, f), OUT).encode()); h.update(open(os.path.join(r, f), 'rb').read())
VER = h.hexdigest()[:10]
# cache-busting: every script, stylesheet, module import and the .wasm carry ?v=<content hash>, so a browser
# holding an older build never mixes old and new files after an update
p = os.path.join(OUT, 'index.html')
s = open(p, encoding='utf-8').read()
s = re.sub(r'((?:src|href)="(?:static|vendor|web)/[^"?]+\.(?:js|css))"', rf'\1?v={VER}"', s)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
for r, _, fs in os.walk(os.path.join(OUT, 'web')):
    for f in fs:
        if f.endswith('.js'):
            p = os.path.join(r, f)
            s = open(p, encoding='utf-8').read()
            s = re.sub(r"(['\"])((?:\./|web/)[\w/.-]+\.(?:js|wasm))\1", rf"\1\2?v={VER}\1", s)
            open(p, 'w', encoding='utf-8', newline='\n').write(s)
open(os.path.join(OUT, '.nojekyll'), 'w').close()
open(os.path.join(OUT, 'build.txt'), 'w').write(f"{re.search(r'APP_VERSION = \"([^\"]+)\"', open(os.path.join(ROOT, 'static', 'js', '01-constants.js'), encoding='utf-8').read()).group(1)} {VER}\n")
n = sum(len(fs) for _, _, fs in os.walk(OUT))
size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(OUT) for f in fs)
if '--pack' in sys.argv:
    import tarfile
    pack = os.path.join(ROOT, 'web-site.tar.gz')
    with tarfile.open(pack, 'w:gz') as tf:
        for r, _, fs in sorted(os.walk(OUT)):
            for f in sorted(fs):
                full = os.path.join(r, f)
                tf.add(full, arcname=os.path.relpath(full, OUT))
    print(f"packed {pack} ({os.path.getsize(pack) / 1e6:.1f} MB): bash publish-web.sh web-site.tar.gz")
print(f"built dist-web/ build {VER} ({n} files, {size / 1e6:.1f} MB): serve it, e.g.  python -m http.server -d dist-web 8090")
