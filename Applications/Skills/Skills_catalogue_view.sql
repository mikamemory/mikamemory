-- A catalogue row remains visible before its tags or bibliography are ready.
CREATE VIEW IF NOT EXISTS skills_catalogue AS
SELECT b.id, b.title, t.book_id AS tagged_book_id, t.tags,
       b.bibliographic_subjects, b.published_description,
       b.bibliographic_sources, b.bibliographic_status
FROM book AS b
LEFT JOIN book_content_tags AS t ON t.book_id=b.id;
