"""Reusable components extracted from the original application UI.

No database selection, domain imports, service lifecycle or owner authentication.
Callers supply the navigation, approved data, and the handlers for their forms.
"""

from Toolbox.UI import constants as C
from pathlib import Path
from html import escape
from Toolbox.UI.UI import UI, HTML
from Toolbox.UI.constants import (UI_TEMPLATE_DIRECTORY, UI_EDITOR_ROWS, UI_JAVASCRIPT_ASSET,
    UI_JSON_RENDERER_ROUTE, UI_STATIC_ASSETS, UI_STATIC_DIRECTORY)

class Components:
    """Original administration shell, explorer, controls, tables and assets."""
    def __init__(self,assets=None):
        self.root=Path(assets) if assets is not None else Path(__file__).resolve().parent
        self.ui=UI()
    def render(self,name,**values):
        return self.ui.render_from(self.root/UI_TEMPLATE_DIRECTORY,name,**values)
    def nav(self,items,selected):
        return self.ui.join(self.render(C.UI_NAV_ITEM_TEMPLATE,url=path,label=title,
            css_class=C.UI_ACTIVE_CLASS if path==selected else C.UI_EMPTY_TEXT) for path,title in items)
    def tabs(self,items,selected,label):
        return HTML(C.UI_TABS_MARKUP_TEMPLATE.format(label=self.text(label), items=self.nav(items, selected)))
    def header(self,title,subtitle,actions=HTML(C.UI_EMPTY_TEXT)):
        return self.render(C.UI_HEADER_TEMPLATE,title=title,initial=title[:1],subtitle=subtitle,actions=actions)
    def page(self,title,nav,selected,body):
        return self.render(C.UI_PAGE_TEMPLATE,title=title,header=self.header(title,C.UI_ADMINISTRATION_SUBTITLE),navigation=self.nav(nav,selected),body=body)
    def explorer(self,title,nav,selected,endpoint):
        actions=HTML(C.UI_EXPLORER_ACTIONS_MARKUP)
        return self.render(C.UI_EXPLORER_TEMPLATE,title=title,header=self.header(title,C.UI_EXPLORER_SUBTITLE,actions),
            navigation=self.nav(nav,selected),endpoint=endpoint)
    @staticmethod
    def text(value):
        return escape(str(value if value is not None else C.UI_EMPTY_TEXT),quote=True)
    def select(self,name,options,selected):
        """Render a labeled-by-caller choice from supplied (value,label) pairs."""
        choices=[]
        for value,label in options:
            choices.append(C.UI_OPTION_MARKUP_TEMPLATE.format(value=self.text(value), attribute=C.UI_OPTION_SELECTED_ATTRIBUTE if value == selected else C.UI_EMPTY_TEXT, label=self.text(label)))
        return HTML(C.UI_SELECT_MARKUP_TEMPLATE.format(name=self.text(name), choices=C.UI_EMPTY_TEXT.join(choices)))

    def link(self,path,label):
        return HTML(C.UI_LINK_MARKUP_TEMPLATE.format(path=self.text(path), label=self.text(label)))
    def text_editor(self,*,url,csrf,revision,label,current,original,modified,status,explanation,field_id=C.UI_EDITOR_FIELD_ID,rows=UI_EDITOR_ROWS):
        """Reusable revision-checked text form; callers own validation and storage."""
        e=self.text
        return HTML(C.UI_TEXT_EDITOR_MARKUP_TEMPLATE.format(url=e(url), csrf=e(csrf), revision=e(revision), field_id=e(field_id), label=e(label), status=e(status), field_id_2=e(field_id), rows=e(rows), current=e(current), attribute=C.UI_EMPTY_TEXT if modified else C.UI_BUTTON_DISABLED_ATTRIBUTE, explanation=e(explanation), original=e(original)))

    def notice(self,text):
        return self.render(C.UI_NOTICE_TEMPLATE,message=text)

    def section(self,title,body):
        if not isinstance(body,HTML):raise TypeError(C.UI_ERR_EXPECTED_RENDERED_COMPONENT)
        return HTML(C.UI_SECTION_MARKUP_TEMPLATE.format(title=self.text(title), body=body))
    def table(self,headers,rows,*,css_class=C.UI_EMPTY_TEXT):
        head=self.ui.join(self.render(C.UI_TABLE_HEADER_TEMPLATE,value=x) for x in headers)
        body=self.ui.join(self.render(C.UI_TABLE_ROW_TEMPLATE,cells=self.ui.join(
            self.render(C.UI_TABLE_CELL_TEMPLATE,value=x) for x in row)) for row in rows)
        return self.render(C.UI_TABLE_TEMPLATE,headers=head,rows=body,css_class=css_class)
    def record(self,value):
        return self.ui.json_view(value,title=C.UI_STORED_FIELDS_TITLE)
    def asset(self,path):
        if path==UI_JSON_RENDERER_ROUTE:
            return self.ui.asset(UI_JAVASCRIPT_ASSET),C.UI_JAVASCRIPT_MIME_TYPE
        item=UI_STATIC_ASSETS.get(path)
        if item:return self.ui.files.read_bytes(self.root/UI_STATIC_DIRECTORY/item[0]),item[1]
        return None
