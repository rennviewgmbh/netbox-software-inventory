#!/usr/bin/env python3
"""Load a software catalog (products + versions) into NetBox through the REST API.

Idempotent: existing products/versions are left untouched; only missing ones are added.
Missing vendors are created as NetBox manufacturers.

Usage:  NETBOX_URL=... NETBOX_TOKEN=... python3 setup/load_catalog.py [catalog.json]
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netbox_client import CO, api, first, get_all  # noqa: E402


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:100]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "catalog.json")
    catalog = json.load(open(path))["products"]
    if not first(f"{CO}/custom-object-types/", slug="software_product"):
        sys.exit("Run setup/setup_schema.py first.")
    mfr = {m["name"].lower(): m["id"] for m in get_all("/dcim/manufacturers/", fields="id,name")}
    added = {"manufacturers": 0, "products": 0, "versions": 0}
    for p in catalog:
        vendor = p["vendor"]
        if vendor.lower() not in mfr:
            existing = first("/dcim/manufacturers/", slug=slugify(vendor))
            mfr[vendor.lower()] = existing["id"] if existing else api(
                "POST", "/dcim/manufacturers/", {"name": vendor, "slug": slugify(vendor)})["id"]
            added["manufacturers"] += 0 if existing else 1
        prod = first(f"{CO}/software_product/", name=p["name"], vendor_id=mfr[vendor.lower()])
        if not prod:
            prod = api("POST", f"{CO}/software_product/", {
                "name": p["name"], "vendor": mfr[vendor.lower()], "category": p["category"],
                "description": p.get("description", "")})
            added["products"] += 1
        ids = p.get("identifiers") or {}
        fill = {k: v for k, v in ids.items() if v and not (prod.get(k) if not isinstance(prod.get(k), dict) else prod[k].get("value"))}
        if fill:  # vulnerability-matching identifiers: only fill empty fields, never overwrite admin changes
            api("PATCH", f"{CO}/software_product/{prod['id']}/", fill)
            added["identifiers"] = added.get("identifiers", 0) + 1
        known = {v["version"]: v for v in get_all(f"{CO}/software_version/", product_id=prod["id"])}
        parent = None
        for version, released, lifecycle in p.get("versions", []):
            v = known.get(version)
            if not v:
                v = api("POST", f"{CO}/software_version/", {
                    "product": prod["id"], "version": version, "parent_version": parent["id"] if parent else None,
                    "release_date": released or None, "lifecycle": lifecycle or None})
                added["versions"] += 1
            parent = v
    print("Catalog loaded:", json.dumps(added), f"({len(catalog)} products in {os.path.basename(path)})")


if __name__ == "__main__":
    main()
