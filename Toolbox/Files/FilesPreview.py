"""Optional PDF/raster support for Files; no transport or application policy.
Uses Pillow and PDFium only when this companion is imported.
"""

from Toolbox.Files import constants as C
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import math, os, re
from tempfile import SpooledTemporaryFile
from threading import Lock
from PIL import Image, ImageOps, UnidentifiedImageError
import pypdfium2

# PDFium uses process-global state, including across independent documents.
from Toolbox.Files.constants import (FILES_IMAGE_SUFFIXES, FILES_IMAGE_FORMATS)

_PDF_LOCK = Lock()


def inspect_document(reader, relative_path, page, mode, expected_sha, offset, *, max_bytes, max_pixels, max_edge, preview_bytes, page_chars):
    if any(type(n) is not int or n<1 for n in (max_bytes,max_pixels,max_edge,preview_bytes,page_chars)):
        raise ValueError(C.FILES_ERR_INVALID_INSPECTION_LIMITS)
    if type(page) is not int or type(offset) is not int:
        raise ValueError(C.FILES_ERR_INVALID_PAGE_OR_OFFSET)
    if mode not in (C.FILES_INSPECT_AUTO,C.FILES_INSPECT_TEXT,C.FILES_INSPECT_IMAGE):
        raise ValueError(C.FILES_ERR_UNKNOWN_INSPECTION_MODE)
    if page < 1 or offset < 0 or (offset and not expected_sha):
        raise ValueError(C.FILES_ERR_INSPECTION_CONTINUATION)
    if expected_sha is not None and not re.fullmatch(C.FILES_SHA256_PATTERN,expected_sha):
        raise ValueError(C.FILES_ERR_INSPECTION_SHA_REQUIRED)

    original, path = reader.open_file(relative_path)
    suffix = path.suffix.lower()
    with original, SpooledTemporaryFile(max_size=8*1024*1024,mode=C.FILES_BINARY_TEMP_MODE) as staged:
        if suffix != C.FILES_PDF_SUFFIX and suffix not in FILES_IMAGE_SUFFIXES:
            raise ValueError(C.FILES_ERR_UNSUPPORTED_INSPECTION_FORMAT)
        if suffix != C.FILES_PDF_SUFFIX and mode == C.FILES_INSPECT_TEXT:
            raise ValueError(C.FILES_ERR_RASTER_TEXT_MODE)
        if offset and mode == C.FILES_INSPECT_IMAGE:
            raise ValueError(C.FILES_ERR_IMAGE_TEXT_OFFSET)
        digest = _stage(original,staged,expected_sha,max_bytes)
        if suffix == C.FILES_PDF_SUFFIX:
            page_count, text, picture, source_size = _pdf_page(staged,page,mode,max_edge)
        else:
            page_count, picture, source_size = _image_frame(staged,page,max_pixels,max_edge)
            text = None
    if offset and (not text or offset >= len(text)):
        raise ValueError(C.FILES_ERR_PAGE_TEXT_OFFSET)

    end = min(offset + page_chars,len(text)) if text is not None else 0
    next_read = None
    if text is not None and end < len(text):
        next_read = dict(relative_path=relative_path,page=page,mode=mode,sha256=digest,offset=end)
    elif page < page_count:
        next_read = dict(relative_path=relative_path,page=page+1,mode=mode,sha256=digest,offset=0)

    info = dict(relative_path=path.relative_to(reader.root).as_posix(), sha256=digest,
                file_type=C.FILES_PDF_KIND if suffix==C.FILES_PDF_SUFFIX else C.FILES_INSPECT_IMAGE, page=page, page_count=page_count,
                extracted_text=text[offset:end] if text is not None else None,
                text_start=offset if text is not None else None, text_end=end if text is not None else None,
                text_characters=len(text) if text is not None else None,
                next_read=next_read)
    if suffix == C.FILES_PDF_SUFFIX and mode != C.FILES_INSPECT_IMAGE and not text:
        info[C.FILES_FIELD_TEXT_NOTE]=C.FILES_PDF_NO_TEXT_NOTICE
    data=None
    if picture is not None:
        mime, data, width, height = _encode_preview(picture,max_edge,preview_bytes)
        info[C.FILES_FIELD_PREVIEW]=dict(mime_type=mime,width=width,height=height,
                            original_dimensions=source_size,derived_from_original=True)
    return info,data


def _stage(original, staged, expected_sha, max_bytes):
    before = os.fstat(original.fileno())
    if max_bytes is not None and before.st_size > max_bytes:
        raise ValueError(C.FILES_ERR_INSPECTION_BYTE_LIMIT)
    digest=sha256()
    size=0
    for chunk in iter(lambda: original.read(1024*1024),C.FILES_EMPTY_BYTES):
        size+=len(chunk)
        if max_bytes is not None and size > max_bytes:
            raise ValueError(C.FILES_ERR_INSPECTION_BYTE_LIMIT)
        digest.update(chunk)
        staged.write(chunk)
    after=os.fstat(original.fileno())
    if size != before.st_size or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError(C.FILES_ERR_CHANGED_DURING_INSPECTION)
    actual=digest.hexdigest()
    if expected_sha is not None and expected_sha.lower()!=actual:
        raise ValueError(C.FILES_ERR_STALE_INSPECTION)
    staged.seek(0)
    return actual


def _pdf_page(staged, page, mode, max_edge):
    try:
        with _PDF_LOCK, closing(pypdfium2.PdfDocument(staged)) as document:
            count=len(document)
            if page > count:
                raise ValueError(C.FILES_ERR_PDF_PAGE_RANGE.format(count=count))
            with closing(document[page-1]) as current:
                text=None
                if mode != C.FILES_INSPECT_IMAGE:
                    text=_pdf_text(current)
                if mode == C.FILES_INSPECT_TEXT or text is not None:
                    return count,text,None,None
                width,height=current.get_size()
                if not all(math.isfinite(dimension) and dimension>0 for dimension in (width,height)):
                    raise ValueError(C.FILES_ERR_PDF_DIMENSIONS)
                scale=min(2.25,max_edge/max(width,height))
                with closing(current.render(scale=scale,rev_byteorder=True)) as bitmap:
                    return count,None,bitmap.to_pil().copy(),None
    except pypdfium2.PdfiumError as error:
        raise ValueError(C.FILES_ERR_PDF_RENDER) from error


def _pdf_text(page):
    with closing(page.get_textpage()) as text_page:
        text=text_page.get_text_bounded().replace(C.FILES_CRLF,C.FILES_LINE_FEED).replace(C.FILES_NUL,C.FILES_EMPTY_TEXT)
        return text if text.strip() else None


def _image_frame(staged, page, max_pixels, max_edge):
    try:
        with Image.open(staged,formats=FILES_IMAGE_FORMATS) as original:
            count=getattr(original,C.FILES_IMAGE_FRAME_COUNT_ATTRIBUTE,1)
            if page > count:
                raise ValueError(C.FILES_ERR_IMAGE_FRAME_RANGE.format(count=count))
            original.seek(page-1)
            width,height=original.size
            if width*height > max_pixels:
                raise ValueError(C.FILES_ERR_IMAGE_PIXEL_LIMIT)
            picture=ImageOps.exif_transpose(original)
            size=dict(width=picture.width,height=picture.height)
            picture.thumbnail((max_edge,max_edge))
            return count,picture,size
    except (UnidentifiedImageError,Image.DecompressionBombError,OSError) as error:
        raise ValueError(C.FILES_ERR_IMAGE_DECODE) from error


def _encode_preview(picture, max_edge, preview_bytes):
    picture.thumbnail((max_edge,max_edge))
    alpha=C.FILES_IMAGE_ALPHA_CHANNEL in picture.getbands() or C.FILES_IMAGE_TRANSPARENCY_FIELD in picture.info
    picture=picture.convert(C.FILES_IMAGE_RGBA_MODE if alpha else C.FILES_IMAGE_RGB_MODE)
    with BytesIO() as output:
        picture.save(output,format=C.FILES_IMAGE_PNG_FORMAT)
        if output.tell() <= preview_bytes:
            return C.FILES_PNG_MIME_TYPE,output.getvalue(),picture.width,picture.height
    background=Image.new(C.FILES_IMAGE_RGB_MODE,picture.size,C.FILES_IMAGE_BACKGROUND)
    background.paste(picture,mask=picture.getchannel(C.FILES_IMAGE_ALPHA_CHANNEL) if alpha else None)
    for quality in (88,74,58):
        with BytesIO() as output:
            background.save(output,format=C.FILES_IMAGE_JPEG_FORMAT,quality=quality,optimize=True)
            if output.tell() <= preview_bytes:
                return C.FILES_JPEG_MIME_TYPE,output.getvalue(),background.width,background.height
    raise ValueError(C.FILES_ERR_PREVIEW_BYTE_LIMIT)
