"""Reusable lexical search and proximity/association primitives.

No owned database, corpus, application names, source schemas or fixed result limits.
Callers choose normalization, stop words, proximity policy and ranking rules.
Offsets refer to the supplied text; a text transform may change its offsets.
"""
from __future__ import annotations

from Toolbox.Search import constants as C

from collections import defaultdict, Counter
from itertools import product
import html
import re
import sqlite3
from uuid import uuid4
from pathlib import Path


from Toolbox.Search.constants import (
    SEARCH_TOKEN, SEARCH_PROPER, SEARCH_MASK, SEARCH_SENTENCES, SEARCH_BRIDGE, SEARCH_SEPARATOR,
)

class Search:
    TOKEN = SEARCH_TOKEN
    PROPER = SEARCH_PROPER
    MASK = SEARCH_MASK
    SENTENCES = SEARCH_SENTENCES
    BRIDGE = SEARCH_BRIDGE
    SEPARATOR = SEARCH_SEPARATOR

    def __init__(self, *, stop_words=(), token=None, normalize=None, stem=None):
        self.stop = frozenset(stop_words)
        self.token = token if token is not None else self.TOKEN
        self.normalize = normalize if normalize is not None else self.fold
        self.stem = stem if stem is not None else lambda word: word

    @staticmethod
    def fold(text):
        return text.casefold().replace(C.SEARCH_CURLY_APOSTROPHE, C.SEARCH_APOSTROPHE)

    @staticmethod
    def english_singular(word):
        """Light English heuristic, not a general linguistic stemmer."""
        if word.endswith((C.SEARCH_PLURAL_XES,C.SEARCH_PLURAL_CHES,C.SEARCH_PLURAL_SHES,C.SEARCH_PLURAL_SSES,C.SEARCH_PLURAL_ZES)):return word[:-2]
        if len(word)>5 and word.endswith(C.SEARCH_PLURAL_IES):return word[:-3]+C.SEARCH_SINGULAR_Y
        if len(word)>4 and word.endswith(C.SEARCH_PLURAL_S) and not word.endswith((C.SEARCH_UNTRIMMED_SS,C.SEARCH_UNTRIMMED_US,C.SEARCH_UNTRIMMED_IS,C.SEARCH_UNTRIMMED_OUS)) and word not in {C.SEARCH_UNCHANGED_SERIES,C.SEARCH_UNCHANGED_SPECIES,C.SEARCH_UNCHANGED_JAMES,C.SEARCH_UNCHANGED_CHARLES}:return word[:-1]
        return word

    @staticmethod
    def english_strip_plural(word):
        if len(word)>4 and word.endswith(C.SEARCH_PLURAL_S) and not word.endswith((C.SEARCH_UNTRIMMED_SS,C.SEARCH_UNTRIMMED_US,C.SEARCH_UNTRIMMED_IS,C.SEARCH_UNTRIMMED_OUS)):return word[:-1]
        return word

    def words(self,text,*,stem=False):
        values=[self.normalize(m.group()) for m in self.token.finditer(text)]
        return [self.stem(w) for w in values] if stem else values

    def key(self,text,*,stem_last=False,max_chars=None):
        tokens=self.words(text)
        if tokens and stem_last:tokens[-1]=self.stem(tokens[-1])
        return C.SEARCH_EMPTY_TEXT.join(tokens)[:max_chars]

    @staticmethod
    def plain(text,*,tag_value=None,remove_urls=True):
        """Strip markup without execution. Optional caller extraction of visible tag values."""
        if tag_value is not None:
            text=re.sub(C.SEARCH_HTML_TAG_PATTERN,lambda m:tag_value(m.group()),text)
        if remove_urls:text=re.sub(C.SEARCH_URL_PATTERN,C.SEARCH_SPACE,text)
        return html.unescape(re.sub(C.SEARCH_HTML_TAG_PATTERN,C.SEARCH_SPACE,text))

    @staticmethod
    def windows(text,*,size=None,overlap=0,prefer_boundary_from=None,
                paragraphs=C.SEARCH_PARAGRAPH_PATTERN):
        """Yield original offsets and complete or overlapping paragraph windows."""
        if size is not None and (type(size) is not int or size<1 or not 0<=overlap<size):
            raise ValueError(C.SEARCH_ERR_INVALID_WINDOW_SIZE_OVERLAP)
        if prefer_boundary_from is not None and (size is None or not 0<=prefer_boundary_from<size):
            raise ValueError(C.SEARCH_ERR_INVALID_PREFERRED_BOUNDARY)
        spans=re.finditer(paragraphs,text) if paragraphs is not None else [None]
        for paragraph in spans:
            left,end=paragraph.span() if paragraph is not None else (0,len(text))
            while left<end:
                right=end if size is None else min(left+size,end)
                if right<end and prefer_boundary_from is not None:
                    boundary=text.rfind(C.SEARCH_SPACE,left+prefer_boundary_from,right)
                    if boundary>left:right=boundary
                yield left,right,text[left:right]
                if right==end:break
                left=max(left+1,right-overlap)

    def candidates(self,text,*,transform=None,proper=None,phrase_lengths=(2,3),
                   min_word_chars=3,min_key_chars=3,max_label_chars=None,
                   max_key_chars=None,trim_entity_end=True):
        """Corpus-derived candidate words, contiguous phrases and optional names."""
        clean=transform(text) if transform is not None else text
        tokens=list(self.token.finditer(clean))
        found={};aliases=defaultdict(set)
        rank={C.SEARCH_KIND_WORD:0,C.SEARCH_KIND_PHRASE:1,C.SEARCH_KIND_ENTITY:2}
        def add(label,kind):
            label=C.SEARCH_SPACE.join(label.split()).strip(C.SEARCH_TERM_EDGE_CHARACTERS)
            if kind==C.SEARCH_KIND_ENTITY:
                components=label.split()
                while components and components[0].casefold() in self.stop:components.pop(0)
                while trim_entity_end and components and components[-1].casefold() in self.stop:components.pop()
                label=C.SEARCH_SPACE.join(components)
            parts=self.words(label)
            if not parts or (max_label_chars is not None and len(label)>max_label_chars) or parts[0] in self.stop or parts[-1] in self.stop:return
            k=self.key(label,stem_last=True,max_chars=max_key_chars)
            if not k or len(k)<min_key_chars:return
            if k not in found or rank[kind]>rank[found[k][1]]:found[k]=(label,kind)
            aliases[k].add(label)
        if proper is not None:
            for match in proper.finditer(clean):add(match.group(),C.SEARCH_KIND_ENTITY)
        lengths=sorted(set(phrase_lengths))
        if any(type(n) is not int or n<2 for n in lengths):raise ValueError(C.SEARCH_ERR_INVALID_PHRASE_LENGTHS)
        for i,m in enumerate(tokens):
            token=m.group()
            if len(token)<min_word_chars or token.casefold() in self.stop:continue
            add(token,C.SEARCH_KIND_WORD)
            for count in lengths:
                group=tokens[i:i+count]
                if len(group)!=count:continue
                if any(w.group().casefold() in self.stop or len(w.group())<min_word_chars for w in group):break
                if any(not clean[a.end():b.start()].isspace() for a,b in zip(group,group[1:])):break
                add(clean[group[0].start():group[-1].end()],C.SEARCH_KIND_PHRASE)
        return found,aliases

    def nearness(self,body,*,max_gap=None,max_span=None,min_word_chars=3,
                 allow_apostrophes=False,mask=None,sentences=None,bridge=None,
                 separator=None):
        """Ordered word pairs, gap count, and literal original character offsets.

        None means no gap/span cap. Supply these bounds for a local-proximity
        algorithm; worst-case work is quadratic without bounds.
        """
        for limit in (max_gap,max_span):
            if limit is not None and (type(limit) is not int or limit<0):
                raise ValueError(C.SEARCH_ERR_INVALID_PROXIMITY_BOUND)
        plain=mask.sub(lambda m:C.SEARCH_NUL*len(m.group()),body) if mask is not None else body
        sentences=sentences if sentences is not None else self.SENTENCES
        bridge=bridge if bridge is not None else self.BRIDGE
        separator=separator if separator is not None else self.SEPARATOR
        def eligible(word):
            return word not in self.stop and len(word)>=min_word_chars and (allow_apostrophes or C.SEARCH_APOSTROPHE not in word)
        for segment in sentences.finditer(plain):
            content=segment.group()
            tokens=list(self.token.finditer(content))
            words=[self.normalize(w.group()) for w in tokens]
            for i,left in enumerate(words):
                if not eligible(left):continue
                end_index=len(words) if max_gap is None else min(i+max_gap+2,len(words))
                for j in range(i+1,end_index):
                    join=content[tokens[j-1].end():tokens[j].start()]
                    if not (bridge.fullmatch(join) and separator.search(join)):break
                    start=segment.start()+tokens[i].start()
                    end=segment.start()+tokens[j].end()
                    if max_span is not None and end-start>max_span:break
                    right=words[j]
                    if right!=left and eligible(right):yield left,right,j-i-1,start,end

    @staticmethod
    def exact_query(ranges,tokens,query,*,joined=True):
        count=len(query)
        if not count:return None
        flat=C.SEARCH_EMPTY_TEXT.join(query)
        for idx in range(len(tokens)):
            if list(tokens[idx:idx+count])==list(query):
                return ranges[idx].start(),ranges[idx+count-1].end()
            if joined and tokens[idx]==flat:return ranges[idx].start(),ranges[idx].end()
        return None

    def match_terms(self,bodies,terms,*,mode=C.SEARCH_MATCH_AND,stem=False):
        """Match normalized query terms over a collection of text passages."""
        if mode not in (C.SEARCH_MATCH_AND,C.SEARCH_MATCH_OR):raise ValueError(C.SEARCH_ERR_MATCH_MODE)
        terms=list(terms);found=set()
        for body in bodies:found.update(self.words(body or C.SEARCH_EMPTY_TEXT,stem=stem))
        matched=[w for w in terms if w in found]
        return matched if (len(matched)==len(terms) if mode==C.SEARCH_MATCH_AND else bool(matched)) else None

    @staticmethod
    def quote_fts(text):
        return C.SEARCH_DOUBLE_QUOTE+text.replace(C.SEARCH_DOUBLE_QUOTE,C.SEARCH_ESCAPED_DOUBLE_QUOTE)+C.SEARCH_DOUBLE_QUOTE

    @staticmethod
    def phrase_variants(forms,*,max_phrases=None):
        forms=[tuple(f) for f in forms]
        size=1
        for f in forms:size*=len(f)
        if max_phrases is not None and size>max_phrases:
            raise ValueError(C.SEARCH_ERR_VARIANT_LIMIT)
        return [C.SEARCH_SPACE.join(p) for p in product(*forms)]

    @classmethod
    def fts_expression(cls,forms,*,mode=C.SEARCH_KIND_PHRASE,include_joined=False,max_phrases=None):
        forms=[tuple(f) for f in forms]
        if mode==C.SEARCH_MATCH_ALL:
            return C.SEARCH_FTS_AND.join(C.SEARCH_OPEN_PAREN+C.SEARCH_FTS_OR.join(map(cls.quote_fts,f))+C.SEARCH_CLOSE_PAREN for f in forms)
        if mode!=C.SEARCH_KIND_PHRASE:raise ValueError(C.SEARCH_ERR_INVALID_FTS_EXPRESSION_MODE)
        phrases=cls.phrase_variants(forms,max_phrases=max_phrases)
        if include_joined:phrases+=[C.SEARCH_EMPTY_TEXT.join(p.split()) for p in phrases]
        return C.SEARCH_FTS_OR.join(map(cls.quote_fts,dict.fromkeys(phrases)))

    @staticmethod
    def scan_prefix(rows,*,max_rows=None,max_chars=None,text=lambda row:row):
        """Complete candidate prefix plus lookahead; never truncate a body.

        A first oversized row is included to guarantee continuation progress.
        """
        if max_rows is not None and (type(max_rows) is not int or max_rows<1):raise ValueError(C.SEARCH_ERR_INVALID_ROW_BOUND)
        if max_chars is not None and (type(max_chars) is not int or max_chars<1):raise ValueError(C.SEARCH_ERR_INVALID_CHARACTER_BOUND)
        selected=[];characters=0
        for row in rows:
            size=len(text(row) or C.SEARCH_EMPTY_TEXT) if max_chars is not None else 0
            if (max_rows is not None and len(selected)>=max_rows) or (
                    selected and max_chars is not None and characters+size>max_chars):
                return selected,row
            selected.append(row);characters+=size
        return selected,None

    @staticmethod
    def excerpt(text,query,*,before=100,after=150,marker=C.SEARCH_ELLIPSIS):
        """Unicode casefolded literal match, original-character offsets."""
        needle=query.casefold()
        pos=text.casefold().find(needle)
        start=end=0
        if pos>=0 and needle:
            offset=0
            for i,ch in enumerate(text):
                nxt=offset+len(ch.casefold())
                if offset<=pos<nxt:start=i
                if offset<=pos+len(needle)-1<nxt:
                    end=i+1
                    break
                offset=nxt
        lo=max(0,start-before);hi=min(len(text),max(end,start+1)+after)
        return (marker if lo else C.SEARCH_EMPTY_TEXT)+text[lo:hi]+(marker if hi<len(text) else C.SEARCH_EMPTY_TEXT)

    @staticmethod
    def contains_all(text,query):
        """Case-insensitive substring AND of whitespace-separated terms."""
        haystack=text.casefold()
        return all(word in haystack for word in query.casefold().split())

    @staticmethod
    def find_text_page(stream,needle,byte_budget,deadline,state=None):
        """Search an authorized stream incrementally, returning continuation."""
        from Toolbox.Search.SearchStream import find_text_page
        return find_text_page(stream,needle,byte_budget,deadline,state)

    @staticmethod
    def bends_words(query):
        """Bend only plain alphabetic implicit-AND queries."""
        tokens=query.split() if query else []
        return bool(tokens and all(t.isalpha() and t not in C.SEARCH_FTS_OPERATORS for t in tokens))

    @classmethod
    def indexed_page(cls,db,query,args,*,exact_sql,stem_sql,recent_sql):
        """Execute a complete application-owned ranked SELECT, retaining actual query semantics."""
        bending=cls.bends_words(query)
        sql=stem_sql if bending else exact_sql if query else recent_sql
        params=dict(args)
        try:
            rows=db.execute(sql,params).fetchall()
        except sqlite3.OperationalError as exc:
            if not query or not any(x in str(exc).lower() for x in C.SEARCH_FTS_ERRORS):raise
            query=cls.quote_fts(query)
            params[C.SEARCH_QUERY_PARAM]=query
            bending=False
            rows=db.execute(exact_sql,params).fetchall()
        return rows,query,bending

    def matched_words(self,db,sql,entry_id,query,*,columns):
        """Return literal forms from SQLite highlights in the indexed columns."""
        key=uuid4().hex
        start=C.SEARCH_HIGHLIGHT_OPEN+key
        end=C.SEARCH_HIGHLIGHT_CLOSE+key
        row=db.execute(sql,(*((start,end)*columns),entry_id,query)).fetchone()
        pattern=re.compile(re.escape(start)+C.SEARCH_HIGHLIGHT_PATTERN+re.escape(end),re.DOTALL)
        return {word for text in (row or ()) for match in pattern.findall(text or C.SEARCH_EMPTY_TEXT) for word in self.words(match)}

    @staticmethod
    def tag_overview(tagged,*,small_page,min_freq,divisor,fallback_limit):
        """Count each tag once per ready result; distinguish incomplete tag coverage."""
        counts=Counter();coverage=Counter()
        for status,tags in tagged:
            coverage[status]+=1
            if status==C.SEARCH_TAG_READY:
                counts.update({t.strip() for t in tags.split(C.SEARCH_TAG_SEPARATOR) if t.strip()})
        n=sum(coverage.values())
        minimum=1 if n<=small_page else max(min_freq,(n+divisor-1)//divisor)
        ordered=sorted(counts.items(),key=lambda x:(-x[1],x[0]))
        selected=[(k,v) for k,v in ordered if v>=minimum]
        fallback=bool(ordered and not selected)
        if fallback:selected=ordered[:fallback_limit]
        return dict(results=n,tagged_results=coverage[C.SEARCH_TAG_READY],
                    ready_empty=coverage[C.SEARCH_TAG_EMPTY],pending=coverage[C.SEARCH_TAG_PENDING],
                    unsupported=coverage[C.SEARCH_TAG_UNSUPPORTED],minimum_frequency=minimum,
                    fallback=fallback,distinct_tags=len(counts),tags=[dict(keyword=k,frequency=v) for k,v in selected])

    @staticmethod
    def tag_sql(template,*,stop_words_sql,user_weight):
        """Compose domain source/output CTEs with the shared keyword algorithm."""
        algorithm=Path(__file__).with_name(C.SEARCH_TAG_SQL_NAME).read_text(encoding=C.SEARCH_SQL_ENCODING)
        algorithm=algorithm.replace(C.SEARCH_TAG_STOP_MARKER,stop_words_sql).replace(C.SEARCH_TAG_WEIGHT_MARKER,str(user_weight))
        return template.replace(C.SEARCH_TAG_ALGORITHM_MARKER,algorithm)

    @staticmethod
    def nearness_leads(rows,query,*,extract,weights,add,anchors=None,form_sets=None,text=lambda row:row):
        """Collect weighted nearby-word evidence; the caller owns evidence identity."""
        pair=tuple(query) if len(query)==2 else None
        variants=[set(f) for f in form_sets] if form_sets is not None else None
        leads={}
        for row in rows:
            for left,right,gap,start,end in extract(text(row)):
                neighbor=None
                if anchors is not None:
                    if (left in anchors)!=(right in anchors):neighbor=right if left in anchors else left
                elif variants is None:
                    if (left,right)==pair:neighbor=C.SEARCH_ORDERED_PAIR.format(left,right)
                    elif len(query)==1 and query[0] in (left,right):neighbor=right if query[0]==left else left
                elif len(variants)==2 and left in variants[0] and right in variants[1]:
                    neighbor=C.SEARCH_ORDERED_PAIR.format(*query)
                elif len(variants)==1 and ((left in variants[0])!=(right in variants[0])):
                    neighbor=right if left in variants[0] else left
                if neighbor is not None:
                    add(leads,neighbor,row,start,end,weights[gap],gap)
        return leads

    @staticmethod
    def add_ranked_lead(leads,label,key,group,weight,evidence):
        lead=leads.setdefault(key,dict(label=label,examples={}))
        previous=lead[C.SEARCH_LEAD_EXAMPLES].get(group)
        if previous is None or previous[0]<weight:
            lead[C.SEARCH_LEAD_EXAMPLES][group]=(weight,evidence)

    @staticmethod
    def ranked_leads(leads,*,offset=0,limit=None,evidence_limit,kind):
        ordered=sorted(leads.values(),key=lambda item:(
            -sum(weight for weight,_ in item[C.SEARCH_LEAD_EXAMPLES].values()),item[C.SEARCH_LEAD_LABEL].casefold()))
        result=[]
        for lead in ordered[offset:None if limit is None else offset+limit]:
            ranked=sorted(lead[C.SEARCH_LEAD_EXAMPLES].values(),key=lambda pair:-pair[0])
            chosen=[];kinds=set()
            for _,item in ranked:
                group=kind(item)
                if group not in kinds:
                    chosen.append(item);kinds.add(group)
            chosen.extend(item for _,item in ranked if item not in chosen)
            result.append(dict(label=lead[C.SEARCH_LEAD_LABEL],groups=len(lead[C.SEARCH_LEAD_EXAMPLES]),evidence=chosen[:evidence_limit]))
        return result,len(ordered)

    @staticmethod
    def execute_index_schema(db,text):
        """Apply complete caller-owned search DDL inside its existing transaction."""
        statement=C.SEARCH_EMPTY_TEXT
        for line in text.splitlines(keepends=True):
            statement+=line
            if sqlite3.complete_statement(statement):
                db.execute(statement)
                statement=C.SEARCH_EMPTY_TEXT
        if statement.strip():
            raise ValueError(C.SEARCH_ERR_INCOMPLETE_INDEX_SCHEMA)
