"""Resumable literal text search on caller-authorized streams."""

from Toolbox.Search import constants as C
import codecs,os

from Toolbox.Search.constants import (SEARCH_STREAM_CHUNK_BYTES)

def _stamp(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def _excerpt(text, position, needle):
    # Convert casefolded offsets back to original Unicode character offsets.
    folded = 0
    start = end = None
    for i, char in enumerate(text):
        following = folded + len(char.casefold())
        if start is None and following > position:
            start = i
        if following >= position + len(needle):
            end = i+1
            break
        folded = following
    return text[max(0, (start or 0)-90):min(len(text), (end or len(text))+90)]


def find_text_page(stream, needle, byte_budget, deadline, state=None):
    """Scan a supported file across requests, preserving decoder and overlap."""
    import time
    info = os.fstat(stream.fileno())
    stamp = _stamp(info)
    if state is None:
        prefix = stream.read(2)
        stream.seek(0)
        encoding = C.SEARCH_UTF16_ENCODING if prefix in (C.SEARCH_UTF16_LE_BOM, C.SEARCH_UTF16_BE_BOM) else C.SEARCH_UTF8_BOM_ENCODING
        offset, tail, found = 0, C.SEARCH_EMPTY_TEXT, None
        decoder = codecs.getincrementaldecoder(encoding)()
    else:
        if (not isinstance(state,list) or len(state)!=7 or state[0]!=stamp
            or type(state[1]) is not int or not 0<=state[1]<=info.st_size
            or state[2] not in (C.SEARCH_UTF16_ENCODING,C.SEARCH_UTF8_BOM_ENCODING)
            or not isinstance(state[3],list) or len(state[3])!=2
            or not isinstance(state[4],str)
            or (state[5] is not None and not isinstance(state[5],str))
            or state[6]!=needle):
            raise ValueError(C.SEARCH_ERR_STALE_SEARCH_CURSOR)
        _,offset,encoding,decoder_state,tail,found,_ = state
        decoder=codecs.getincrementaldecoder(encoding)()
        decoder.setstate((bytes.fromhex(decoder_state[0]),decoder_state[1]))
        stream.seek(offset)
    scanned=0
    while True:
        allowance=byte_budget-scanned
        if scanned and (allowance<=0 or time.monotonic()>=deadline):
            if _stamp(os.fstat(stream.fileno()))!=stamp:
                raise ValueError(C.SEARCH_ERR_CHANGED_DURING_SEARCH)
            buffer,flag=decoder.getstate()
            return None,scanned,[stamp,offset,encoding,[buffer.hex(),flag],tail,found,needle]
        raw=stream.read(min(SEARCH_STREAM_CHUNK_BYTES,max(1,allowance)))
        scanned+=len(raw);offset+=len(raw)
        text=decoder.decode(raw,final=not raw)
        if C.SEARCH_NUL in text:
            raise UnicodeError(C.SEARCH_ERR_BINARY_DATA)
        if found is None:
            combined=tail+text
            position=combined.casefold().find(needle)
            if position>=0:
                found=_excerpt(combined,position,needle)
            tail=combined[-(len(needle)+90):]
        if not raw:
            if _stamp(os.fstat(stream.fileno()))!=stamp:
                raise ValueError(C.SEARCH_ERR_CHANGED_DURING_SEARCH)
            return found,scanned,None
