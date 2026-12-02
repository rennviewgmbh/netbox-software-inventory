# Data model

Everything is stored in NetBox Custom Objects types (group **Software**), plus one custom field on devices.

```
dcim.manufacturer ──< software_product ──< software_version ──┐
                          │   (category)       │  parent_version (version tree)
                          │                    └──────────────┘
                          │
dcim.device ─────────┐    │
                     ├──< installed_software >── software_version
virtualization.vm ───┘        (or custom_software + custom_version as free text)
```

## software_product

| Field | Type | Notes |
|---|---|---|
| name | text, required | Primary display name |
| vendor | → Manufacturer | |
| category | select `software_category`, required | firmware, bios_uefi, bmc, os, kernel, hypervisor, network_os, application, database, runtime, driver, agent, custom, other |
| description | text | |

Constraint `unique_vendor_product`: (name, vendor).

## software_version

| Field | Type | Notes |
|---|---|---|
| product | → software_product, required | |
| version | text, required | |
| parent_version | → software_version | The version this one supersedes; forms the tree |
| release_date | date | |
| lifecycle | select `software_lifecycle` | recommended, supported, deprecated, vulnerable, eol |
| notes | long text | |

Constraint `unique_product_version`: (product, version).

## installed_software

Each record is the **current** state of one product on one device or VM. When the version changes, update the record; the previous value is kept in the change log.

| Field | Type | Notes |
|---|---|---|
| device | → Device | Set this or `virtual_machine` |
| virtual_machine | → Virtual machine | |
| category | select `software_category` | Copied from the product automatically; defaults to `custom` for manual entries |
| product / version | → catalog | For known software |
| custom_software / custom_version | text | For software that is not in the catalog |
| status | select `install_status` | installed, update_pending, failed, removed |
| installed_on | date | |
| last_seen | datetime | Set by collectors |
| source | text | Who or what reported the entry |

**Unique constraints**
- One entry per (device, product) and per (VM, product).
- One entry per (device, custom_software) and per (VM, custom_software). The custom-name comparison ignores case.

**Check constraints**

| Rule | Meaning |
|---|---|
| `software_required` | A product or a custom software name must be set. |
| `version_required` | A catalog version or a custom version must be set. |
| `catalog_version_needs_product` | A catalog version requires its product to be set. |
| `target_required` | A device or a VM must be set. |
| `single_target` | Only one of device and VM may be set. |

## Vulnerability matching and patch status (1.1.0)

### Identifiers
Filled from the catalog or by admins, in field group *Vulnerability matching*.

| Object | Field | Purpose |
|---|---|---|
| software_product | `cpe` | CPE 2.3 prefix without version, e.g. `cpe:2.3:o:juniper:junos` |
| software_product | `cpe_version_format` | How a version string maps to CPE fields: `as_is`, `junos`, `esxi`, `ubuntu_lts`, `debian_major`, `upstream_only` |
| software_product | `purl` | Package URL without version, for OSV matching |
| software_product | `eol_product` | Product id on endoflife.date |
| software_product | `match_note` | Why a product is not matchable, e.g. "NVD matches Windows Server by build" |
| software_version | `cpe` | Full CPE for exactly this version (override) |

### Patch status
Written by a patch processor, in field group *Patch status*.

| Object | Field | Meaning |
|---|---|---|
| software_version | `latest_in_cycle`, `newest_release`, `eol_date` | Newest patch of the release line, newest release overall, end of life |
| installed_software | `patch_priority` | `p1` known exploited · `p2` CVSS ≥ 9 or EPSS ≥ 0.5 · `p3` high · `p4` other findings or update · `ok` · `unknown` |
| installed_software | `open_cves`, `kev_cves`, `max_cvss`, `fix_hint`, `patch_checked` | Counts, highest score, recommended action, time of the last status change |

The fields are plain data. Any tool can fill them, for example the companion project *patch-processor*. It matches the inventory against a local Dependency-Track and endoflife.date mirror.

## Device custom field `device_serial`

A unique text field in the **Identity** group. It is the stable key for pushing data. It is separate from NetBox's built-in `serial`, which is not unique.

## netbox-software-ui plugin

| Feature | How |
|---|---|
| Software panel on device and VM pages | Inserted after the main *Device* panel, before *Custom Fields*; grouped by category |
| "Software" tab | Renames the Custom Objects combined tab |
| Add Components → Add software | Form with three fields: type, name, version. Creates missing products and versions in the catalog. Returns to the device. |
| Software menu | Products, versions, installed software, quick add |
| Category sync | Signal handler; works for the UI, the REST API and scripts |
