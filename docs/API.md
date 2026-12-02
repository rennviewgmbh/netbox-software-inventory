# API usage

Base path for the custom objects: `/api/plugins/custom-objects/<type>/`, where the type is `software_product`, `software_version` or `installed_software`.

Authentication: `Authorization: Bearer nbt_<key>.<token>` for v2 tokens, or `Token <key>` for legacy v1 tokens.

## Find a device by its unique serial

```bash
curl -s -H "$H" "$NETBOX_URL/api/dcim/devices/?cf_device_serial=SN-12345"
```

## Catalog lookups

```bash
curl -s -H "$H" "$NETBOX_URL/api/plugins/custom-objects/software_product/?name=nginx"
curl -s -H "$H" "$NETBOX_URL/api/plugins/custom-objects/software_version/?product_id=7&version=1.28.0"
```

## Record catalog software on a device

```json
POST /api/plugins/custom-objects/installed_software/
{"device": 42, "product": 7, "version": 31, "status": "installed", "source": "ansible"}
```

## Record software that is not in the catalog

```json
{"virtual_machine": 118, "custom_software": "billing-exporter", "custom_version": "0.9.3"}
```

## Upsert (Python)

The example below uses the client in `setup/netbox_client.py`.

```python
from netbox_client import api, first, CO

def upsert(device_id, product_id, version_id, source="collector"):
    cur = first(f"{CO}/installed_software/", device_id=device_id, product_id=product_id)
    body = {"device": device_id, "product": product_id, "version": version_id, "source": source,
            "last_seen": "2026-12-02T08:00:00Z", "status": "installed"}
    if cur:
        return api("PATCH", f"{CO}/installed_software/{cur['id']}/", body)
    return api("POST", f"{CO}/installed_software/", body)
```

## Error responses

Invalid entries are rejected with **HTTP 400** and a readable message:
- a duplicate product on the same device
- a missing version
- neither a device nor a VM set
- both a device and a VM set

## Load your own catalog

Copy `setup/catalog.json` and edit it. Versions are listed from oldest to newest, as `[version, release_date, lifecycle]`. Then load it:

```bash
python3 setup/load_catalog.py my-catalog.json
```
