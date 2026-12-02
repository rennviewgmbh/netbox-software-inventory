#!/usr/bin/env python3
"""Create (or upgrade) the software-inventory data model in NetBox through the REST API.

Requires the netbox-custom-objects plugin. Idempotent: safe to run again after upgrades.

Creates
  choice sets      software_category, software_lifecycle, install_status
  custom field     device_serial on dcim.device (text, unique) - the key collectors use for API pushes
  object types     software_product   name, vendor (dcim.manufacturer), category, description
                   software_version   product, version, parent_version (version tree), release_date,
                                      lifecycle, notes
                   installed_software device | virtual_machine, product + version (catalog) or
                                      custom_software + custom_version (free text), category, status,
                                      installed_on, last_seen, source
  constraints      unique product per vendor, unique version per product, one current entry per
                   device/VM and product (or custom name), plus check constraints that keep entries valid

Usage:  NETBOX_URL=... NETBOX_TOKEN=... python3 setup/setup_schema.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netbox_client import CO, api, ensure, first  # noqa: E402

SCHEMA_VERSION = "1.1.0"
MENU_GROUP = "Software"

CHOICES = {
    "software_category": [
        ("firmware", "Firmware"), ("bios_uefi", "BIOS / UEFI"), ("bmc", "BMC / Out-of-band"),
        ("os", "Operating System"), ("kernel", "Kernel"), ("hypervisor", "Hypervisor"),
        ("network_os", "Network OS"), ("application", "Application"), ("database", "Database"),
        ("runtime", "Runtime / language"), ("driver", "Driver"), ("agent", "Agent"),
        ("custom", "Custom / in-house"), ("other", "Other")],
    "software_lifecycle": [
        ("recommended", "Recommended"), ("supported", "Supported"), ("deprecated", "Deprecated"),
        ("vulnerable", "Known vulnerable"), ("eol", "End of life")],
    "install_status": [
        ("installed", "Installed"), ("update_pending", "Update pending"), ("failed", "Failed"),
        ("removed", "Removed")],
    # 1.1.0: vulnerability matching and patch status (used by an external patch processor)
    "cpe_version_format": [
        ("as_is", "Version as is"), ("junos", "Junos (22.4R3-S2 -> 22.4 / r3-s2)"),
        ("esxi", "ESXi (8.0 U3e -> 8.0 / update_3e)"), ("ubuntu_lts", "Ubuntu (24.04.3 LTS -> 24.04, edition lts)"),
        ("debian_major", "Debian (12.12 -> 12.0)"), ("upstream_only", "Only plain x.y.z versions (skip distro builds)")],
    "patch_priority": [
        ("p1", "P1 known exploited"), ("p2", "P2 critical"), ("p3", "P3 high"),
        ("p4", "P4 update / low"), ("ok", "OK"), ("unknown", "Unknown (not matchable)")],
}

TYPES = [
    ("software_product", "Software product", "Software products",
     "Firmware, OS, application or other software that can be installed on a device or VM."),
    ("software_version", "Software version", "Software versions",
     "A version of a software product; parent_version forms the version tree."),
    ("installed_software", "Installed software", "Installed software",
     "Current version of a product on a device or VM (history is kept in the change log)."),
]

stats = {}


def note(kind, n=1):
    stats[kind] = stats.get(kind, 0) + n


def main():
    try:
        api("GET", f"{CO}/")
    except Exception as e:
        sys.exit(f"The netbox-custom-objects plugin API is not reachable ({e}). Install and enable it first.")

    # ---- choice sets (new choices are appended to existing sets)
    cs = {}
    for name, items in CHOICES.items():
        o, created = ensure("/extras/custom-field-choice-sets/", {"name": name},
                            {"name": name, "extra_choices": [list(i) for i in items], "order_alphabetically": False})
        cs[name] = o["id"]
        note("choice_sets_created", created)
        have = [list(x) for x in o["extra_choices"]]
        missing = [list(i) for i in items if list(i) not in have]
        if missing and not created:
            api("PATCH", f"/extras/custom-field-choice-sets/{o['id']}/", {"extra_choices": have + missing})
            note("choices_added", len(missing))

    # ---- device key for API pushes
    _, created = ensure("/extras/custom-fields/", {"name": "device_serial"}, {
        "name": "device_serial", "label": "Device serial (unique)", "type": "text",
        "object_types": ["dcim.device"], "unique": True, "required": False, "filter_logic": "exact",
        "group_name": "Identity", "weight": 10,
        "description": "Unique device identifier used as the key for API data pushes."})
    note("custom_fields_created", created)

    # ---- object types
    cot = {}
    for name, vn, vnp, desc in TYPES:
        o, created = ensure(f"{CO}/custom-object-types/", {"slug": name}, {
            "name": name, "slug": name, "verbose_name": vn, "verbose_name_plural": vnp, "description": desc,
            "group_name": MENU_GROUP, "version": SCHEMA_VERSION})
        cot[name] = o["id"]
        note("object_types_created", created)
        if not created and o.get("group_name") != MENU_GROUP:
            api("PATCH", f"{CO}/custom-object-types/{o['id']}/", {"group_name": MENU_GROUP})

    def field(t, name, **kw):
        o = first(f"{CO}/custom-object-type-fields/", custom_object_type_id=cot[t], name=name)
        if o:
            # keep optionality in step with this schema version (older installs had required fields)
            if "required" in kw and o.get("required") != kw["required"]:
                o = api("PATCH", f"{CO}/custom-object-type-fields/{o['id']}/",
                        {"required": kw["required"], "primary": kw.get("primary", False)})
                note("fields_updated")
            return o
        note("fields_created")
        return api("POST", f"{CO}/custom-object-type-fields/", {"custom_object_type": cot[t], "name": name, **kw})

    F = {}
    # software_product
    F["p_name"] = field("software_product", "name", type="text", required=True, primary=True, weight=10)
    F["p_vendor"] = field("software_product", "vendor", type="object", app_label="dcim", model="manufacturer",
                          related_name="software_products", on_delete_behavior="protect", weight=20)
    F["p_cat"] = field("software_product", "category", type="select", choice_set=cs["software_category"],
                       required=True, weight=30)
    field("software_product", "description", type="text", weight=40)
    # software_version
    F["v_product"] = field("software_version", "product", type="object", app_label="custom-objects",
                           model="software_product", required=True, context=True, related_name="versions",
                           on_delete_behavior="cascade", weight=10)
    F["v_version"] = field("software_version", "version", type="text", required=True, primary=True, weight=20)
    field("software_version", "parent_version", label="Previous version", type="object",
          app_label="custom-objects", model="software_version", related_name="next_versions",
          on_delete_behavior="set_null", weight=30, description="Version this one supersedes; builds the version tree.")
    field("software_version", "release_date", type="date", weight=40)
    field("software_version", "lifecycle", type="select", choice_set=cs["software_lifecycle"], weight=50)
    field("software_version", "notes", type="longtext", weight=60)
    # installed_software
    F["i_device"] = field("installed_software", "device", type="object", app_label="dcim", model="device",
                          required=False, context=True, related_name="installed_software",
                          on_delete_behavior="cascade", weight=10,
                          description="Physical or network device. Set either Device or Virtual machine.")
    F["i_vm"] = field("installed_software", "virtual_machine", label="Virtual machine", type="object",
                      app_label="virtualization", model="virtualmachine", required=False, context=True,
                      related_name="installed_software", on_delete_behavior="cascade", weight=11,
                      description="Virtual machine or container. Set either Device or Virtual machine.")
    F["i_cat"] = field("installed_software", "category", type="select", choice_set=cs["software_category"], weight=15,
                       description="Filled from the catalog product automatically; choose one for custom software.")
    F["i_product"] = field("installed_software", "product", type="object", app_label="custom-objects",
                           model="software_product", required=False, context=True, on_delete_behavior="protect",
                           weight=20, description="Catalog product. Leave empty and use 'Custom software' otherwise.")
    F["i_version"] = field("installed_software", "version", label="Installed version", type="object",
                           app_label="custom-objects", model="software_version", required=False,
                           on_delete_behavior="protect", weight=30,
                           description="Catalog version. Leave empty and use 'Custom version' otherwise.")
    F["i_cname"] = field("installed_software", "custom_software", label="Custom software", type="text", weight=32,
                         group_name="Manual entry", description="Name of software that is not in the catalog.")
    F["i_cver"] = field("installed_software", "custom_version", label="Custom version", type="text", weight=34,
                        group_name="Manual entry", description="Version string when no catalog version is selected.")
    field("installed_software", "status", type="select", choice_set=cs["install_status"], default="installed", weight=40)
    field("installed_software", "installed_on", type="date", weight=50)
    field("installed_software", "last_seen", type="datetime", weight=60,
          description="Last time a collector reported this installation.")
    field("installed_software", "source", type="text", weight=70, description="Collector or person that reported it.")

    # 1.1.0: vulnerability matching (filled by the catalog / admins) ...
    VM = {"group_name": "Vulnerability matching"}
    field("software_product", "cpe", label="CPE (without version)", type="text", weight=60, **VM,
          description="CPE 2.3 prefix, e.g. cpe:2.3:o:juniper:junos.")
    field("software_product", "cpe_version_format", label="CPE version format", type="select",
          choice_set=cs["cpe_version_format"], weight=61, **VM, description="How catalog versions map to CPE fields.")
    field("software_product", "purl", label="Package URL (without version)", type="text", weight=62, **VM,
          description="e.g. pkg:deb/debian/openssl?distro=debian-12")
    field("software_product", "match_note", label="Matching note", type="text", weight=63, **VM,
          description="Why the product has no identifier, or what to check.")
    field("software_product", "eol_product", label="endoflife.date product", type="text", weight=64, **VM,
          description="Product id on endoflife.date, e.g. nginx, ubuntu, esxi.")
    field("software_version", "cpe", label="CPE override", type="text", weight=70, **VM,
          description="Full CPE for exactly this version; overrides the product rule.")
    # ... and patch status (written by the patch processor)
    PS = {"group_name": "Patch status", "description": "Set automatically by the patch processor."}
    field("software_version", "latest_in_cycle", label="Latest in release cycle", type="text", weight=80, **PS)
    field("software_version", "newest_release", label="Newest release", type="text", weight=81, **PS)
    field("software_version", "eol_date", label="End of life", type="date", weight=82, **PS)
    field("installed_software", "patch_priority", label="Patch priority", type="select",
          choice_set=cs["patch_priority"], weight=80, **PS)
    field("installed_software", "open_cves", label="Open CVEs", type="integer", weight=81, **PS)
    field("installed_software", "kev_cves", label="Known exploited CVEs", type="integer", weight=82, **PS)
    field("installed_software", "max_cvss", label="Highest CVSS", type="decimal", weight=83, **PS)
    field("installed_software", "fix_hint", label="Fix", type="text", weight=84, **PS)
    field("installed_software", "patch_checked", label="Status changed", type="datetime", weight=85, **PS)

    api("PATCH", f"{CO}/custom-object-types/{cot['software_version']}/",
        {"display_expression": "{{ product }} {{ version }}"})
    api("PATCH", f"{CO}/custom-object-types/{cot['installed_software']}/", {"display_expression":
        "{{ device or virtual_machine }}: {{ product or custom_software }} "
        "{{ version.version if version else custom_version }}"})

    def constraint(t, name, fields, desc, **extra):
        if first(f"{CO}/custom-object-type-constraints/", custom_object_type_id=cot[t], name=name):
            return
        note("constraints_created")
        api("POST", f"{CO}/custom-object-type-constraints/", {
            "custom_object_type": cot[t], "name": name, "type": extra.pop("type", "unique"),
            "fields": [f["id"] for f in fields], "description": desc, **extra})

    def check(name, if_field, if_null, then_field, then_null, message):
        constraint("installed_software", name, [], message, type="check",
                   condition=[{"field": F[if_field]["id"], "lookup": "isnull", "value": if_null}],
                   rule=[{"field": F[then_field]["id"], "lookup": "isnull", "value": then_null}],
                   error_message=message)

    constraint("software_product", "unique_vendor_product", [F["p_name"], F["p_vendor"]], "One product per name and vendor")
    constraint("software_version", "unique_product_version", [F["v_product"], F["v_version"]], "One record per product version")
    constraint("installed_software", "unique_device_product", [F["i_device"], F["i_product"]],
               "One current installation per product per device")
    constraint("installed_software", "unique_device_custom_software", [F["i_device"], F["i_cname"]],
               "One current installation per custom software per device", case_insensitive=True)
    constraint("installed_software", "unique_vm_product", [F["i_vm"], F["i_product"]],
               "One current installation per product per virtual machine")
    constraint("installed_software", "unique_vm_custom_software", [F["i_vm"], F["i_cname"]],
               "One current installation per custom software per virtual machine", case_insensitive=True)
    check("software_required", "i_product", True, "i_cname", False, "Select a catalog product or enter a custom software name.")
    check("version_required", "i_version", True, "i_cver", False, "Select a catalog version or enter a custom version.")
    check("catalog_version_needs_product", "i_version", False, "i_product", False,
          "Select the product that the catalog version belongs to.")
    check("target_required", "i_device", True, "i_vm", False, "Select a device or a virtual machine.")
    check("single_target", "i_device", False, "i_vm", True, "Select either a device or a virtual machine, not both.")

    print(f"Schema {SCHEMA_VERSION} applied:", json.dumps(stats or {"changes": 0}))
    if stats.get("choices_added") or stats.get("fields_created"):
        print("IMPORTANT: the schema changed. Restart NetBox (web + worker) now, before loading data - otherwise "
              "some worker processes keep the old model and silently drop the new fields.")


if __name__ == "__main__":
    main()
