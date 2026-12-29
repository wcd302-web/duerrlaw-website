#!/usr/bin/env python3
"""Keep search engines up to date.
  search_update.py sitemap         before committing: date the changed pages in sitemap.xml
  search_update.py notify OLD NEW  after a push: wait until the changed pages are live, then
                                   tell IndexNow (Bing and others). Add --dry-run to only print.
Google has no such service for ordinary pages; it reads the dates in sitemap.xml."""
import datetime, json, re, subprocess, sys, time, urllib.error, urllib.request

BASE = 'https://duerrlawpc.com/'
KEY = '2465a905ca33066890350280a1cd6361'  # public by design: also served as KEY.txt


def git(*a):
    return subprocess.run(['git', '-c', 'core.quotepath=off', *a], check=True, capture_output=True, text=True).stdout


def url(path):
    if path == 'index.html':
        return BASE
    return BASE + path[:-len('index.html')] if path.endswith('/index.html') else None


def sitemap():
    changed = set(git('diff', '--name-only', 'HEAD').split('\n')) | set(git('ls-files', '-o', '--exclude-standard').split('\n'))
    x, today = open('sitemap.xml', encoding='utf-8').read(), datetime.date.today().isoformat()
    for p in sorted(changed):
        u = url(p)
        if u:
            x, n = re.subn(r'<url><loc>%s</loc>(<lastmod>[^<]*</lastmod>)?' % re.escape(u),
                           '<url><loc>%s</loc><lastmod>%s</lastmod>' % (u, today), x)
            print('dated' if n else 'not in sitemap', u)
    open('sitemap.xml', 'w', encoding='utf-8').write(x)


def fetch(u):
    try:
        with urllib.request.urlopen(u + '?check=%d' % time.time(), timeout=15) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError):
        return None


def notify(old, new, dry):
    if not old.strip('0'):
        old = new + '~1'
    listed = set(re.findall(r'<loc>([^<]+)</loc>', open('sitemap.xml', encoding='utf-8').read()))
    urls, waiting = [], {}
    for line in git('diff', '--no-renames', '--name-status', old, new).splitlines():
        status, path = line.split('\t', 1)
        u = url(path)
        if u and (status == 'D' or u in listed):
            urls.append(u)
            if status != 'D':
                waiting[u] = open(path, 'rb').read()
    if not urls:
        return print('No listed pages changed; nothing to send.')
    print('\n'.join(urls))
    if dry:
        return
    end = time.time() + 480
    while waiting and time.time() < end:
        waiting = {u: b for u, b in waiting.items() if fetch(u) != b}
        if waiting:
            time.sleep(10)
    if waiting:
        print('::warning::Not confirmed live yet: ' + ', '.join(waiting))
    body = json.dumps({'host': 'duerrlawpc.com', 'key': KEY, 'keyLocation': BASE + KEY + '.txt', 'urlList': urls}).encode()
    req = urllib.request.Request('https://api.indexnow.org/indexnow', body, {'Content-Type': 'application/json; charset=utf-8'})
    with urllib.request.urlopen(req, timeout=30) as r:  # an error status raises and fails the run
        print('IndexNow accepted %d page(s): HTTP %d' % (len(urls), r.status))


if sys.argv[1] == 'sitemap':
    sitemap()
else:
    notify(sys.argv[2], sys.argv[3], '--dry-run' in sys.argv)
