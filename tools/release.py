#!/usr/bin/env python3
# Copyright (c) 2026 Jake James. All rights reserved. See LICENSE.
"""YAK release tool: bump every version field in one go, and check a release is complete.

Usage
  python3 tools/release.py patch "What changed" ["Another point" ["A third"]]
  python3 tools/release.py minor "New feature ..."
  python3 tools/release.py major "Breaking change to saved data or layout ..."
  python3 tools/release.py name Aurora "First Aurora build ..."   # new release name, starts at 0.1.0 (dev)
  python3 tools/release.py final                                     # Aurora 0.1.0 -> Aurora 1.0.0 when merging a new name to main
  python3 tools/release.py check                                     # check only, change nothing (run by GitHub Actions)

What a bump changes (all together, or nothing):
  index.html  <title>, <meta name="version">, <meta name="release">, VERSION and REL, a new CHANGELOG entry
  sw.js       CACHE name (yak-v<VERSION>), so phones pick up the new build

Two numbers move together:
  VERSION  internal semver (update checks, file stamps): MAJOR breaking data/layout, MINOR features, PATCH fixes
  REL      the name people see, e.g. "Ethereal 1.5.1"
Version history: newest first, at most three short bullet points.
"""
import datetime, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
MAX_BULLETS, MAX_BULLET_LEN = 3, 160


def read(f):
    with open(P(f), encoding='utf-8') as h:
        return h.read()


def write(f, s):
    with open(P(f), 'w', encoding='utf-8', newline='') as h:
        h.write(s)


def one(pattern, s, what):
    m = re.findall(pattern, s)
    if len(m) != 1:
        raise SystemExit(f'release: expected exactly one {what}, found {len(m)}')
    return m[0]


def state():
    """Read every version field. Returns a dict, so check() can compare them."""
    s, w = read('index.html'), read('sw.js')
    st = {
        'title': one(r'<title>YAK – ([^<]+)</title>', s, '<title>'),
        'meta_version': one(r'<meta name="version" content="([^"]+)">', s, 'version meta tag'),
        'meta_release': one(r'<meta name="release" content="([^"]+)">', s, 'release meta tag'),
        'VERSION': one(r"const VERSION='([^']+)'", s, 'VERSION constant'),
        'REL': one(r"const VERSION='[^']+',REL='([^']+)'", s, 'REL constant'),
        'cache': one(r"const CACHE = 'yak-v([^']+)';", w, 'sw.js CACHE') if w.strip() else None,
    }
    top = re.search(r"const CHANGELOG=\[\n\{v:'([^']+)'(?:,r:'([^']+)')?,d:'([^']+)',n:\[(.*?)\]\},?\n", s)
    st['log_v'], st['log_r'], st['log_d'], st['log_n'] = (top.groups() if top else (None, None, None, None))
    return s, w, st


def check(quiet=False):
    s, w, st = state()
    errs = []
    v, rel = st['VERSION'], st['REL']
    if not re.fullmatch(r'\d+\.\d+\.\d+', v):
        errs.append(f'VERSION {v!r} is not MAJOR.MINOR.PATCH')
    if not re.fullmatch(r'[A-Z][A-Za-z]+ \d+\.\d+\.\d+', rel):
        errs.append(f'REL {rel!r} should look like "Ethereal 1.5.1"')
    for k, want in (('meta_version', v), ('title', rel), ('meta_release', rel)):
        if st[k] != want:
            errs.append(f'{k} is {st[k]!r} but should be {want!r}')
    if st['log_v'] != v:
        errs.append(f'newest version history entry is {st["log_v"]!r}, not {v!r}')
    if st['log_r'] != rel:
        errs.append(f'newest version history entry is named {st["log_r"]!r}, not {rel!r}')
    if st['log_n'] is not None:
        bullets = re.findall(r"'((?:[^'\\]|\\.)*)'", st['log_n'])
        if not 1 <= len(bullets) <= MAX_BULLETS:
            errs.append(f'newest version history entry has {len(bullets)} bullet points (1 to {MAX_BULLETS} allowed)')
    # sw.js: offline support and reminders (1.3.0 shipped it empty)
    if len(w.strip()) < 2000:
        errs.append(f'sw.js is empty or cut short ({len(w.strip())} characters)')
    else:
        if st['cache'] != v:
            errs.append(f'sw.js CACHE is yak-v{st["cache"]}, should be yak-v{v}')
        for ev in ('install', 'activate', 'fetch', 'message', 'push', 'notificationclick'):
            if f"addEventListener('{ev}'" not in w:
                errs.append(f'sw.js has lost its {ev} handler')
    if "navigator.serviceWorker.register('sw.js')" not in s:
        errs.append('index.html no longer registers sw.js')
    if not s.rstrip().endswith('</html>'):
        errs.append('index.html does not end with </html> (cut short?)')
    # other served files
    try:
        man = json.loads(read('manifest.webmanifest'))
        for ic in man.get('icons', []):
            if not os.path.exists(P(ic['src'])):
                errs.append(f'manifest icon {ic["src"]} is missing')
    except Exception as e:
        errs.append(f'manifest.webmanifest is not valid JSON ({e})')
    for f in ('apple-touch-icon.png', 'icon-192.png', 'icon-512.png'):
        if not os.path.exists(P(f)) or os.path.getsize(P(f)) == 0:
            errs.append(f'{f} is missing or empty')
    wk = read('worker/worker.js')
    if 'export default' not in wk or len(wk) < 2000:
        errs.append('worker/worker.js is empty or cut short')
    if errs:
        print('Release check FAILED:\n  - ' + '\n  - '.join(errs))
        return False
    if not quiet:
        print(f'Release check passed: {rel} (internal {v})')
    return True


def bump(kind, bullets, new_name=None):
    s, w, st = state()
    if not check(quiet=True):
        raise SystemExit('Fix the problems above before bumping (python3 tools/release.py check).')
    if not 1 <= len(bullets) <= MAX_BULLETS and kind != 'final':
        raise SystemExit(f'Give 1 to {MAX_BULLETS} short bullet points for the version history.')
    for b in bullets:
        if len(b) > MAX_BULLET_LEN:
            raise SystemExit(f'Bullet too long ({len(b)} characters, max {MAX_BULLET_LEN}): {b}')
    ma, mi, pa = map(int, st['VERSION'].split('.'))
    name, rv = st['REL'].rsplit(' ', 1)
    ra, ri, rp = map(int, rv.split('.'))
    if kind == 'major':
        ma, mi, pa, ra, ri, rp = ma + 1, 0, 0, ra + 1, 0, 0
    elif kind == 'minor':
        mi, pa, ri, rp = mi + 1, 0, ri + 1, 0
    elif kind == 'patch':
        pa, rp = pa + 1, rp + 1
    elif kind == 'name':  # a new substantial build: new name, 0.1.0 while on dev
        ma, mi, pa, name, ra, ri, rp = ma + 1, 0, 0, new_name, 0, 1, 0
    elif kind == 'final':  # merging a new name to main: 0.x -> 1.0.0, keeps the newest history entry
        if ra != 0:
            raise SystemExit(f'{st["REL"]} is already final.')
        ra, ri, rp = 1, 0, 0
    v, rel = f'{ma}.{mi}.{pa}', f'{name} {ra}.{ri}.{rp}'
    rep = [
        (f'<title>YAK – {st["title"]}</title>', f'<title>YAK – {rel}</title>'),
        (f'<meta name="version" content="{st["VERSION"]}">', f'<meta name="version" content="{v}">'),
        (f'<meta name="release" content="{st["REL"]}">', f'<meta name="release" content="{rel}">'),
        (f"const VERSION='{st['VERSION']}',REL='{st['REL']}'", f"const VERSION='{v}',REL='{rel}'"),
    ]
    for a, b in rep:
        if s.count(a) != 1:
            raise SystemExit(f'release: could not find {a!r} exactly once')
        s = s.replace(a, b)
    esc = lambda t: t.replace('\\', '\\\\').replace("'", "\\'")
    if kind == 'final':
        old = f"{{v:'{st['log_v']}',r:'{st['log_r']}'"
        s = s.replace(old, f"{{v:'{v}',r:'{rel}'", 1)
    else:
        today = datetime.date.today()
        entry = f"{{v:'{v}',r:'{rel}',d:'{today.day} {today:%b %Y}',n:[{','.join(chr(39) + esc(b) + chr(39) for b in bullets)}]}},\n"
        s = s.replace('const CHANGELOG=[\n', 'const CHANGELOG=[\n' + entry, 1)
    w = w.replace(f"const CACHE = 'yak-v{st['cache']}';", f"const CACHE = 'yak-v{v}';", 1)
    write('index.html', s)
    write('sw.js', w)
    if not check(quiet=True):
        raise SystemExit('Bumped, but the check failed: see above.')
    print(f'{st["REL"]} -> {rel}   (internal {st["VERSION"]} -> {v})')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help', 'help'):
        print(__doc__)
    elif a[0] == 'check':
        sys.exit(0 if check() else 1)
    elif a[0] in ('patch', 'minor', 'major'):
        bump(a[0], a[1:])
    elif a[0] == 'name' and len(a) >= 3:
        bump('name', a[2:], a[1])
    elif a[0] == 'final':
        bump('final', [])
    else:
        print(__doc__)
        sys.exit(2)
