"""Data-only source integrity utilities. No PHP or downloaded build code execution."""
import bz2
import errno
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


# Per file, including retries, redirects, DNS, hashing and Ubuntu fallback.
# Large retained archives fit comfortably; the cap is NOT a bundle-wide cap.
DOWNLOAD_SECONDS = 900
DOWNLOAD_BYTES = 1024 * 1024 * 1024
DOWNLOAD_ATTEMPTS = 4


def _transfer(url, path, expected, expected_size, max_bytes, socket_timeout, existing):
    """One attempt in a killable stdlib worker; never promote or log responses."""
    path = Path(path)
    try:
        if existing:
            if path.is_symlink() or not path.is_file():
                return {'error': 'Invalid existing source file'}
            size = path.stat().st_size
            if size > max_bytes or (expected_size is not None and size != expected_size):
                return {'error': 'Source size mismatch/limit'}
            digest = sha256(path)
        else:
            request = urllib.request.Request(url, headers={'User-Agent': 'Chaptarr-source-delivery/1'})
            with urllib.request.urlopen(request, timeout=socket_timeout) as response, path.open('xb') as out:
                length = response.headers.get('Content-Length')
                length = int(length) if length is not None else None
                if length is not None and (length < 0 or length > max_bytes or
                        (expected_size is not None and length != expected_size)):
                    return {'error': 'Declared source size mismatch/limit'}
                size = 0
                digest = hashlib.sha256()
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes or (expected_size is not None and size > expected_size):
                        return {'error': 'Source size limit'}
                    out.write(chunk)
                    digest.update(chunk)
                if (length is not None and size != length) or (expected_size is not None and size != expected_size):
                    return {'error': 'Incomplete transfer', 'retry': True}
                digest = digest.hexdigest()
        if expected and digest != expected:
            return {'error': 'Checksum mismatch'}
        return {'sha256': digest, 'size': size}
    except urllib.error.HTTPError as error:
        error.close()
        return {'error': 'HTTP ' + str(error.code), 'http': error.code,
                'retry': error.code == 429 or 500 <= error.code < 600}
    except Exception as error:
        # No exception strings, URLs returned by redirects, headers or bodies.
        reason = error.reason if isinstance(error, urllib.error.URLError) else error
        transient = isinstance(reason, (TimeoutError, ConnectionError, http.client.IncompleteRead,
                                       http.client.RemoteDisconnected, ssl.SSLEOFError)) or (
            isinstance(reason, OSError) and reason.errno in
            (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ETIMEDOUT, errno.ECONNRESET,
             errno.ECONNABORTED, errno.ECONNREFUSED, errno.EPIPE)) or (
            isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN)
        return {'error': 'Transient source transport failure' if transient else 'Source transfer failed',
                'retry': transient}


def _attempt(arguments, remaining):
    # A socket timeout alone cannot bound DNS, redirects or slow-drip responses.
    # subprocess.run kills AND reaps this worker on timeout, before temp cleanup.
    try:
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve())],
                                input=json.dumps(arguments), text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=remaining, check=True)
    except subprocess.TimeoutExpired:
        raise ValueError('Source download total deadline exceeded') from None
    except subprocess.CalledProcessError:
        raise ValueError('Source download worker failed') from None
    return json.loads(result.stdout)


def _public_url(url):
    parts = urllib.parse.urlsplit(url)
    # Collectors only use public sources. Strip userinfo, query and fragment
    # defensively, and JSON-escape diagnostics; never log redirected URLs.
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc.rsplit('@', 1)[-1], parts.path, '', ''))


def download(url, path, expected=None, **options):
    try:
        return _download(url, path, expected, **options)
    except Exception as error:
        print('Source download failed: ' + json.dumps(_public_url(url)) +
              ' (' + type(error).__name__ + ')', file=sys.stderr, flush=True)
        raise


def _download(url, path, expected=None, *, expected_size=None, max_bytes=DOWNLOAD_BYTES,
             total_timeout=DOWNLOAD_SECONDS, socket_timeout=60, deadline=None):
    end = min(deadline, time.monotonic() + total_timeout) if deadline is not None else time.monotonic() + total_timeout
    if max_bytes <= 0 or total_timeout <= 0 or socket_timeout <= 0 or (expected_size is not None and
            (expected_size < 0 or expected_size > max_bytes)):
        raise ValueError('Invalid source size/time bound')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = os.path.lexists(path)
    with tempfile.TemporaryDirectory(prefix='.' + path.name + '-', dir=path.parent) as directory:
        temporary = Path(directory) / 'download'
        for attempt in range(DOWNLOAD_ATTEMPTS):
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise ValueError('Source download total deadline exceeded')
            result = _attempt([url, str(path if existing else temporary), expected, expected_size,
                               max_bytes, socket_timeout, existing], remaining)
            if time.monotonic() >= end:
                raise ValueError('Source download total deadline exceeded')
            if 'error' not in result:
                if not existing:
                    # Atomic no-clobber promotion; a concurrent destination wins.
                    os.link(temporary, path)
                return {'url': url, **result}
            temporary.unlink(missing_ok=True)
            if existing or not result.get('retry') or attempt == DOWNLOAD_ATTEMPTS - 1:
                if 'http' in result or result.get('retry'):
                    raise urllib.error.URLError(result['error'])
                raise ValueError(result['error'])
            delay = 2 ** (attempt + 1)
            if end - time.monotonic() <= delay:
                raise ValueError('Source download total deadline exceeded')
            time.sleep(delay)


def safe_name(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts or '\\' in name:
        raise ValueError('Unsafe archive path')
    return name


def contained_path(root, name):
    """Validate relative component paths before any read; no symlink traversal."""
    safe_name(name)
    root = Path(root)
    path = root
    if root.is_symlink():
        raise ValueError('Unsafe source symlink')
    for part in PurePosixPath(name).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError('Unsafe source symlink')
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Unsafe source path')
    return path


def verify_manifest(root, manifest, inventory):
    if manifest.get('schema') != 1 or manifest.get('inventory') != inventory:
        raise ValueError('Exact-image package inventory mismatch')
    if not manifest.get('files'):
        raise ValueError('Empty source manifest')
    root = Path(root)
    entries = list(root.rglob('*'))
    if any(p.is_symlink() for p in entries):
        raise ValueError('Source bundle must not contain symlinks')
    actual = {str(p.relative_to(root)) for p in entries if p.is_file()
              and p != root / 'source-manifest.json'}
    if actual != set(manifest['files']):
        raise ValueError('Source manifest file coverage mismatch')
    for name, expected in manifest['files'].items():
        safe_name(name)
        path = root / name
        if not path.is_file() or sha256(path) != expected:
            raise ValueError('Missing/altered source material: ' + name)


def parse_dsc(text, name, version):
    import re
    def field(key):
        match = re.search(r'^' + key + r': (.+)$', text, re.M)
        return match[1] if match else None
    if field('Source') != name or field('Version') != version:
        raise ValueError('Source package identity mismatch')
    section = re.search(r'^Checksums-Sha256:\n((?:[ \t].+\n)+)', text, re.M)
    if not section:
        raise ValueError('Missing SHA256 source checksums')
    files = []
    for line in section[1].splitlines():
        checksum, size, filename = line.split()
        safe_name(filename)
        if '/' in filename or not re.fullmatch('[0-9a-f]{64}', checksum):
            raise ValueError('Invalid source checksum entry')
        files.append((filename, checksum, int(size)))
    if not files:
        raise ValueError('Empty source package')
    return files


def phar_files(data):
    """Read PHAR entries without unserializing metadata or executing its stub."""
    try:
        pos = data.index(b'__HALT_COMPILER();') + len(b'__HALT_COMPILER();')
        pos = data.index(b'?>', pos) + 2
        if data[pos:pos+2] == b'\r\n':
            pos += 2
        elif data[pos:pos+1] == b'\n':
            pos += 1
        length = struct.unpack_from('<I', data, pos)[0]
        pos += 4
        end = pos + length
        count = struct.unpack_from('<I', data, pos)[0]
        pos += 10
        alias = struct.unpack_from('<I', data, pos)[0]
        pos += 4 + alias
        metadata = struct.unpack_from('<I', data, pos)[0]
        pos += 4 + metadata
        entries = []
        for _ in range(count):
            size = struct.unpack_from('<I', data, pos)[0]
            pos += 4
            name = safe_name(data[pos:pos+size].decode())
            pos += size
            size, stamp, compressed, crc, flags, meta = struct.unpack_from('<IIIIII', data, pos)
            pos += 24 + meta
            entries.append((name, size, compressed, crc, flags))
        if pos != end:
            raise ValueError('PHAR manifest length')
        result = {}
        for name, size, compressed, crc, flags in entries:
            raw = data[pos:pos+compressed]
            pos += compressed
            if flags & 0x1000:
                raw = zlib.decompress(raw, -15)
            elif flags & 0x2000:
                raw = bz2.decompress(raw)
            if name in result or len(raw) != size or zlib.crc32(raw) != crc:
                raise ValueError('PHAR entry integrity: ' + name)
            result[name] = raw
        return result
    except (struct.error, UnicodeDecodeError, IndexError) as error:
        raise ValueError('Invalid PHAR') from error


if __name__ == '__main__':
    print(json.dumps(_transfer(*json.load(sys.stdin))))
