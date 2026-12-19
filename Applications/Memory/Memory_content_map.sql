WITH content AS (
    SELECT
        r.id,
        r.project_id,
        coalesce(r.project, r.type) AS project,
        r.display_title AS title,
        coalesce(
            date(r.changed_utc),
            date(r.created_utc),
            date(c.source_utc),
            date(c.created_utc)
        ) AS DateInfo,
        CASE WHEN c.status = 'ready'
             THEN c.context_tag
        END AS content_tags
    FROM record_tree r
    LEFT JOIN context_tags_view c
        ON c.record_id = r.id
    WHERE r.type NOT IN (
        'mailbox_message', 'turn',
        'capture_original', 'capture_snapshot',
        'archive_project', 'project'
    )
    AND lower(r.display_title) NOT LIKE '%.xlsx'
    AND lower(r.display_title) NOT LIKE '%.docx'
    AND lower(r.display_title) NOT LIKE '%.pdf'
    AND lower(r.display_title) NOT LIKE '%.pptx'
),
folded AS (
    SELECT project, project_id,
           lower(title) AS title_key,
           min(title) AS title,
           max(DateInfo) AS DateInfo,
           count(*) AS record_count
    FROM content
    GROUP BY project, project_id, lower(title)
),
tags AS (
    SELECT DISTINCT
        c.project, c.project_id,
        lower(c.title) AS title_key,
        trim(j.value) AS tag
    FROM content c
    CROSS JOIN json_each(
        '[' || replace(json_quote(coalesce(c.content_tags, '')), ';', '","') || ']'
    ) j
    WHERE trim(j.value) <> ''
),
tag_groups AS (
    SELECT project, project_id, title_key,
           group_concat(tag, '; ' ORDER BY tag) AS content_tags
    FROM tags
    GROUP BY project, project_id, title_key
)
SELECT f.project, f.title, f.DateInfo, f.record_count,
       t.content_tags, f.project_id
FROM folded f
LEFT JOIN tag_groups t
    ON t.project = f.project
   AND t.project_id IS f.project_id
   AND t.title_key = f.title_key
ORDER BY f.project, f.DateInfo DESC, f.title, f.project_id;
