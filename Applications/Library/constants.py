"""Stable values owned by this package; runtime state and user configuration are separate."""

from Composition.FileResourcePolicy.constants import RESOURCE_FILE_ADAPTER_DEFAULTS

# From Library.py
LIBRARY_DEFAULTS = {
    **RESOURCE_FILE_ADAPTER_DEFAULTS,
    "library": "library",
    "port": 9016,
    "public_origin": "",
    "local_session_seconds": 3600,
    "inspect_bytes": 100663296,
    "image_pixels": 36000000,
    "preview_edge_pixels": 1600,
    "preview_bytes": 921600,
}

# From Library.py
LIBRARY_TEXT_TYPES = {'.txt','.md','.json','.csv','.tsv','.html','.htm','.svg','.xml','.yaml','.yml','.log','.css','.js','.py','.sql'}

# From Library.py
LIBRARY_IMAGE_TYPES = {".pdf",".png",".jpg",".jpeg",".webp",".gif",".bmp",".tif",".tiff"}


LIBRARY_DESC_LIBRARY_FILES_LIST = 'Discover files made available by the owner. Recursively list filenames and paths, optionally within a top-level project folder. Follow next_cursor until the inventory is complete.'

LIBRARY_DESC_LIBRARY_FILE_SEARCH = 'Find files by case-insensitive filename or relative path, recursively, optionally within a top-level project. This does not search file contents. Follow next_cursor; use the returned relative_path to read or inspect a file.'

LIBRARY_DESC_LIBRARY_FILE_READ = 'Read a selected original file by its returned relative_path. Provides supported text with continuation and, when available, a temporary original-file download link. Use library_file_inspect for PDF pages or images; use Skills import for searchable reference documents.'

LIBRARY_DESC_LIBRARY_FILE_INSPECT = 'Inspect an original PDF page or image directly. Use the exact relative_path, optionally with its current SHA-256. Select text or image mode as needed; page numbers begin at one. Follow returned continuation for more text. No automatic OCR.'
