"""Optional PDF text extraction with original page markers and bookmark structure.
Caller supplies extraction budgets; no OCR or inference of printed pages.
"""

from Toolbox.Files import constants as C
import re
from io import BytesIO

def extract_pdf(raw,**policy):
    from pypdf import PdfReader
    return extract_pages(PdfReader(BytesIO(raw)),**policy)

def extract_pages(reader, *, passage_chars, max_chars=None, max_bytes=None):
    if type(passage_chars) is not int or passage_chars<1:raise ValueError(C.FILES_ERR_INVALID_PASSAGE_SIZE)
    bookmarks = {}
    for entry in reader.outline:
        if isinstance(entry, list):
            continue
        try:
            page = reader.get_destination_page_number(entry) + 1
            title = C.FILES_SPACE.join(str(entry.title).split())
            if page > 0 and title:
                bookmarks.setdefault(page, title)
        except (AttributeError, ValueError, TypeError):
            continue
    chapters = sorted(bookmarks.items())
    chunks = []
    sparse_pages = []
    total = 0
    output_bytes = 0
    chapter = C.FILES_PDF_FRONT_MATTER
    for number, page in enumerate(reader.pages, 1):
        chapter = bookmarks.get(number, chapter)
        content = C.FILES_SPACE.join((page.extract_text() or C.FILES_EMPTY_TEXT).split())
        total += len(content)
        if max_chars is not None and total > max_chars:
            raise ValueError(C.FILES_ERR_PDF_CHARACTER_LIMIT.format(max_chars=max_chars, total=total))
        if len(content) < 40:
            sparse_pages.append(number)
        # Bound evidence passages without claiming original paragraph or speaker boundaries.
        sentences = re.split(C.FILES_PDF_SENTENCE_BOUNDARY_PATTERN, content)
        passages = []
        group = C.FILES_EMPTY_TEXT
        for sentence in sentences:
            if group and len(group) + len(sentence) > passage_chars:
                passages.append(group)
                group = C.FILES_EMPTY_TEXT
            group = (group + C.FILES_SPACE + sentence).strip()
        if group:
            passages.append(group)
        chunk = C.FILES_PDF_PAGE_HEADER.format(number=number, chapter=chapter) + C.FILES_PARAGRAPH_SEPARATOR.join(passages) + C.FILES_PARAGRAPH_SEPARATOR
        output_bytes += len(chunk.encode(C.FILES_UTF8_ENCODING))
        if max_bytes is not None and output_bytes > max_bytes:
            raise ValueError(C.FILES_ERR_PDF_OUTPUT_BYTE_LIMIT.format(max_bytes=max_bytes, output_bytes=output_bytes))
        chunks.append(chunk)
    report = {
        C.FILES_FIELD_PDF_PAGES: len(reader.pages),
        C.FILES_FIELD_SHORT_PAGES: sparse_pages,
        C.FILES_FIELD_EXTRACTED_CHARACTERS: total,
        C.FILES_FIELD_CHAPTER_MARKERS: chapters,
    }
    return C.FILES_EMPTY_TEXT.join(chunks), report


