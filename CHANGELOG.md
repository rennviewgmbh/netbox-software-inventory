# Changelog

## 1.1.0 - 2026-12-02

Vulnerability matching and patch status. All new fields are optional and filled by admins or by an external patch processor.

- Product fields in group *Vulnerability matching*:
  - `cpe` (CPE 2.3 prefix), `cpe_version_format`, `purl`, `eol_product` (endoflife.date id), `match_note`
- Version fields:
  - `cpe` override
  - patch status: `latest_in_cycle`, `newest_release`, `eol_date`
- Installed-software patch status: `patch_priority` (P1–P4 / OK / Unknown), `open_cves`, `kev_cves`, `max_cvss`, `fix_hint`, `patch_checked`.
- The starter catalog now carries identifiers. They are only filled where a product field is still empty.
- `install.sh setup` restarts NetBox after schema changes when `NETBOX_DOCKER_DIR` is set; otherwise it stops and asks for a restart.
  - Without the restart, worker processes keep the old model and silently drop the new fields.
- `verify` checks the new fields and that writes to them are stored.

## 1.0.0 - 2026-12-02

First public release.

- Software inventory data model on netbox-custom-objects 1.0.0:
  - products, versions with a version tree, and installed software on devices and VMs
  - manual (free-text) entries
  - unique and check constraints
- `device_serial` unique custom field, used as the key for API pushes.
- netbox-software-ui 0.4.0 plugin:
  - device and VM Software panel, and the Custom Objects tab renamed to Software
  - Add Components -> Add software quick-add form
  - Software menu
  - automatic category sync
- Bulk "Add software to devices" custom script.
- Starter catalog of 19 products.
- `install.sh` with build, plugin, setup and verify commands. All setup goes through the REST API.
