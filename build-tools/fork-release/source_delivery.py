"""Data-only source integrity utilities. No PHP or downloaded build code execution."""
import bz2
import hashlib
from pathlib import Path, PurePosixPath
import struct
import urllib.request
import zlib


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(url, path, expected=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        request = urllib.request.Request(url, headers={'User-Agent': 'Chaptarr-source-delivery/1'})
        with urllib.request.urlopen(request, timeout=180) as response, path.with_suffix(path.suffix + '.tmp').open('wb') as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        path.with_suffix(path.suffix + '.tmp').replace(path)
    actual = sha256(path)
    if expected and actual != expected:
        raise ValueError('Checksum mismatch: ' + str(path))
    return {'url': url, 'sha256': actual, 'size': path.stat().st_size}


def safe_name(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts or '\\' in name:
        raise ValueError('Unsafe archive path')
    return name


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
