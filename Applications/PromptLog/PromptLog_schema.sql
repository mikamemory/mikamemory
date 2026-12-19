-- Original standalone archive schema and trusted views.
CREATE TABLE IF NOT EXISTS archive_Projects (
        Id INTEGER NOT NULL PRIMARY KEY, ExternalId TEXT, Name TEXT NOT NULL,
        Source TEXT NOT NULL, CreatedAt TEXT, UpdatedAt TEXT, ImportedAt TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS archive_Conversations (
        Id INTEGER NOT NULL PRIMARY KEY, ExternalId TEXT, Title TEXT NOT NULL,
        Source TEXT NOT NULL, Project TEXT, ExternalProjectId TEXT, CreatedAt TEXT,
        UpdatedAt TEXT, ImportedAt TEXT NOT NULL, ProjectId INTEGER,
        FOREIGN KEY(ProjectId) REFERENCES archive_Projects(Id));

CREATE TABLE IF NOT EXISTS archive_Messages (
        Id INTEGER NOT NULL PRIMARY KEY, ConversationId INTEGER NOT NULL,
        ExternalId TEXT, ParentExternalId TEXT, SequenceNumber INTEGER NOT NULL,
        Role TEXT NOT NULL, Content TEXT, CreatedAt TEXT,
        FOREIGN KEY(ConversationId) REFERENCES archive_Conversations(Id));

CREATE INDEX IF NOT EXISTS archive_message_conversation ON archive_Messages(ConversationId,SequenceNumber);

CREATE UNIQUE INDEX IF NOT EXISTS pindala_archive_sequence ON archive_Messages(ConversationId,SequenceNumber);

CREATE VIEW prompt_message_info AS SELECT m.Id AS id,c.Id AS conversation_record_id,
        c.ExternalId AS conversation_id,c.Title AS title,c.Source AS source,
        m.SequenceNumber AS sequence,m.Role AS role,m.CreatedAt AS timestamp,
        m.Content AS content
        FROM archive_Messages m JOIN archive_Conversations c ON c.Id=m.ConversationId;

CREATE VIEW prompt_message_metadata AS SELECT id,conversation_record_id,conversation_id,
        title,source,sequence,role,timestamp,length(coalesce(content,'')) AS content_length
        FROM prompt_message_info;

CREATE VIEW prompt_conversation_info AS SELECT c.Id AS id,c.Title AS title,c.ExternalId AS conversation_id,
        c.Source AS source,COUNT(m.id) AS message_count,MAX(m.timestamp) AS latest,
        MAX(m.id) AS last_message_id FROM archive_Conversations c
        LEFT JOIN prompt_message_info m ON m.conversation_record_id=c.Id
        GROUP BY c.Id;
