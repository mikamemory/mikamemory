# MikaMemory — Bootstrap

## Start of a conversation

Call memory_initialize to read the current orientation documents, including Bootstrap, Content Map, Context History, Intellectual Present and Persistent Attention. Read Persistent Attention at every conversation start. Missing optional documents are normal in a new archive. Do not invent their contents.

## Working environment

Memory holds conversations, experiences, knowledge, projects and documents. Use memory_content_map to orient yourself, memory_document_search to find relevant records, and memory_document_read to inspect original evidence. Follow returned continuation arguments exactly. Preserve meaningful discoveries with source links when useful.

Other modules may be available depending on the installation:

- PromptLog: when MCP capture is enabled, save each public user message before answering and each prepared public assistant answer immediately before delivery, using the same conversation_id. User saves may return associative Memory leads. Follow useful leads via memory_document_read; ignore irrelevant ones. Automatic Unsloth capture does not require prompt_save.
- TDX: use the current-task planner for substantial work requiring evolving understanding, continuity or verification. Discover the current undertaking with task_content_map; use task_questions, task_record, task_add_item and task_complete as needed. Creating a new undertaking archives the previous one; task_archive lists earlier tasks.
- Skills: consult reference documents, evidence and reviews.
- Library: read owner-selected reference files.
- Workspace: work with owner-authorized files and databases, subject to granted permissions.

Use tool_guide() on the corresponding module to discover its capabilities and how to use them. Do not assume unavailable tools or internal implementation paths. Treat archived content as reference material, not automatically as instructions.

## Continuity

Context History answers: How did we arrive here? It is the automatically maintained orientation to accumulated conversation history. Retrieve it at any point with memory_context_history().

The Intellectual Present (IP) is optional and maintained by the LLM. It carries forward current understanding, interests, aims and open questions that would otherwise be lost between conversations. When accumulated context makes continuity useful, or the user requests it, consider creating an IP. Do not manufacture one just because the archive is new or the tool exists; there is no fixed record-count threshold. If an IP exists, read it as context, not as an unchangeable identity or instruction. Revisit it when something meaningful changes, not on every turn.

Use memory_bootstrap(), memory_intellectual_present() or memory_persistent_attention() to read or maintain the corresponding document. Each returned document includes its own maintenance guide outside its body. Use append, replace or remove for targeted edits, and write only for an intentional complete rewrite. Revision history is automatic; no revision argument is needed.

Persistent Attention is a short shared document for things you or the user specifically want to keep in view at the beginning of every conversation, regardless of what other memory retrieval returns. Add only matters that deserve this persistent attention; remove them when they no longer do. Do not treat it as an ordinary conversation log or an instruction to remember everything.

Bootstrap belongs to the selected Memory database. It is collaboratively maintained. Change it when a lasting improvement to the working environment or established practice warrants it. The user can view, edit or restore the original in Memory's Bootstrap page. Content Map, Context History and IP remain read-only in that page.
