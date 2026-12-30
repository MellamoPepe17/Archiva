"""Referencias del Media Pool. Solo se editan registros reconocidos en una copia."""
import ctypes
import html
import re
import sys
import zipfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

CLIP = re.compile(rb'<Clip>([0-9a-fA-F]+)</Clip>')
PATH = re.compile(rb'(<(?:MediaFilePath|FilePath)>)([^<]+)(</(?:MediaFilePath|FilePath)>)')
LIMIT = 8 * 1024 * 1024


@lru_cache
def _library():
    # En Mac con Resolve instalado se puede usar su biblioteca local sin redistribuirla.
    if sys.platform != 'darwin':
        raise RuntimeError("Instala zstandard para leer el Media Pool.")
    library = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "libzstd.1.5.7.dylib"
    if not library.is_file():
        library = Path("/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Libraries/libzstd.1.dylib")
    try:
        lib = ctypes.CDLL(str(library))
    except OSError as exc:
        raise ValueError("No se pudo cargar Zstandard. Reinstala Archiva o instala zstandard para Python.") from exc
    size, ptr = ctypes.c_size_t, ctypes.c_void_p
    for name, args in [('ZSTD_compressBound', [size]), ('ZSTD_decompress', [ptr,size,ptr,size]),
                       ('ZSTD_compress', [ptr,size,ptr,size,ctypes.c_int])]:
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, size
    return lib


def codec(data, encode=False):
    if len(data) > LIMIT:
        raise ValueError("Registro de clip demasiado grande.")
    try:
        import zstandard as z
    except ImportError:
        lib = _library()
        out = ctypes.create_string_buffer(lib.ZSTD_compressBound(len(data)) if encode else LIMIT)
        n = (lib.ZSTD_compress(out, len(out), data, len(data), 3) if encode else
             lib.ZSTD_decompress(out, len(out), data, len(data)))
        if n > len(out):
            raise ValueError("Registro comprimido de Resolve no válido.")
        return out[:n]
    if encode:
        return z.ZstdCompressor().compress(data)
    with z.ZstdDecompressor(max_window_size=LIMIT // 1024).stream_reader(data) as stream:
        raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Registro de clip demasiado grande.")
        return raw


def number(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            break
        b = data[pos]
        pos += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, pos
    raise ValueError("Longitud inválida en Media Pool.")


def pack(n):
    return bytes([(n & 127) | 128]) + pack(n >> 7) if n >= 128 else bytes([n])


def fields(raw):
    pos = 0
    while pos < len(raw):
        start = pos
        key, pos = number(raw, pos)
        wire = key & 7
        if wire == 2:
            length, pos = number(raw, pos)
            end = pos + length
        elif wire == 0:
            _, end = number(raw, pos)
        elif wire in (1, 5):
            end = pos + (8 if wire == 1 else 4)
        else:
            raise ValueError("Campo de Resolve incompatible.")
        if end > len(raw):
            raise ValueError("Campo de Resolve incompleto.")
        yield key, raw[pos:end], raw[start:end]
        pos = end


def unpack_clip(token):
    blob = bytes.fromhex(token.decode('ascii'))
    if (blob[:4] != b'\0\0\0\2' or int.from_bytes(blob[4:8], 'big') != len(blob)-8
            or blob[8:9] not in (b'\x81', b'\x80')):
        raise ValueError("Versión de Media Pool no compatible. Conserva el proyecto original.")
    parts = list(fields(codec(blob[9:]) if blob[8] == 129 else blob[9:]))
    if [k for k, _, _ in parts[:2]] != [10, 18]:
        raise ValueError("No se pudo identificar la ruta del clip.")
    folder, name = (v.decode('utf8') for _, v, _ in parts[:2])
    if not folder or not name or '/' in name or '\\' in name or '\0' in folder + name:
        raise ValueError("Referencia de clip no compatible.")
    path = folder.rstrip('/\\') + ('\\' if '\\' in folder else '/') + name
    return path, parts, blob[8]


def encode_clip(parts, flag, target):
    folder, name = str(Path(target).parent).encode(), Path(target).name.encode()
    old = parts[1][1]
    def replace(k, v, original):
        if k == 10:
            v = folder
        elif k == 18 or (k == 50 and v == old):
            v = name
        else:
            return original
        return pack(k) + pack(len(v)) + v
    raw = b''.join(replace(*part) for part in parts)
    body = bytes([flag]) + (codec(raw, True) if flag == 129 else raw)
    return (b'\0\0\0\2' + len(body).to_bytes(4, 'big') + body).hex().encode()


def pool_member(name):
    return name.lower().endswith('mpfolder.xml')


def paths(data):
    return [unpack_clip(m[1])[0] for m in CLIP.finditer(data)]


def pool_paths(project):
    with zipfile.ZipFile(project) as z:
        return [p for info in z.infolist() if pool_member(info.filename)
                for p in paths(z.read(info))]


def aliases(pool, visible):
    """Relaciona rutas de línea de tiempo antiguas solo si el nombre es único."""
    names = defaultdict(set)
    for p in pool:
        names[Path(p.replace('\\', '/')).name].add(p)
    result = {}
    for p in visible:
        matches = names.get(Path(p.replace('\\', '/')).name, set())
        if len(matches) == 1:
            result[p] = next(iter(matches))
    return result


def rewrite_pool(data, mapping):
    def update(m):
        path, parts, flag = unpack_clip(m[1])
        if path not in mapping or mapping[path] == path:
            return m[0]
        return b'<Clip>' + encode_clip(parts, flag, mapping[path]) + b'</Clip>'
    return CLIP.sub(update, data)


def rewrite_paths(data, mapping):
    def update(m):
        old = html.unescape(m[2].decode('utf8'))
        if old not in mapping:
            return m[0]
        return m[1] + escape(mapping[old]).encode() + m[3]
    return PATH.sub(update, data)
