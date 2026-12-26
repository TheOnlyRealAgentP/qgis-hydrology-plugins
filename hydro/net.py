"""Downloads that survive bad connections: retries, resume, a check at the end, and errors in plain words. No keys, no sign-in."""
import hashlib
import http.client
import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request

PIECE = 4 << 20                                  # asked for one piece at a time, so Cancel works and a lost connection costs little


class Trouble(Exception):
    """Something the person can understand and act on. The message is shown as it is."""


class Stopped(Exception):
    """The person pressed Cancel."""


class _Failed(Exception):
    def __init__(self, status, text):
        super().__init__(text); self.status, self.text = status, text


def _qgis(url, head, seconds):
    """Through QGIS, so its proxy and certificate settings count."""
    from qgis.core import QgsBlockingNetworkRequest
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest
    r = QNetworkRequest(QUrl.fromEncoded(url.encode())); r.setTransferTimeout(seconds * 1000)
    for k, v in head.items():
        r.setRawHeader(k.encode(), v.encode())
    q = QgsBlockingNetworkRequest(); error = q.get(r, True); reply = q.reply()
    status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) or 0
    if error != QgsBlockingNetworkRequest.ErrorCode.NoError or int(status) >= 400:
        raise _Failed(int(status), q.errorMessage())
    return int(status), bytes(reply.content())


def _plain(url, head, seconds):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'QGIS-Hydrology', **head}), timeout=seconds) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        raise _Failed(e.code, str(e))
    except (OSError, ValueError, http.client.HTTPException) as e:                 # the last one: cut off halfway
        raise _Failed(0, str(e))


def _ask(url, head=None, seconds=40, tries=4, stop=lambda: False):
    try:
        from qgis.core import QgsApplication
        way = _qgis if QgsApplication.instance() else _plain
    except ImportError:
        way = _plain
    for k in range(tries):
        if stop():
            raise Stopped()
        try:
            return way(url, head or {}, seconds)
        except _Failed as e:
            last = e
            if 400 <= e.status < 500 and e.status not in (408, 429):
                break
            for _ in range(5 * 2 ** k if k + 1 < tries else 0):          # wait 1, 2, 4 seconds, still listening for Cancel
                if stop():
                    raise Stopped()
                time.sleep(0.2)
    place = urllib.parse.urlsplit(url).hostname
    if last.status == 0:
        raise Trouble(f'Could not reach {place}. Check the internet connection and try again.')
    if last.status in (403, 404):
        raise Trouble(f'{place} does not have that file.')
    raise Trouble(f'{place} is having trouble (error {last.status}). Try again in a few minutes.')


def get(url, params=None, stop=lambda: False):
    return _ask(url + ('?' + urllib.parse.urlencode(params) if params else ''), stop=stop)[1]


def get_json(url, params=None, stop=lambda: False):
    data = get(url, params, stop)
    try:
        d = json.loads(data)
    except ValueError:
        raise Trouble(f'{urllib.parse.urlsplit(url).hostname} sent something unexpected. Try again in a few minutes.')
    if isinstance(d, dict) and 'error' in d:
        raise Trouble(f'{urllib.parse.urlsplit(url).hostname} could not answer: {d["error"].get("message", "") if isinstance(d["error"], dict) else d["error"]}')
    return d


def size(n):
    return f'{n / 1e9:.1f} GB' if n >= 1e9 else f'{n / 1e6:.0f} MB' if n >= 1e6 else f'{max(n, 1000) / 1e3:.0f} KB'


def have(path, length):
    return os.path.exists(path) and os.path.getsize(path) == length


def save(url, path, length, md5='', add=lambda n: None, stop=lambda: False):
    """Download a file of a known length. A half-finished one goes on where it stopped; a whole one is left alone."""
    if have(path, length):
        add(length); return path
    os.makedirs(os.path.dirname(path), exist_ok=True); part = path + '.part'
    for again in (False, True):
        at = os.path.getsize(part) if os.path.exists(part) else 0
        if at > length:
            os.remove(part); at = 0
        add(at)
        with open(part, 'ab') as f:
            while at < length:
                end = min(at + PIECE, length) - 1
                status, data = _ask(url, {'Range': f'bytes={at}-{end}'}, stop=stop)
                if status == 200:                                      # this server sends the whole file whatever is asked
                    f.seek(0); f.truncate(); add(-at); at = 0
                elif len(data) != end - at + 1:
                    raise Trouble('The download was cut short. Try again: it goes on where it stopped.')
                f.write(data); at += len(data); add(len(data))
                if status == 200:
                    break
        good = os.path.getsize(part) == length
        if good and md5:
            h = hashlib.md5()
            with open(part, 'rb') as f:
                for block in iter(lambda: f.read(1 << 20), b''):
                    h.update(block)
            good = h.hexdigest() == md5
        if good:
            os.replace(part, path); return path
        os.remove(part); add(-at)
        if again:
            raise Trouble(f'{os.path.basename(path)} arrived damaged twice. Try again later.')


def room(folder, needed):
    """Stop before the disk is full, not after."""
    os.makedirs(folder, exist_ok=True); free = shutil.disk_usage(folder).free
    if free < needed * 1.1 + 5e7:
        raise Trouble(f'There is not enough free space: this needs {size(needed)} and {size(free)} is free.')
