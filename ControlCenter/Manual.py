"""Single generated module manual shared by MCP and Control Center."""
from collections import Counter
import json

from Toolbox.MCP import MCP
from ControlCenter import constants as C


def compact(value):
    return json.dumps(value,ensure_ascii=False,separators=C.CONTROL_MANUAL_JSON_SEPARATORS)


def schema_without_titles(schema):
    """Remove only display annotations, never keys named title in data schemas."""
    if not isinstance(schema,dict):return schema
    result={}
    for key,value in schema.items():
        if key==C.CONTROL_MANUAL_SCHEMA_TITLE:continue
        if key in C.CONTROL_MANUAL_PROPERTY_MAPS and isinstance(value,dict):
            value={name:schema_without_titles(child) for name,child in value.items()}
        elif key in C.CONTROL_MANUAL_SCHEMA_MAPS:
            value=schema_without_titles(value)
        elif key in C.CONTROL_MANUAL_SCHEMA_LISTS and isinstance(value,list):
            value=[schema_without_titles(child) for child in value]
        result[key]=value
    return result


def describe_schema(schema):
    """Field-oriented Markdown, with exact compact JSON for constraints."""
    schema=schema_without_titles(schema)
    if not isinstance(schema,dict):
        return [C.CONTROL_MANUAL_SCHEMA_REMAINDER.format(schema=compact(schema))]
    rest=dict(schema)
    properties=rest.pop(C.CONTROL_MANUAL_SCHEMA_PROPERTIES,None)
    required=rest.pop(C.CONTROL_MANUAL_SCHEMA_REQUIRED,[])
    definitions=rest.pop(C.CONTROL_MANUAL_SCHEMA_DEFS,{})
    description=rest.pop(C.CONTROL_MANUAL_SCHEMA_DESCRIPTION,None)
    lines=[description] if description else []
    if properties is not None:
        if not properties:lines.append(C.CONTROL_MANUAL_NONE)
        for name,field in properties.items():
            value=dict(field) if isinstance(field,dict) else field
            description=value.pop(C.CONTROL_MANUAL_SCHEMA_DESCRIPTION,None) if isinstance(value,dict) else None
            lines.append(C.CONTROL_MANUAL_FIELD.format(name=name,
                presence=C.CONTROL_MANUAL_REQUIRED if name in required else C.CONTROL_MANUAL_OPTIONAL,
                schema=compact(value),description=C.CONTROL_MANUAL_DESCRIPTION_PREFIX+description if description else C.CONTROL_MANUAL_EMPTY))
        # Retain required constraints even when they reference undeclared fields.
        missing=[name for name in required if name not in properties]
        if missing:rest[C.CONTROL_MANUAL_SCHEMA_REQUIRED]=missing
    elif required:
        rest[C.CONTROL_MANUAL_SCHEMA_REQUIRED]=required
    if rest:lines.append(C.CONTROL_MANUAL_SCHEMA_REMAINDER.format(schema=compact(rest)))
    for name,value in definitions.items():
        lines.append(C.CONTROL_MANUAL_DEFINITION.format(name=name))
        lines.extend(describe_schema(value))
    return lines


def grouped(contracts):
    """Group by shared operation prefixes; descriptions explain semantics."""
    shared={C.CONTROL_MANUAL_TOOL,C.CONTROL_MANUAL_RUNTIME_TOOL}
    prefixes={}
    for name in contracts:
        if name in shared:continue
        parts=name.split(C.CONTROL_MANUAL_SEPARATOR)
        prefixes[name]=[C.CONTROL_MANUAL_SEPARATOR.join(parts[:i]) for i in range(1,len(parts))]
    counts=Counter(p for values in prefixes.values() for p in values)
    groups={}
    for name,contract in contracts.items():
        if name in shared:group=C.CONTROL_MANUAL_GROUP_SHARED
        else:
            group=next((p.replace(C.CONTROL_MANUAL_SEPARATOR,C.CONTROL_MANUAL_SPACE).capitalize()
                        for p in reversed(prefixes[name]) if counts[p]>1),C.CONTROL_MANUAL_GROUP_OTHER)
        groups.setdefault(group,[]).append((name,contract))
    return groups


def render_manual(module,instructions,contracts):
    lines=[C.CONTROL_MANUAL_HEADING.format(module=module),C.CONTROL_MANUAL_INTRO,
           C.CONTROL_MANUAL_INSTRUCTIONS,instructions or C.CONTROL_MANUAL_NO_INSTRUCTIONS]
    for group,tools in grouped(contracts).items():
        lines.append(C.CONTROL_MANUAL_GROUP.format(name=group))
        for name,contract in tools:
            lines.extend((C.CONTROL_MANUAL_TOOL_HEADING.format(name=name),
                          contract.get(C.CONTROL_MANUAL_SCHEMA_DESCRIPTION) or C.CONTROL_MANUAL_NO_DESCRIPTION))
            lines.append(C.CONTROL_MANUAL_ARGUMENTS)
            lines.extend(describe_schema(contract[C.CONTROL_MANUAL_INPUT_SCHEMA]))
            if C.CONTROL_MANUAL_OUTPUT_SCHEMA in contract:
                output=schema_without_titles(contract[C.CONTROL_MANUAL_OUTPUT_SCHEMA])
                if output!=C.CONTROL_MANUAL_DEFAULT_OUTPUT:
                    lines.append(C.CONTROL_MANUAL_RESULT_LABEL)
                    lines.extend(describe_schema(output))
            if C.CONTROL_MANUAL_ANNOTATIONS_FIELD in contract:
                lines.append(C.CONTROL_MANUAL_ANNOTATIONS+C.CONTROL_MANUAL_DESCRIPTION_PREFIX+compact(contract[C.CONTROL_MANUAL_ANNOTATIONS_FIELD]))
            other={k:v for k,v in contract.items() if k not in C.CONTROL_MANUAL_CONTRACT_FIELDS}
            if other:lines.append(C.CONTROL_MANUAL_METADATA+C.CONTROL_MANUAL_DESCRIPTION_PREFIX+compact(other))
    return C.CONTROL_MANUAL_PARAGRAPH.join(lines)+C.CONTROL_MANUAL_LINE


async def module_manual(server,module):
    return render_manual(module,server.effective_instructions(),await MCP.advertised_contracts(server.mcp))

