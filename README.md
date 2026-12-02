# NetBox Software Inventory

Track **firmware, operating systems, kernels, applications and their versions** for every device and virtual machine in [NetBox](https://github.com/netbox-community/netbox), with a version tree, lifecycle status and a fast "add software" form right on the device page.

Built on the official [NetBox Labs Custom Objects](https://github.com/netboxlabs/netbox-custom-objects) plugin. No core NetBox changes. All setup and data loading goes through the NetBox REST API.

| | |
|---|---|
| NetBox | 4.7.x (tested on 4.7.6) |
| netbox-custom-objects | 1.0.0 |
| Deployment | [netbox-docker](https://github.com/netbox-community/netbox-docker) 5.1.x or a bare-metal install |

## What you get

- **Software catalog**
  - Software products (name, vendor, category).
  - Versions with release date, lifecycle (recommended / supported / deprecated / vulnerable / EOL) and a **parent version**, which forms an upgrade tree.
- **Installed software on devices and VMs**
  - One record per product per device: the currently installed version, status, install date, last seen and source.
  - Earlier versions stay in the NetBox change log.
- **Manual entries**
  - Software that is not in the catalog (in-house tools, one-offs) can be entered as free text, with its own name and version.
- **Device page**
  - A **Software** summary panel between the device panel and the custom fields, grouped by category.
  - The Custom Objects tab is renamed to **Software**.
  - **Add software** is available under *Add Components*. The form asks for three things: type, name and version. A new name or version is added to the catalog automatically.
- **Software menu** with the catalog, the versions and every installation.
- **`device_serial` custom field**
  - A unique device identifier that collectors and agents use to push data through the API.
- **Data rules**
  - Unique constraints and check constraints keep the records consistent.
  - The category of an entry is filled in from its catalog product automatically.
- **Vulnerability matching and patch status (1.1.0)**
  - Products carry a CPE, purl and endoflife.date id; the starter catalog comes pre-filled.
  - Installations get patch priority (P1 known exploited … OK), open and known-exploited CVEs, and a fix hint.
  - An external patch processor fills these fields. See [docs/DATA_MODEL.md](docs/DATA_MODEL.md).
- **Bulk script** "Add software to devices"
  - Paste lines such as `Linux kernel 6.12.48` or `nextcloud 34.0.6` for several devices at once.

Screenshots and the data model are described in [docs/DATA_MODEL.md](docs/DATA_MODEL.md).

## Quick start (netbox-docker)

```bash
git clone https://github.com/rennviewgmbh/netbox-software-inventory.git
cd netbox-software-inventory

# 1. Build the NetBox image with both plugins and switch your netbox-docker stack to it
./install.sh build /path/to/netbox-docker

# 2. Create an API token in NetBox (User menu > API Tokens, write enabled), then:
export NETBOX_URL=http://netbox.example.com:8080
export NETBOX_TOKEN='nbt_xxxxxxxx.yyyyyyyy'
NETBOX_DOCKER_DIR=/path/to/netbox-docker \
./install.sh setup     # data model + starter catalog + bulk script (safe to run again; restarts NetBox after schema changes)
./install.sh verify    # post-install checks; removes its test objects again
```

Step 1 does the following:
- Builds `netbox-software-inventory:latest` on top of the official NetBox image.
- Writes `configuration/plugins.py`, keeping a backup of any existing file.
- Adds a `docker-compose.override.yml` and restarts the stack.

If you already have an override file or your own plugins, see [docs/INSTALL.md](docs/INSTALL.md).

For a **bare-metal NetBox** (`/opt/netbox`), run `sudo ./install.sh plugin /opt/netbox` and follow the steps it prints.

## Using it

1. Open a device and choose **Add Components → Add software**.
   - Choose the type, for example *Operating System* or *Application*.
   - Type the name (existing products are suggested) and the version.
   - Click **Add**.
2. The entry appears in the **Software** panel on the device page and on the **Software** tab.
3. To change a version, edit the entry. NetBox's change log keeps the history.
4. The catalog is under **Software → Products / Versions**. Set *Previous version* to build the version tree, and *Lifecycle* to flag deprecated, vulnerable or end-of-life versions.

### Pushing data from scripts or agents

Find the device by its unique serial, then create or update its installation record:

```bash
H="Authorization: Bearer $NETBOX_TOKEN"
DEV=$(curl -s -H "$H" "$NETBOX_URL/api/dcim/devices/?cf_device_serial=SN-12345" | jq '.results[0].id')
curl -s -H "$H" -H 'Content-Type: application/json' -X POST \
  "$NETBOX_URL/api/plugins/custom-objects/installed_software/" \
  -d "{\"device\": $DEV, \"custom_software\": \"backup-agent\", \"custom_version\": \"2.4.1\", \"source\": \"ansible\"}"
```

More examples, including catalog products, VMs and upserts, are in [docs/API.md](docs/API.md).

## Repository layout

```
install.sh                    build | plugin | setup | verify
plugin/netbox-software-ui/    NetBox plugin: device panel, Software tab/menu, quick-add form, category sync
setup/
  setup_schema.py             creates the data model through the REST API (idempotent)
  catalog.json                starter catalog: OS, kernels, hypervisors, web/DB stack, BMC firmware, network OS
  load_catalog.py             loads a catalog file (idempotent, adds missing items only)
  deploy_script.py            uploads the bulk "Add software to devices" script
  netbox_client.py            small standard-library REST client used by the scripts
scripts/software_quick_add.py NetBox custom script for bulk entry
docker/                       Dockerfile, plugin requirements, plugins.py, compose override example
tests/verify_install.py       post-install checks through the API
docs/                         install, data model, API usage, troubleshooting
```

## Documentation

- [Installation in detail](docs/INSTALL.md): netbox-docker, bare metal, upgrading, uninstalling
- [Data model](docs/DATA_MODEL.md)
- [API usage](docs/API.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)

## License

Apache License 2.0, the same license as NetBox. See [LICENSE](LICENSE).
