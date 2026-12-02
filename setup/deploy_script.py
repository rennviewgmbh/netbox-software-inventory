#!/usr/bin/env python3
"""Upload (or update) the bulk "Add software to devices" custom script through the REST API.

Usage:  NETBOX_URL=... NETBOX_TOKEN=... python3 setup/deploy_script.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netbox_client import get_all, upload_file  # noqa: E402

FILE = os.path.join(HERE, "..", "scripts", "software_quick_add.py")
NAME = "software_quick_add.py"


def main():
    content = open(FILE, "rb").read()
    module = next((s["module"] for s in get_all("/extras/scripts/") if "(software_quick_add)" in (s.get("display") or "")), None)
    if module is not None:
        module_id = module["id"] if isinstance(module, dict) else module
        upload_file("PUT", f"/extras/scripts/upload/{module_id}/", NAME, content)
        print(f"Script module {NAME} updated")
    else:
        upload_file("POST", "/extras/scripts/upload/", NAME, content)
        print(f"Script module {NAME} uploaded")
    script = next(s for s in get_all("/extras/scripts/") if "(software_quick_add)" in (s.get("display") or ""))
    print(f"  -> Customization > Scripts > {script['name']} (executable: {script.get('is_executable')})")


if __name__ == "__main__":
    main()
