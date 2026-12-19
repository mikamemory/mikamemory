"use strict";

let orientationContext;

function orientationLive(ctx) {
    return orientationContext === ctx && main.contains(ctx.root);
}

// Match the text a literal pre/textarea in the previous HTML renderer displayed.
function orientationText(text) {
    return (text ?? C.FORMAT.EMPTY)
        .replace(C.ORIENTATION.PATTERN.LINE_ENDINGS, C.FORMAT.NEWLINE)
        .replace(C.ORIENTATION.PATTERN.INITIAL_NEWLINE, C.FORMAT.EMPTY);
}

function orientationNotice(ctx, text) {
    ctx.notice.textContent = text;
    ctx.notice.hidden = !text;
}

function selectOrientationTab(event, tab) {
    event.preventDefault();
    const ctx = orientationContext;
    if (!ctx || !orientationLive(ctx) || ctx.saving || !ctx.tabs.contains(tab)) return;
    const key = new URL(tab.href).searchParams.get(C.FIELD.TAB);
    if (key !== ctx.key && ctx.docs && Object.hasOwn(ctx.docs, key)) {
        renderOrientation(ctx, ctx.docs, key);
    }
}

function renderOrientation(ctx, docs, selected, message = C.FORMAT.EMPTY) {
    const O = C.ORIENTATION;
    const entries = Object.entries(docs);
    const key = Object.hasOwn(docs, selected) ? selected : entries[0]?.[0];
    const record = docs[key];
    ctx.key = key;
    ctx.record = record;
    if (ctx.renderedDocs !== docs) {
        ctx.tabs.replaceChildren(...entries.map(([id, doc]) => {
            const tab = ctx.tab.content.firstElementChild.cloneNode(true);
            tab.textContent = doc.title;
            tab.href = O.QUERY + new URLSearchParams({[C.FIELD.TAB]: id});
            return tab;
        }));
        ctx.renderedDocs = docs;
    }
    for (const [index, tab] of Array.from(ctx.tabs.children).entries()) {
        const active = entries[index][0] === key;
        tab.classList.toggle(O.ACTIVE, active);
        tab.setAttribute(C.ATTR.ARIA_CURRENT, active ? O.PAGE : O.INACTIVE);
    }
    ctx.tabs.hidden = !record;
    ctx.title.textContent = record?.title ?? O.TEXT.FALLBACK_TITLE;
    ctx.description.textContent = record?.description ?? C.FORMAT.EMPTY;
    ctx.description.hidden = !record;
    ctx.view?.remove();
    ctx.view = null;
    orientationNotice(ctx, message || (record ? C.FORMAT.EMPTY : O.TEXT.NO_DOCUMENTS));
    if (!record) return;

    const editable = [C.TOKEN.SHARED, C.TOKEN.USER].includes(record.maintained_by) &&
        record.status !== C.STATUS.AMBIGUOUS;
    let view;
    if (editable) {
        view = ctx.editor.content.firstElementChild.cloneNode(true);
        const input = view.elements[C.FIELD.TEXT];
        input.id = key.replaceAll(C.FORMAT.UNDERSCORE, C.FORMAT.HYPHEN) + O.TEXT_ID_SUFFIX;
        input.value = orientationText(record.body);
        const label = view.querySelector(C.TAG.LABEL);
        label.htmlFor = input.id;
        label.textContent = record.title + O.TEXT.DOCUMENT;
        view.querySelector(O.SELECTOR.STATUS).textContent = record.modified ? O.TEXT.MODIFIED : O.TEXT.ORIGINAL;
        view.querySelector(O.SELECTOR.RESET).disabled = !record.modified || record.original_body == null;
        view.querySelector(C.TAG.PRE).textContent = orientationText(record.original_body);
    } else if (record.status === O.OK) {
        view = ctx.readonly.content.firstElementChild.cloneNode(true);
        view.textContent = orientationText(record.body);
    } else {
        const detail = Object.hasOwn(O.TEXT.STATUS, record.status) ? O.TEXT.STATUS[record.status] : O.TEXT.UNAVAILABLE;
        view = ctx.unavailable.content.firstElementChild.cloneNode(true);
        view.textContent = detail;
        if (record.maintained_by === O.LLM && record.status === O.MISSING) {
            view.textContent += O.TEXT.LLM_MISSING;
        }
    }
    ctx.view = view;
    ctx.slot.before(view);
}

async function loadOrientation(ctx, key, message = C.FORMAT.EMPTY) {
    try {
        const docs = await call(C.ROUTE.MEMORY_ORIENTATION);
        if (orientationLive(ctx)) {
            ctx.docs = docs;
            renderOrientation(ctx, docs, key, message);
        }
    } catch (error) {
        if (orientationLive(ctx)) orientationNotice(ctx, [message, error.message].filter(Boolean).join(C.FORMAT.SPACE));
    }
}

async function saveOrientation(event) {
    event.preventDefault();
    const ctx = orientationContext;
    if (!ctx || !orientationLive(ctx) || ctx.saving || ctx.view !== event.currentTarget) return;
    const O = C.ORIENTATION;
    const reset = event.submitter?.value === O.RESET;
    const key = ctx.key;
    ctx.saving = true;
    await withWorkIndicator(async () => {
        try {
            await call(C.ROUTE.MEMORY_ORIENTATION, {
                key,
                body: ctx.view.elements[C.FIELD.TEXT].value,
                expected_revision: ctx.record.edit_revision,
                reset
            });
            if (orientationLive(ctx)) await loadOrientation(ctx, key, reset ? O.TEXT.RESET : O.TEXT.SAVED);
        } catch (error) {
            if (orientationLive(ctx)) orientationNotice(ctx, error.message);
        } finally {
            ctx.saving = false;
        }
    });
}

async function orientation() {
    const root = await loadHtml(main, C.ASSET.ORIENTATION);
    const S = C.ORIENTATION.SELECTOR;
    orientationContext = {
        root,
        tabs: root.querySelector(S.TABS),
        title: root.querySelector(S.TITLE),
        description: root.querySelector(S.DESCRIPTION),
        notice: root.querySelector(S.NOTICE),
        slot: root.querySelector(S.BODY),
        tab: root.querySelector(S.TAB),
        unavailable: root.querySelector(S.UNAVAILABLE),
        editor: root.querySelector(S.EDITOR),
        readonly: root.querySelector(S.READONLY),
        docs: null,
        renderedDocs: null,
        saving: false
    };
    await loadOrientation(orientationContext);
}
