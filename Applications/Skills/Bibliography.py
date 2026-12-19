"""Public bibliographic metadata, not claims about indexed source coverage."""
from __future__ import annotations
import html,json,re,time,unicodedata
from urllib.request import Request,urlopen
from urllib.parse import urlencode,quote
from urllib.error import HTTPError,URLError
from Applications.Skills import constants as C

def normalized(text):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",text).casefold()))

def title_matches(a,b):
    a=normalized(a);b=normalized(b)
    if a.startswith("the "):a=a[4:]
    if b.startswith("the "):b=b[4:]
    return bool(a and b and a==b)

def isbn_valid(value):
    v=re.sub(r"[^0-9Xx]","",value).upper()
    if len(v)==10 and v[:9].isdigit() and (v[-1].isdigit() or v[-1]=="X"):
        return sum((10-i)*(10 if x=="X" else int(x)) for i,x in enumerate(v))%11==0
    if len(v)==13 and v.isdigit() and v[:3] in ("978","979"):
        return sum(int(x)*(1 if i%2==0 else 3) for i,x in enumerate(v))%10==0
    return False

def identifiers(text):
    # Explicitly labelled ISBNs only: avoid arbitrary numeric strings.
    result=[]
    for m in re.finditer(r"(?i)\b(?:e-?ISBN|ISBN)(?:-1[03])?\s*[: ]*([0-9][0-9Xx -]{8,24})",text):
        candidate=re.sub(r"[^0-9Xx]","",m.group(1)).upper()
        for n in (13,10):
            v=candidate[:n]
            if len(v)==n and isbn_valid(v) and v not in result:result.append(v)
    # DOI labels in source front matter are candidates, never accepted without title match.
    dois=list(dict.fromkeys(x.rstrip(".,;)]") for x in re.findall(r"(?i)(?:\bdoi\s*:\s*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/[^\s<>\"]+)",text)))
    return result,dois

def clean_description(value):
    if isinstance(value,dict):value=value.get("value")
    if not isinstance(value,str):return None
    return html.unescape(re.sub(r"<[^>]+>"," ",value)).strip() or None

def subjects(value):
    if not isinstance(value,list):return []
    return list(dict.fromkeys(x.strip() for x in value if isinstance(x,str) and x.strip()))

class Bibliography:
    def __init__(self,settings,*,fetch=None):
        self.settings=settings
        self.fetch=fetch or self._fetch
        self.last_open_library=0
        self.errors=[]
    def setting(self,key):
        return self.settings.get(key,default=C.SKILLS_BIBLIO_DEFAULTS[key])
    def _fetch(self,url):
        if url.startswith(self.setting("bibliographic_open_library")+"/"):
            time.sleep(max(0,self.setting("bibliographic_open_library_interval")-(time.monotonic()-self.last_open_library)))
            self.last_open_library=time.monotonic()
        with urlopen(Request(url,headers={"User-Agent":self.setting("bibliographic_user_agent"),"Accept":"application/json"}),timeout=self.setting("bibliographic_timeout")) as r:
            return json.load(r)
    def get(self,url):
        try:
            data=self.fetch(url)
            if not isinstance(data,dict):raise ValueError("Unexpected bibliographic response")
            return data
        except (HTTPError,URLError,OSError,ValueError) as e:
            if not isinstance(e,HTTPError) or e.code!=404:self.errors.append(f"{type(e).__name__}: {e}")
            return {}
    def lookup(self,title,original,*,author=None):
        self.errors=[]
        ol=self.setting("bibliographic_open_library").rstrip("/")
        cr=self.setting("bibliographic_crossref").rstrip("/")
        n=self.setting("bibliographic_search_results")
        result={"subjects":[],"description":None,"sources":[],"status":"unmatched"}
        def merge(data,url,method,*,subkey="subjects",desckey="description"):
            ss=subjects(data.get(subkey));desc=clean_description(data.get(desckey))
            fields=[]
            if ss and not result["subjects"]:result["subjects"]=ss;fields.append("subjects")
            if desc and not result["description"]:result["description"]=desc;fields.append("description")
            result["sources"].append({"url":url,"method":method,"title":data.get("title"),"fields":fields})
        def works(key,method):
            if not isinstance(key,str) or not re.fullmatch(r"/works/OL\d+W",key):return False
            url=ol+key+".json";d=self.get(url)
            if not d or not title_matches(title,d.get("title","")):return False
            merge(d,url,method);return True
        def author_matches(names):
            if not author:return True
            return any(normalized(author) in normalized(x) for x in names if isinstance(x,str))
        isbns,dois=identifiers(original)
        # Match edition title as well as validated identifier; referenced books are common.
        for isbn in isbns:
            url=ol+"/isbn/"+isbn+".json";d=self.get(url)
            if d and title_matches(title,d.get("title","")):
                merge(d,url,"isbn+title")
                for work in d.get("works",[]):
                    if works(work.get("key"),"isbn+work"):break
                break
        if not result["sources"] or not result["description"] or not result["subjects"]:
            params={"title":title,"fields":"key,title,author_name,edition_count","limit":n}
            if author:params["author"]=author
            d=self.get(ol+"/search.json?"+urlencode(params))
            matches=[x for x in d.get("docs",[]) if title_matches(title,x.get("title","")) and author_matches(x.get("author_name",[]))]
            if len(matches)==1:
                works(matches[0].get("key"),"title+author" if author else "unique exact title")
            elif author and matches:
                # Duplicate work records are common. Prefer the leading catalogue work
                # only when title and known author agree and the edition count is unique.
                ranked=sorted(matches,key=lambda x:x.get("edition_count",0),reverse=True)
                if ranked[0].get("edition_count",0)>ranked[1].get("edition_count",0):
                    works(ranked[0].get("key"),"title+author; leading catalogue work; edition unverified")
        if not result["description"] or not result["subjects"]:
            def crossref_match(d,method):
                titles=d.get("title") or []
                if not titles or not title_matches(title,titles[0]):return False
                if author and not author_matches([x.get("family","") for x in d.get("author",[])]):return False
                doi=d.get("DOI")
                if not doi:return False
                merge(d,cr+"/works/"+quote(doi,safe="/"),method,subkey="subject",desckey="abstract")
                return True
            for doi in dois:
                d=self.get(cr+"/works/"+quote(doi,safe="/")).get("message",{})
                if crossref_match(d,"doi+title"):break
            if not result["description"] or not result["subjects"]:
                params={"query.title":title,"rows":n}
                if author:params["query.author"]=author
                items=self.get(cr+"/works?"+urlencode(params)).get("message",{}).get("items",[])
                matches=[d for d in items if d.get("title") and title_matches(title,d["title"][0]) and author_matches([x.get("family","") for x in d.get("author",[])])]
                if len(matches)==1 and matches[0].get("type") not in ("book-review","review","peer-review"):
                    if not result["sources"] or matches[0].get("type") in ("book","monograph","reference-book","edited-book"):
                        crossref_match(matches[0],"title+author" if author else "unique exact title")
        if result["subjects"] and result["description"]:result["status"]="complete"
        elif result["subjects"] or result["description"]:result["status"]="partial"
        elif result["sources"]:result["status"]="matched_no_fields"
        elif self.errors:result["status"]="unavailable"
        if self.errors:result["errors"]=self.errors
        return result
