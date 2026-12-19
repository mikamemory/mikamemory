"""Shared MikaMemory file-resource policy, outside the generic Files object."""
from pathlib import Path, PureWindowsPath
from Composition.FileResourcePolicy import constants as C


def auth_private_path(parts):
    names=tuple(part.casefold() for part in parts)
    if any(a==C.RESOURCE_LEGACY_AUTH_PARENT and
           (b==C.RESOURCE_LEGACY_AUTH_DIRECTORY or b.startswith(C.RESOURCE_LEGACY_AUTH_PREFIX))
           for a,b in zip(names,names[1:])):
        return True
    # Authentication source remains browsable; credential state and SQLite sidecars do not.
    return any(n in C.RESOURCE_CREDENTIAL_NAMES or n.startswith(C.RESOURCE_CREDENTIAL_PREFIXES)
               for n in names)


def private_path(parts):
    if auth_private_path(parts):return True
    for part in parts:
        name=part.casefold()
        if name in C.RESOURCE_PRIVATE_NAMES or name.startswith(C.RESOURCE_PRIVATE_PREFIXES):
            return True
        if C.RESOURCE_PRIVATE_PATTERN.search(name):
            return True
    return False


def relative_path(value, *, database=False,root=None):
    parts=value.replace(C.RESOURCE_WINDOWS_SEPARATOR,C.RESOURCE_SEPARATOR).split(C.RESOURCE_SEPARATOR)
    if (any(not part or part in C.RESOURCE_RELATIVE_COMPONENTS or part.endswith(C.RESOURCE_INVALID_ENDINGS)
        or C.RESOURCE_INVALID_NAME.search(part) or PureWindowsPath(part).is_reserved() for part in parts)):
        raise ValueError(C.RESOURCE_ERR_RELATIVE_PATH)
    rooted=(*Path(root).parts,*parts) if root is not None else tuple(parts)
    if auth_private_path(rooted) or private_path(parts[:-1]) or (not database and private_path(parts)) or (database and parts[-1].casefold() in (C.RESOURCE_OAUTH_FILE,C.RESOURCE_OWNER_FILE)):
        raise ValueError(C.RESOURCE_ERR_PRIVATE_FILE)
    return C.RESOURCE_SEPARATOR.join(parts)
