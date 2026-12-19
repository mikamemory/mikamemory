-- Additional read models, additive to current Memory schema.
CREATE VIEW IF NOT EXISTS memory_recent_info AS
SELECT r.*,substr(v.body,1,300) AS excerpt
FROM record_search_info r JOIN record_revision v USING(record_revision_id);
CREATE VIEW IF NOT EXISTS memory_project_info AS
SELECT p.*,(SELECT count(*) FROM record_tree t WHERE t.parent_id=p.project_id AND t.type<>'project') AS record_count
FROM project p;
CREATE VIEW IF NOT EXISTS memory_knowledge_info AS
SELECT r.*, CASE WHEN r.type='document' AND (r.project='Knowledge' OR substr(r.project,-12)=' / Knowledge') THEN 'knowledge'
 WHEN r.type='document' AND (r.project='Episodes' OR substr(r.project,-11)=' / Episodes') THEN 'episode'
 ELSE r.type END AS evidence_type FROM record_version r;

CREATE VIEW IF NOT EXISTS memory_child_info AS
SELECT r.*,CASE WHEN r.type='turn' THEN substr(v.body,1,1500) END AS body
FROM current_info r JOIN record_revision v USING(record_revision_id);

CREATE VIEW IF NOT EXISTS memory_revision_info AS
SELECT record_revision_id,record_id,revision,title,changed_utc,actor,reason FROM record_revision;

-- PromptLog read models over the integrated archive.
CREATE VIEW IF NOT EXISTS prompt_message_info AS SELECT m.Id AS id,c.Id AS conversation_record_id,
        c.ExternalId AS conversation_id,c.Title AS title,c.Source AS source,
        m.SequenceNumber AS sequence,m.Role AS role,m.CreatedAt AS timestamp,
        m.Content AS content
        FROM archive_Messages m JOIN archive_Conversations c ON c.Id=m.ConversationId;
CREATE VIEW IF NOT EXISTS prompt_message_metadata AS SELECT id,conversation_record_id,conversation_id,
        title,source,sequence,role,timestamp,length(coalesce(content,'')) AS content_length
        FROM prompt_message_info;
CREATE VIEW IF NOT EXISTS prompt_conversation_info AS SELECT c.Id AS id,c.Title AS title,c.ExternalId AS conversation_id,
        c.Source AS source,COUNT(m.id) AS message_count,MAX(m.timestamp) AS latest,
        MAX(m.id) AS last_message_id FROM archive_Conversations c
        LEFT JOIN prompt_message_info m ON m.conversation_record_id=c.Id
        GROUP BY c.Id;

-- Unified conversation browser provider, separate from PromptLog MCP's
-- historical conversation-id contract. The record ID disambiguates sources.
CREATE VIEW IF NOT EXISTS capture_conversation_base AS
 SELECT record_id AS id,key AS conversation_id,title,
 CASE WHEN json_extract(identity_attributes,'$.Source')='PromptLog' THEN 'PromptLog'
      WHEN json_extract(identity_attributes,'$.capture_source')='Unsloth' THEN 'Unsloth' END AS source,
 created_utc
 FROM current_base WHERE type='conversation' AND
 (json_extract(identity_attributes,'$.Source')='PromptLog' OR
  json_extract(identity_attributes,'$.capture_source')='Unsloth');
CREATE VIEW IF NOT EXISTS capture_message_info AS
 SELECT r.record_id AS id,c.id AS conversation_record_id,c.conversation_id,c.source,
 r.position AS sequence,coalesce(json_extract(r.identity_attributes,'$.Role'),r.speaker) AS role,
 r.created_utc AS timestamp,r.body AS content
 FROM current_base r JOIN capture_conversation_base c ON c.id=r.parent_record_id
 WHERE r.type='turn';
CREATE VIEW IF NOT EXISTS capture_conversation_info AS
 SELECT c.id,c.title,c.conversation_id,c.source,COUNT(m.id) AS message_count,
 MAX(m.timestamp) AS latest,MAX(m.id) AS last_message_id
 FROM capture_conversation_base c LEFT JOIN capture_message_info m ON m.conversation_record_id=c.id
 GROUP BY c.id;
