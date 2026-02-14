#!/usr/bin/env python3
"""
Upgradeable Cadence Contract Generator (Module Pattern)

Reads a schema.yaml and generates a Cadence contract with:
- Model: State resource + versioned attachments + Manager attachment
- Controller: Module resource with lazy migration, typed getters/setters
- View: Resource interface for composing modules into resources

Supports resource-typed fields (prefixed with @) with:
- Move semantics (<-) in init
- Swap-based setters
- Reference-based getters
- Safe migration via remove + swap extraction
"""

import yaml
import sys
from pathlib import Path


CADENCE_DEFAULTS = {
    "String": '""',
    "UInt8": "0", "UInt16": "0", "UInt32": "0", "UInt64": "0",
    "UInt128": "0", "UInt256": "0",
    "Int8": "0", "Int16": "0", "Int32": "0", "Int64": "0",
    "Int128": "0", "Int256": "0", "Int": "0",
    "Fix64": "0.0", "UFix64": "0.0",
    "Bool": "false",
    "Address": "0x0",
}


def load_schema(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def default_for(type_name: str) -> str:
    return CADENCE_DEFAULTS.get(type_name, 'panic("no default for type")')


def sorted_versions(schema: dict) -> list[int]:
    return sorted(schema["versions"].keys())


def lower_name(name: str) -> str:
    return name.lower()


def capitalize(name: str) -> str:
    return name[0].upper() + name[1:]


def is_resource_type(type_str: str) -> bool:
    return type_str.startswith("@")


def bare_type(type_str: str) -> str:
    """Strip @ prefix: @FlowToken.Vault -> FlowToken.Vault"""
    return type_str[1:] if type_str.startswith("@") else type_str


def gen_version_attachment(name: str, version: int, fields: dict,
                           prev_version: int | None, prev_fields: dict | None,
                           defaults: dict) -> str:
    state = f"{name}State"
    lines = []

    lines.append(f"    access(all) attachment {name}_V{version} for {state} {{")

    for fname, ftype in fields.items():
        lines.append(f"        access(all) var {fname}: {ftype}")
    lines.append("")

    # init with field parameters
    params = ", ".join(f"{fn}: {ft}" for fn, ft in fields.items())
    lines.append(f"        access(contract) init({params}) {{")
    for fname, ftype in fields.items():
        op = "<-" if is_resource_type(ftype) else "="
        lines.append(f"            self.{fname} {op} {fname}")
    lines.append("        }")

    # Setters
    lines.append("")
    for fname, ftype in fields.items():
        if is_resource_type(ftype):
            # Swap setter for resource types - returns old value
            lines.append(f"        access(contract) fun set{capitalize(fname)}(_ value: {ftype}): {ftype} {{")
            lines.append(f"            let old <- self.{fname} <- value")
            lines.append(f"            return <-old")
            lines.append(f"        }}")
        else:
            lines.append(f"        access(contract) fun set{capitalize(fname)}(_ value: {ftype}) {{ self.{fname} = value }}")

    lines.append("    }")
    return "\n".join(lines)


def gen_manager(name: str, versions: list[int],
                all_fields: dict, all_defaults: dict) -> str:
    state = f"{name}State"
    lines = []

    lines.append(f"    access(all) attachment {name}Manager for {state} {{")
    lines.append("        access(all) var version: UInt64")
    lines.append("")
    lines.append("        access(contract) init(version: UInt64) {")
    lines.append("            self.version = version")
    lines.append("        }")
    lines.append("")
    lines.append("        access(contract) fun setVersion(_ v: UInt64) {")
    lines.append("            self.version = v")
    lines.append("        }")
    lines.append("")
    lines.append(f"        access(contract) fun migrate(_ s: @{state}): @{state} {{")
    lines.append("")
    lines.append(f"            switch(s[{name}Manager]!.version){{")

    for i in range(len(versions) - 1):
        prev_v = versions[i]
        cur_v = versions[i + 1]
        prev_fields = all_fields[prev_v]
        cur_fields = all_fields[cur_v]
        defaults = all_defaults.get(cur_v, {})

        # Identify carried resource fields (resource type in both prev and cur)
        carried_resources = {
            fn for fn, ft in cur_fields.items()
            if fn in prev_fields and is_resource_type(ft)
        }

        lines.append(f"                case {prev_v}:")
        lines.append(f"                    let prev = s[{name}_V{prev_v}]!")

        # Copy value fields from reference before any moves
        for fname, ftype in prev_fields.items():
            if not is_resource_type(ftype):
                lines.append(f"                    let {fname} = prev.{fname}")

        if carried_resources:
            # Remove old attachment to extract resource fields via swap
            lines.append(f"                    var old <- remove {name}_V{prev_v} from s")
            for fname in carried_resources:
                ftype = cur_fields[fname]
                placeholder = defaults.get(fname, default_for(bare_type(ftype)))
                lines.append(f"                    let {fname} <- old!.set{capitalize(fname)}(<- {placeholder})")
            lines.append(f"                    destroy old")

        # Build init args for new attachment
        init_args = []
        for fname, ftype in cur_fields.items():
            if fname in carried_resources:
                init_args.append(f"{fname}: <-{fname}")
            elif fname in prev_fields:
                init_args.append(f"{fname}: {fname}")
            else:
                val = defaults.get(fname, default_for(ftype))
                if is_resource_type(ftype):
                    init_args.append(f"{fname}: <-{val}")
                else:
                    init_args.append(f"{fname}: {val}")

        args_str = ", ".join(init_args)
        if len(args_str) > 60:
            lines.append(f"                    let r2 <- attach {name}_V{cur_v}(")
            for j, arg in enumerate(init_args):
                comma = "," if j < len(init_args) - 1 else ""
                lines.append(f"                        {arg}{comma}")
            lines.append(f"                    ) to <-s")
        else:
            lines.append(f"                    let r2 <- attach {name}_V{cur_v}({args_str}) to <-s")

        # Only remove old attachment if we didn't already remove it above
        if not carried_resources:
            lines.append(f"                    remove {name}_V{prev_v} from r2")

        lines.append(f"                    r2[{name}Manager]!.setVersion({cur_v})")
        lines.append(f"                    return <-self.migrate(<-r2)")
        lines.append("")

    lines.append("                default:")
    lines.append("                    return <-s")
    lines.append("")
    lines.append("            }")
    lines.append("        }")
    lines.append("    }")

    return "\n".join(lines)


def gen_module(name: str, latest_version: int, latest_fields: dict) -> str:
    prefix = lower_name(name)
    state = f"{name}State"
    latest = f"{name}_V{latest_version}"
    lines = []

    params = ", ".join(f"{fn}: {ft}" for fn, ft in latest_fields.items())

    # Build field args with <- for resource types
    field_arg_parts = []
    for fn, ft in latest_fields.items():
        if is_resource_type(ft):
            field_arg_parts.append(f"{fn}: <-{fn}")
        else:
            field_arg_parts.append(f"{fn}: {fn}")
    field_args = ", ".join(field_arg_parts)

    lines.append(f"    access(all) resource {name}Module: Module{{")
    lines.append(f"        access(all) var {prefix}_state: @{state}")
    lines.append(f"")

    # createState factory
    lines.append(f"        access(contract) fun {prefix}_createState({params}): @{state} {{")
    lines.append(f"            var state  <- attach {latest}({field_args}) to")
    lines.append(f"                    <- attach {name}Manager(version: {latest_version}) to")
    lines.append(f"                    <- create {state}()")
    lines.append(f"            return <-state")
    lines.append(f"        }}")
    lines.append(f"")

    # init
    lines.append(f"        access(all) init({params}){{")
    lines.append(f"            self.{prefix}_state <- self.{prefix}_createState({field_args})")
    lines.append(f"        }}")
    lines.append(f"")

    # data() - lazy migration
    lines.append(f"        access(contract) fun data(): &{latest} {{")
    lines.append(f"            if let data = self.{prefix}_state[{latest}] {{")
    lines.append(f"                return data")
    lines.append(f"            }}")
    lines.append(f"            let old <- self.{prefix}_state <- create {state}()")
    lines.append(f"            let migrated <- old[{name}Manager]!.migrate(<-old)")
    lines.append(f"            let placeholder <- self.{prefix}_state <- migrated")
    lines.append(f"            destroy placeholder")
    lines.append(f"            return self.{prefix}_state[{latest}]!")
    lines.append(f"        }}")
    lines.append("")

    # Typed getters
    lines.append("")
    lines.append("        // Typed getters")
    for fname, ftype in latest_fields.items():
        if is_resource_type(ftype):
            # Return reference for resource types
            ref_type = f"&{bare_type(ftype)}"
            lines.append(f"        access(all) fun {fname}(): {ref_type} {{")
            lines.append(f"            return self.data().{fname}")
            lines.append(f"        }}")
        else:
            lines.append(f"        access(all) fun {fname}(): {ftype} {{")
            lines.append(f"            return self.data().{fname}")
            lines.append(f"        }}")
        lines.append("")

    # Typed setters (only for value types)
    lines.append("        // Typed setters")
    for fname, ftype in latest_fields.items():
        if is_resource_type(ftype):
            continue
        lines.append(f"        access(contract) fun set_{fname}(_ value: {ftype}) {{")
        lines.append(f"            self.data().set{capitalize(fname)}(value)")
        lines.append(f"        }}")
        lines.append("")

    lines.append("    }")

    return "\n".join(lines)


def gen_factory(name: str, latest_fields: dict) -> str:
    params = ", ".join(f"{fn}: {ft}" for fn, ft in latest_fields.items())
    # Build args with <- for resource types
    arg_parts = []
    for fn, ft in latest_fields.items():
        if is_resource_type(ft):
            arg_parts.append(f"{fn}: <-{fn}")
        else:
            arg_parts.append(f"{fn}: {fn}")
    args = ", ".join(arg_parts)
    lines = []
    lines.append(f"    access(account) fun create{name}Module({params}): @{name}Module{{")
    lines.append(f"    \treturn <- create {name}Module({args})")
    lines.append(f"    }}")
    return "\n".join(lines)


def gen_interface(name: str, latest_version: int, latest_fields: dict) -> str:
    prefix = lower_name(name)
    latest = f"{name}_V{latest_version}"
    module = f"{name}Module"
    lines = []

    lines.append(f"    access(all) resource interface {name}Interface {{")
    lines.append(f"        access(contract) var modules: @{{ Type: {{Module}} }}")
    lines.append(f"")
    lines.append(f"        access(contract) fun {prefix}_data(): &{latest} {{")
    lines.append(f"            var me = ((&self.modules[Type<@{module}>()] as &{{Module}}?) as! &{module})")
    lines.append(f"            return me.data()")
    lines.append(f"        }}")
    lines.append(f"")
    lines.append(f"        access(contract) fun {prefix}(): &{module}{{")
    lines.append(f"            var me = ((&self.modules[Type<@{module}>()] as &{{Module}}?) as! &{module})")
    lines.append(f"        \treturn me")
    lines.append(f"        }}")
    lines.append(f"")
    lines.append(f"    }}")

    return "\n".join(lines)


def generate(schema: dict) -> str:
    contract_name = schema["contract"]
    name = schema["name"]
    versions = sorted_versions(schema)
    latest = versions[-1]
    latest_fields = schema["versions"][latest]["fields"]

    all_fields = {v: schema["versions"][v]["fields"] for v in versions}
    all_defaults = {v: schema["versions"][v].get("defaults", {}) for v in versions}

    parts = []

    # Contract header + Module interface
    parts.append(f"access(all) contract {contract_name} {{")
    parts.append("")
    parts.append("")
    parts.append("    access(all) resource interface Module{")
    parts.append("")
    parts.append("    }")
    parts.append("")
    parts.append("")
    parts.append("// model")
    parts.append("")

    # State resource
    parts.append(f"    access(all) resource {name}State {{")
    parts.append("        init() {}")
    parts.append("    }")
    parts.append("")

    # Version attachments
    prev_version = None
    prev_fields = None
    for v in versions:
        vdata = schema["versions"][v]
        fields = vdata["fields"]
        defaults = vdata.get("defaults", {})
        parts.append(gen_version_attachment(name, v, fields,
                                            prev_version, prev_fields, defaults))
        parts.append("")
        prev_version = v
        prev_fields = fields

    # Manager
    parts.append(gen_manager(name, versions, all_fields, all_defaults))
    parts.append("")
    parts.append("")

    # Controller
    parts.append("// controller")
    parts.append("")
    parts.append("")

    # Module resource
    parts.append(gen_module(name, latest, latest_fields))
    parts.append("")

    # Factory
    parts.append(gen_factory(name, latest_fields))
    parts.append("")

    # View
    parts.append("// view")
    parts.append("")

    # Interface
    parts.append(gen_interface(name, latest, latest_fields))
    parts.append("")
    parts.append("")
    parts.append("}")
    parts.append("")

    return "\n".join(parts)


def main():
    schema_path = sys.argv[1] if len(sys.argv) > 1 else "schema.yaml"
    output_path = sys.argv[2] if len(sys.argv) > 2 else None

    schema = load_schema(schema_path)
    code = generate(schema)

    if output_path:
        Path(output_path).write_text(code)
        print(f"Generated {output_path}")
    else:
        print(code)


if __name__ == "__main__":
    main()
