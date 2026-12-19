
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS book(id INTEGER PRIMARY KEY,title TEXT NOT NULL,sha256 TEXT UNIQUE NOT NULL,source_name TEXT NOT NULL,original TEXT NOT NULL,bibliographic_subjects TEXT,published_description TEXT,bibliographic_sources TEXT,bibliographic_status TEXT);
CREATE TABLE IF NOT EXISTS book_content_tags(book_id INTEGER PRIMARY KEY REFERENCES book(id) ON DELETE CASCADE,tags TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS section(id INTEGER PRIMARY KEY,book_id INTEGER NOT NULL REFERENCES book(id),ordinal INTEGER NOT NULL,title TEXT NOT NULL,start INTEGER NOT NULL,end INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS paragraph(id INTEGER PRIMARY KEY,section_id INTEGER NOT NULL REFERENCES section(id),ordinal INTEGER NOT NULL,start INTEGER NOT NULL,end INTEGER NOT NULL,text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS para_section ON paragraph(section_id,ordinal);
CREATE VIRTUAL TABLE cdx_paragraph_fts USING fts5(
        text, content='paragraph', content_rowid='id',
        tokenize='unicode61 remove_diacritics 0');
CREATE TRIGGER cdx_fts_insert AFTER INSERT ON paragraph BEGIN
        INSERT INTO cdx_paragraph_fts(rowid,text) VALUES(new.id,new.text); END;
CREATE TRIGGER cdx_fts_delete AFTER DELETE ON paragraph BEGIN
        INSERT INTO cdx_paragraph_fts(cdx_paragraph_fts,rowid,text)
        VALUES('delete',old.id,old.text); END;
CREATE TRIGGER cdx_fts_update AFTER UPDATE OF id,text ON paragraph BEGIN
        INSERT INTO cdx_paragraph_fts(cdx_paragraph_fts,rowid,text)
        VALUES('delete',old.id,old.text);
        INSERT INTO cdx_paragraph_fts(rowid,text) VALUES(new.id,new.text); END;
CREATE VIEW skills_book_info AS SELECT id,title,sha256 FROM book;
CREATE VIEW skills_passage_info AS SELECT p.id AS paragraph_id,p.section_id,p.ordinal,
        p.text AS content,s.title AS section,s.ordinal AS section_ordinal,
        b.id AS book_id,b.title AS title,b.sha256 AS book_sha256,b.source_name
        FROM paragraph p JOIN section s ON s.id=p.section_id JOIN book b ON b.id=s.book_id;
INSERT INTO cdx_paragraph_fts(cdx_paragraph_fts) VALUES('rebuild');
-- BEGIN STEM RETRIEVAL

CREATE VIRTUAL TABLE IF NOT EXISTS cdx_paragraph_stem_fts USING fts5(
 text, content='paragraph', content_rowid='id', tokenize='porter unicode61 remove_diacritics 0');
CREATE TRIGGER IF NOT EXISTS cdx_stem_insert AFTER INSERT ON paragraph BEGIN
 INSERT INTO cdx_paragraph_stem_fts(rowid,text) VALUES(new.id,new.text); END;
CREATE TRIGGER IF NOT EXISTS cdx_stem_delete AFTER DELETE ON paragraph BEGIN
 INSERT INTO cdx_paragraph_stem_fts(cdx_paragraph_stem_fts,rowid,text) VALUES('delete',old.id,old.text); END;
CREATE TRIGGER IF NOT EXISTS cdx_stem_update AFTER UPDATE OF id,text ON paragraph BEGIN
 INSERT INTO cdx_paragraph_stem_fts(cdx_paragraph_stem_fts,rowid,text) VALUES('delete',old.id,old.text);
 INSERT INTO cdx_paragraph_stem_fts(rowid,text) VALUES(new.id,new.text); END;

-- END STEM RETRIEVAL
