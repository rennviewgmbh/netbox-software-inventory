#!/usr/bin/env python3
"""Post-install check through the REST API. Creates temporary test objects and removes them again.

Checks: schema present, a device/VM entry can be created with a catalog version and with free text,
duplicates and incomplete entries are rejected, the version tree links, category is filled automatically
(netbox-software-ui plugin), and device_serial lookups work.

Usage:  NETBOX_URL=... NETBOX_TOKEN=... python3 tests/verify_install.py
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "setup"))
from netbox_client import CO, NetBoxError, api, first  # noqa: E402

ok = True
cleanup = []  # (path, id) deleted in reverse order


def check(label, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(f"{'PASS' if cond else 'FAIL'}  {label}{(' - ' + detail) if detail else ''}")


def rejected(path, body):
    try:
        o = api("POST", path, body)
        cleanup.append((path, o["id"]))
        return False, "accepted"
    except NetBoxError as e:
        return True, str(e).split("->", 1)[-1].strip()[:110]


def main():
    tag = uuid.uuid4().hex[:6]
    for slug in ("software_product", "software_version", "installed_software"):
        check(f"object type {slug} exists", first(f"{CO}/custom-object-types/", slug=slug))
    check("custom field device_serial exists", first("/extras/custom-fields/", name="device_serial"))
    types = {t["slug"]: t["id"] for t in api("GET", f"{CO}/custom-object-types/?limit=50")["results"]}
    for t, f in [("software_product", "cpe"), ("software_product", "eol_product"), ("software_version", "eol_date"),
                 ("installed_software", "patch_priority"), ("installed_software", "fix_hint")]:
        check(f"field {t}.{f} exists (1.1.0)", first(f"{CO}/custom-object-type-fields/", custom_object_type_id=types.get(t), name=f))
    try:
        # temporary device
        site = api("POST", "/dcim/sites/", {"name": f"swinv-test-{tag}", "slug": f"swinv-test-{tag}"}); cleanup.append(("/dcim/sites/", site["id"]))
        mfr = api("POST", "/dcim/manufacturers/", {"name": f"swinv-test-{tag}", "slug": f"swinv-test-{tag}"}); cleanup.append(("/dcim/manufacturers/", mfr["id"]))
        dt = api("POST", "/dcim/device-types/", {"manufacturer": mfr["id"], "model": f"T-{tag}", "slug": f"t-{tag}"}); cleanup.append(("/dcim/device-types/", dt["id"]))
        role = api("POST", "/dcim/device-roles/", {"name": f"swinv-test-{tag}", "slug": f"swinv-test-{tag}"}); cleanup.append(("/dcim/device-roles/", role["id"]))
        dev = api("POST", "/dcim/devices/", {"name": f"swinv-test-{tag}", "site": site["id"], "device_type": dt["id"],
                                              "role": role["id"], "custom_fields": {"device_serial": f"SN-{tag}"}})
        cleanup.append(("/dcim/devices/", dev["id"]))
        found = api("GET", f"/dcim/devices/?cf_device_serial=SN-{tag}")["results"]
        check("device found by device_serial", len(found) == 1 and found[0]["id"] == dev["id"])
        ok_dup, msg = rejected("/dcim/devices/", {"name": f"swinv-dup-{tag}", "site": site["id"], "device_type": dt["id"],
                                                   "role": role["id"], "custom_fields": {"device_serial": f"SN-{tag}"}})
        check("duplicate device_serial rejected", ok_dup, msg)

        # catalog
        prod = api("POST", f"{CO}/software_product/", {"name": f"TestApp {tag}", "vendor": mfr["id"], "category": "application"})
        cleanup.append((f"{CO}/software_product/", prod["id"]))
        v1 = api("POST", f"{CO}/software_version/", {"product": prod["id"], "version": "1.0"}); cleanup.append((f"{CO}/software_version/", v1["id"]))
        v2 = api("POST", f"{CO}/software_version/", {"product": prod["id"], "version": "2.0", "parent_version": v1["id"]})
        cleanup.append((f"{CO}/software_version/", v2["id"]))
        check("version tree links 2.0 -> 1.0", (v2.get("parent_version") or {}).get("id") == v1["id"])

        P = f"{CO}/installed_software/"
        a = api("POST", P, {"device": dev["id"], "product": prod["id"], "version": v2["id"], "source": "verify"}); cleanup.append((P, a["id"]))
        check("catalog entry created", a["id"])
        api("PATCH", f"{P}{a['id']}/", {"patch_priority": "p2", "fix_hint": "Update to 2.0"})
        back = api("GET", f"{P}{a['id']}/")
        check("patch status fields are stored (no stale NetBox worker)",
              (back.get("patch_priority") or {}).get("value") == "p2" and back.get("fix_hint") == "Update to 2.0",
              "restart NetBox web + worker if this fails")
        cat = (api("GET", f"{P}{a['id']}/").get("category") or {}).get("value")
        check("category filled from product (plugin signal)", cat == "application", f"category={cat}")
        b = api("POST", P, {"device": dev["id"], "custom_software": f"In-house {tag}", "custom_version": "0.9", "source": "verify"})
        cleanup.append((P, b["id"]))
        cat = (api("GET", f"{P}{b['id']}/").get("category") or {}).get("value")
        check("custom entry created, category defaults to custom", cat == "custom", f"category={cat}")
        for label, body in [
            ("duplicate product on same device rejected", {"device": dev["id"], "product": prod["id"], "version": v1["id"]}),
            ("duplicate custom name (other case) rejected", {"device": dev["id"], "custom_software": f"in-house {tag}", "custom_version": "1"}),
            ("entry without version rejected", {"device": dev["id"], "custom_software": f"X {tag}"}),
            ("entry without device or VM rejected", {"custom_software": f"Y {tag}", "custom_version": "1"}),
            ("catalog version without product rejected", {"device": dev["id"], "version": v1["id"]}),
        ]:
            r, msg = rejected(P, body)
            check(label, r, msg)
    finally:
        for path, oid in reversed(cleanup):
            try:
                api("DELETE", f"{path}{oid}/")
            except NetBoxError as e:
                print("cleanup:", e)
    print("\nAll checks passed." if ok else "\nSome checks FAILED.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
