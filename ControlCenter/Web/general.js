"use strict";

async function generalSettings(){
 const root=await loadHtml(main,C.ASSET.GENERAL);
 const data=await call(C.ROUTE.ADMIN_GENERAL);
 if(!main.contains(root))return;
 unitPart(root,"folder").textContent=data[C.FIELD.DATABASE_FOLDER];
 unitPart(root,"legacy").hidden=!data.legacy_layout;
 for(const [name,path] of Object.entries(data.database_folders))unitPart(root,name.toLowerCase()).textContent=path;
}
