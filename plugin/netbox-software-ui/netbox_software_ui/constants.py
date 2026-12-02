"""Section definitions shared by the device panel and the menu."""

# (key, title, categories)
SECTIONS = [
    ("firmware", "Firmware", ["firmware", "bios_uefi", "bmc"]),
    ("os", "Operating system", ["os", "kernel", "hypervisor", "network_os"]),
    ("applications", "Applications", ["application", "database", "runtime", "agent", "driver", "other"]),
    ("custom", "Custom software", ["custom"]),
]

PRODUCT_SLUG = "software_product"
VERSION_SLUG = "software_version"
INSTALLED_SLUG = "installed_software"

LIFECYCLE_BADGE = {
    "recommended": "text-bg-green",
    "supported": "text-bg-blue",
    "deprecated": "text-bg-orange",
    "vulnerable": "text-bg-red",
    "eol": "text-bg-dark",
}


def section_for(category):
    for key, title, cats in SECTIONS:
        if category in cats:
            return key
    return "applications" if category else "custom"


def list_url(categories):
    q = "&".join(f"category={c}" for c in categories)
    return f"/plugins/custom-objects/{INSTALLED_SLUG}/?{q}"
