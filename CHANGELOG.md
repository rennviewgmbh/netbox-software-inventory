# Changelog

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
