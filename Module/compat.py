"""
Compatibility and performance patches for third-party libraries.

Import this module before importing kh2fmbr/khbr.
"""
import functools
import hashlib
import os
import pickle
import tempfile
from typing import Any, Union

import numpy as np
import yaml
from PIL import DdsImagePlugin, Image

from Module import platformutils

# Parsing a file smaller than this is about as fast as reading its cached copy from disk
_MIN_DISK_CACHE_SIZE = 100_000

# Decides the type of every value that's read or written, and the same few values come up over and over
_resolve = functools.lru_cache(maxsize=65536)(yaml.resolver.Resolver().resolve)


# PyYAML uses its pure Python parser and emitter unless told otherwise, and those took most of the time needed to make a
# seed. The C versions come with the same package (except for unusual builds, hence the fallbacks).
class _FastLoader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    resolve = staticmethod(_resolve)


class _FastDumper(getattr(yaml, "CDumper", yaml.Dumper)):
    """Also doesn't write Python-specific tags (tuples become normal lists), since OpenKH can't read those."""

    def resolve(self, kind, value, implicit):
        # The value of a list or dictionary has no effect on its type (and can't be cached)
        return _resolve(kind, value if kind is yaml.ScalarNode else None, implicit)

    def represent_sequence(self, tag, sequence, flow_style=None):
        return super().represent_sequence("tag:yaml.org,2002:seq", sequence, flow_style)

    def represent_mapping(self, tag, mapping, flow_style=None):
        return super().represent_mapping("tag:yaml.org,2002:map", mapping, flow_style)


@functools.lru_cache(maxsize=2048)
def _parse_and_pickle(content: Union[str, bytes]) -> bytes:
    """
    Parses YAML and returns the result pickled. Unpickling is ~90x faster than parsing, and gives every caller their own
    copy to modify. Results for big files (all of them bundled game data) are also kept on disk between launches.
    """
    if len(content) < _MIN_DISK_CACHE_SIZE:
        return pickle.dumps(yaml_load(content, Loader=_FastLoader))

    raw = content if isinstance(content, bytes) else content.encode("utf-8", "surrogatepass")
    # shortcut: files of older versions are never removed (~2 MB each time the game data changes), clean up if that grows
    cache_file = platformutils.application_data_directory() / "cache" / "yaml" / hashlib.sha256(raw).hexdigest()
    try:
        pickled = cache_file.read_bytes()
        pickle.loads(pickled)
        return pickled
    except Exception:
        pass  # not cached yet, or damaged

    pickled = pickle.dumps(yaml_load(content, Loader=_FastLoader))
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache_file.parent, delete=False) as temp_file:
            temp_file.write(pickled)
        os.replace(temp_file.name, cache_file)
    except OSError:
        pass  # only costs time on the next launch
    return pickled


def _load(stream, Loader=None) -> Any:
    # kh2fmbr calls yaml.load without a Loader, which PyYAML 6 no longer allows. PyYAML 5.x used FullLoader with a
    # warning; the data files involved are plain YAML, so the safe loader suffices.
    if Loader not in (None, yaml.SafeLoader, yaml.FullLoader):
        return yaml_load(stream, Loader=Loader)
    return pickle.loads(_parse_and_pickle(stream.read() if hasattr(stream, "read") else stream))


def _dump(data, stream=None, Dumper=_FastDumper, **kwargs):
    return yaml_dump(data, stream, Dumper=Dumper, **kwargs)


# yaml.safe_load goes through yaml.load, so this covers everything here and in kh2fmbr
yaml_load = yaml.load
yaml_dump = yaml.dump
yaml.load = _load
yaml.dump = _dump


# Pillow reads uncompressed DDS files, like most of the game's textures, one pixel at a time in Python
class _FastDdsRgbDecoder(DdsImagePlugin.DdsRgbDecoder):
    def decode(self, buffer):
        bit_count, masks = self.args
        pixel_size = bit_count // 8
        byte_masks = [0xFF, 0xFF00, 0xFF0000, 0xFF000000][:pixel_size]
        if any(mask not in byte_masks for mask in masks):
            return super().decode(buffer)

        content = self.fd.read(self.state.xsize * self.state.ysize * pixel_size)
        pixels = np.frombuffer(content, dtype="uint8", count=len(content) // pixel_size * pixel_size)
        self.set_as_raw(pixels.reshape(-1, pixel_size)[:, [byte_masks.index(mask) for mask in masks]].tobytes())
        return -1, 0


Image.register_decoder("dds_rgb", _FastDdsRgbDecoder)
