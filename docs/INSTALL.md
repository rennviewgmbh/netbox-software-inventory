# Installation

## Requirements

- NetBox **4.7.x**. The plugin declares `min_version 4.7.0` and `max_version 4.7.99`.
- Python 3.12 or newer inside NetBox. The netbox-docker 5.1 images ship 3.14.
- An API token with write permission, for `./install.sh setup` and `./install.sh verify`. These steps only use the REST API, so they can run from any machine that reaches NetBox. They need Python 3.10+ and use no extra packages.

> Back up the NetBox database before installing plugins on a production instance.
> With netbox-docker:
> `docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > netbox-$(date +%F).sql`

## A. netbox-docker

### Automatic

```bash
./install.sh build /path/to/netbox-docker
```

This command:
1. Builds `netbox-software-inventory:latest` from `docker/Dockerfile`. It is based on `netboxcommunity/netbox:v4.7-5.1.2`; to use a different base, set it with `NETBOX_IMAGE=...`.
2. Copies `docker/configuration/plugins.py` into `netbox-docker/configuration/`. An existing file is backed up as `plugins.py.bak.<time>`.
3. Writes `docker-compose.override.yml`, which points `netbox` and `netbox-worker` at the new image.
4. Runs `docker compose up -d`. NetBox applies the plugins' database migrations on start.

The command refuses to overwrite an existing `docker-compose.override.yml`. In that case, use the manual steps below.

### Manual

1. Build the image from this repository:
   ```bash
   docker build -t netbox-software-inventory:latest -f docker/Dockerfile .
   ```
2. In your override file, set `image: netbox-software-inventory:latest` and `pull_policy: never` for **both** `netbox` and `netbox-worker`.
3. Add the plugins to `configuration/plugins.py`:
   ```python
   PLUGINS = ["netbox_custom_objects", "netbox_software_ui"]   # keep your other plugins in the list
   ```
4. Restart the stack:
   ```bash
   docker compose up -d
   ```

If you already build a custom image with other plugins, add these two lines to your Dockerfile instead:

```dockerfile
COPY plugin/netbox-software-ui /opt/netbox/local-plugins/netbox-software-ui
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python \
      netboxlabs-netbox-custom-objects==1.0.0 /opt/netbox/local-plugins/netbox-software-ui
```

## B. Bare-metal NetBox (`/opt/netbox`)

```bash
sudo ./install.sh plugin /opt/netbox
```

The command installs both packages into NetBox's venv and records them in `local_requirements.txt`. After that:

1. Edit `/opt/netbox/netbox/netbox/configuration.py`:
   ```python
   PLUGINS = ["netbox_custom_objects", "netbox_software_ui"]
   ```
2. Apply the migrations and collect the static files:
   ```bash
   cd /opt/netbox/netbox
   sudo ../venv/bin/python manage.py migrate
   sudo ../venv/bin/python manage.py collectstatic --no-input
   ```
3. Restart NetBox:
   ```bash
   sudo systemctl restart netbox netbox-rq
   ```

## C. Data model, catalog and bulk script

```bash
export NETBOX_URL=http://netbox.example.com:8080
export NETBOX_TOKEN='nbt_xxxxxxxx.yyyyyyyy'   # or NETBOX_TOKEN_FILE=/path/to/file
./install.sh setup
./install.sh verify
```

| Variable | Purpose |
|---|---|
| `SKIP_CATALOG=1` | Don't load the starter catalog. |
| `CATALOG=/path/my-catalog.json` | Load your own catalog instead. It uses the same format as `setup/catalog.json`. |
| `NETBOX_VERIFY_TLS=false` | Accept a self-signed HTTPS certificate. |

Every step is idempotent: running it again creates nothing new. The verify step creates a temporary site, device, products and entries, tests them, and deletes them again.

## Upgrading

- **This project:**
  1. `git pull`
  2. `./install.sh build /path/to/netbox-docker` (or reinstall the plugin on bare metal)
  3. `./install.sh setup`

  Schema additions are applied in place. Existing data is never removed.
- **NetBox:** check the [custom-objects compatibility matrix](https://github.com/netboxlabs/netbox-custom-objects/blob/main/COMPATIBILITY.md) first. Then update `NETBOX_IMAGE` (and `docker/plugin_requirements.txt` if needed) and rebuild. The UI plugin pins NetBox to 4.7.x; raise `max_version` in `plugin/netbox-software-ui/netbox_software_ui/__init__.py` only after testing.

## Uninstalling

1. Remove `netbox_software_ui` from `PLUGINS` and restart NetBox. The plugin has no database tables, so the data stays.
2. To remove the data as well, delete the three custom object types in **Custom Objects → Custom Object Types**. Then delete the choice sets `software_category`, `software_lifecycle` and `install_status`, and the custom field `device_serial`.
3. Remove `netbox_custom_objects` only if no other custom object types use it.
