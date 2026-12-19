"""Application-independent configuration, policy resolution and revisioned edits.

Standard library plus Files. No implicit file selection, environment overrides,
application names or settings. Callers supply schemas, defaults and precedence.
Revision-checked writes require callers to serialize all competing writers.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import tomllib

from Toolbox.Files.Files import Files

from Toolbox.Configuration import constants as C
from Toolbox.Configuration.constants import CONFIGURATION_TEXT_SEPARATOR

_MISSING = object()


@dataclass(frozen=True)
class Snapshot:
    data: bytes | None

    @property
    def revision(self):
        return None if self.data is None else hashlib.sha256(self.data).hexdigest()


class Configuration:
    """An explicit layered settings document; paths are tuples of keys."""

    def __init__(self, *layers, aliases=None, validate=None, deep=False, files=None):
        self.files = files if files is not None else Files(follow_links=False)
        self.aliases = dict(aliases or {})
        self._data = {}
        for layer in layers:
            self._data = self.merge(self._data, layer, deep=deep)
        if validate is not None:
            validate(self.as_dict())

    @staticmethod
    def merge(*layers, deep=False):
        """Later layers win. Nested merging is opt-in; lists are replaced."""
        result = {}
        for layer in layers:
            if not isinstance(layer, Mapping):
                raise TypeError(C.CONFIGURATION_ERR_LAYER_MAPPING)
            for key, value in layer.items():
                if deep and isinstance(value, Mapping) and isinstance(result.get(key), Mapping):
                    result[key] = Configuration.merge(result[key], value, deep=True)
                else:
                    result[key] = deepcopy(value)
        return result

    @staticmethod
    def _decode(data, format):
        if callable(format):
            return format(data)
        if format == C.CONFIGURATION_JSON_FORMAT:
            return json.loads(data)
        if format == C.CONFIGURATION_TOML_FORMAT:
            return tomllib.loads(data.decode(C.CONFIGURATION_TEXT_ENCODING))
        raise ValueError(C.CONFIGURATION_ERR_DECODER)

    @classmethod
    def load(cls, path, *, format=None, defaults=None, overrides=None, files=None,
             max_bytes=None, aliases=None, validate=None, deep=False):
        files = files if files is not None else Files(follow_links=False)
        format = format or files.select(path).suffix.lstrip(C.CONFIGURATION_SUFFIX_SEPARATOR).lower()
        data = cls._decode(files.read_bytes(path, max_bytes=max_bytes), format)
        return cls(defaults if defaults is not None else {}, data,
                   overrides if overrides is not None else {}, aliases=aliases,
                   validate=validate, deep=deep, files=files)

    def as_dict(self):
        return deepcopy(self._data)

    def resolve(self, *path):
        key = tuple(path)
        visited = set()
        while key in self.aliases:
            if key in visited:
                raise ValueError(C.CONFIGURATION_ERR_ALIAS_CYCLE)
            visited.add(key)
            key = tuple(self.aliases[key])
        return key

    def get(self, *path, default=_MISSING, validate=None):
        key = self.resolve(*path)
        value = self._data
        for part in key:
            if not isinstance(value, Mapping) or part not in value:
                if default is _MISSING:
                    raise KeyError(key)
                value = default
                break
            value = value[part]
        result = deepcopy(value)
        if validate is not None:
            validate(result)
        return result

    @staticmethod
    def check_keys(value, *, allowed, required=()):
        if not isinstance(value, Mapping):
            raise ValueError(C.CONFIGURATION_ERR_SETTINGS_MAPPING)
        unknown = set(value) - set(allowed)
        missing = set(required) - set(value)
        if unknown or missing:
            raise ValueError(C.CONFIGURATION_ERR_SETTINGS_KEYS.format(unknown=sorted(unknown), missing=sorted(missing)))

    def integer(self, *path, minimum=None, maximum=None, policy_record=False):
        """Strict integer setting, optionally read from a declared policy record."""
        key=self.resolve(*path)
        entry=self.get(*key)
        if policy_record:
            value = entry.get(C.CONFIGURATION_POLICY_VALUE) if isinstance(entry, Mapping) else None
        else:
            value = entry
        if type(value) is not int:
            raise ValueError(C.CONFIGURATION_ERR_INTEGER.format(key=key))
        if (minimum is not None and value<minimum) or (maximum is not None and value>maximum):
            raise ValueError(C.CONFIGURATION_ERR_BOUNDS.format(key=key))
        return value

    def limit(self, *path, minimum=None, maximum=None):
        """Resolve a declared integer policy record, with optional bounds."""
        return self.integer(*path,minimum=minimum,maximum=maximum,policy_record=True)

    def limit_notice(self,namespace,key,reason,*,observed=None,effect=None):
        value=self.integer(key,minimum=1)
        message=C.CONFIGURATION_LIMIT_NOTICE.format(namespace=namespace, key=key, value=value, reason=reason)
        if observed is not None:message+=C.CONFIGURATION_LIMIT_OBSERVED.format(observed=observed)
        if effect:message+=C.CONFIGURATION_WORD_SEPARATOR+effect
        return message

    def snapshot(self, path, *, max_bytes=None):
        try:
            return Snapshot(self.files.read_bytes(path, max_bytes=max_bytes))
        except FileNotFoundError:
            return Snapshot(None)
        except ValueError:
            # Files.open rejects missing and nonregular paths alike.
            # Only a genuinely absent path counts as a missing document.
            p = self.files.select(path)
            if not p.exists() and not p.is_symlink():
                return Snapshot(None)
            raise

    def save_bytes(self, path, data, *, expected, backup=None, validate=None,
                   max_bytes=None, parents=False):
        """Validate and publish an edit. Caller owns any interprocess lock.
        A backup, when requested, contains exactly the preceding bytes.
        """
        if not isinstance(data, bytes):
            raise TypeError(C.CONFIGURATION_ERR_DATA_BYTES)
        previous = self.snapshot(path, max_bytes=max_bytes)
        if previous.revision != expected:
            raise ValueError(C.CONFIGURATION_ERR_STALE_SAVE)
        if max_bytes is not None and len(data) > max_bytes:
            raise ValueError(C.CONFIGURATION_ERR_BYTE_LIMIT)
        if validate is not None:
            validate(data)
        if previous.data == data:
            return previous
        if backup is not None and self.files.select(backup) == self.files.select(path):
            raise ValueError(C.CONFIGURATION_ERR_BACKUP_PATH)
        if self.snapshot(path, max_bytes=max_bytes) != previous:
            raise ValueError(C.CONFIGURATION_ERR_CHANGED_VALIDATION)
        if backup is not None and previous.data is not None:
            self.files.write_bytes(backup, previous.data, replace=True, parents=parents)
        self.files.write_bytes(path, data, replace=previous.data is not None, parents=parents)
        return Snapshot(data)

    def save(self, path, *, expected, backup=None, validate=None, max_bytes=None,
             parents=False, encode=None):
        """JSON by default; other writable formats require an explicit encoder."""
        if validate is not None:
            validate(self.as_dict())
        if encode is None:
            if self.files.select(path).suffix.lower() != C.CONFIGURATION_JSON_SUFFIX:
                raise ValueError(C.CONFIGURATION_ERR_ENCODER_REQUIRED)
            data = (json.dumps(self._data, ensure_ascii=False, indent=C.CONFIGURATION_JSON_INDENT, allow_nan=False)+C.CONFIGURATION_LINE_ENDING).encode(C.CONFIGURATION_TEXT_ENCODING)
        else:
            data = encode(self.as_dict())
        if not isinstance(data, bytes):
            raise TypeError(C.CONFIGURATION_ERR_ENCODER_BYTES)
        return self.save_bytes(path, data, expected=expected, backup=backup,
                               max_bytes=max_bytes, parents=parents)

    def remove_override(self, path, *, expected, backup=None, max_bytes=None):
        """Remove an override, allowing the caller's default to take effect.
        Caller serializes all writers, as for save_bytes().
        """
        previous = self.snapshot(path, max_bytes=max_bytes)
        if previous.revision != expected:
            raise ValueError(C.CONFIGURATION_ERR_STALE_REMOVE)
        if previous.data is None:
            return previous
        if backup is not None:
            if self.files.select(backup) == self.files.select(path):
                raise ValueError(C.CONFIGURATION_ERR_BACKUP_PATH)
            self.files.write_bytes(backup, previous.data, replace=True)
        if self.snapshot(path, max_bytes=max_bytes) != previous:
            raise ValueError(C.CONFIGURATION_ERR_CHANGED_REMOVAL)
        self.files.delete(path)
        return Snapshot(None)

    def text(self, default, *, override=None, encoding=C.CONFIGURATION_TEXT_ENCODING, max_bytes=None,
             validate=None, normalize_newlines=False):
        source = override if override is not None and self.files.exists(override) else default
        value = self.files.read_text(source, encoding=encoding, max_bytes=max_bytes,
                                     normalize_newlines=normalize_newlines)
        if validate is not None:
            validate(value)
        return value

    @staticmethod
    def combine_text(*parts, separator=CONFIGURATION_TEXT_SEPARATOR, strip=True):
        if strip:
            parts = tuple(part.strip() for part in parts if part and part.strip())
        else:
            parts = tuple(part for part in parts if part is not None)
        return separator.join(parts)
