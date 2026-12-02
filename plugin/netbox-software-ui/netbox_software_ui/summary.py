"""Collect a device's installed software, grouped into sections (shared by both device panels)."""
import logging

from .constants import INSTALLED_SLUG, LIFECYCLE_BADGE, SECTIONS, VERSION_SLUG, section_for

logger = logging.getLogger("netbox_software_ui")


def _val(v):
    return getattr(v, "value", v) or None


def target_field(obj):
    """installed_software field that links to this object: 'device' or 'virtual_machine'."""
    return "virtual_machine" if obj._meta.model_name == "virtualmachine" else "device"


def device_software(device):
    """Return (sections, total, stats) for a device or VM, or None if the custom object types are missing."""
    try:
        from netbox_custom_objects.models import CustomObjectType
        Installed = CustomObjectType.objects.get(slug=INSTALLED_SLUG).get_model()
        Version = CustomObjectType.objects.get(slug=VERSION_SLUG).get_model()
    except Exception:
        logger.exception("Software panel: custom object types missing")
        return None

    records = list(Installed.objects.filter(**{target_field(device): device.pk})
                   .select_related("product", "version").order_by("pk"))

    # Target version per product: newest "recommended" one, else the newest released one.
    product_ids = {r.product_id for r in records if r.product_id}
    best = {}
    for v in Version.objects.filter(product__in=product_ids):
        key = (_val(v.lifecycle) == "recommended", v.release_date.toordinal() if v.release_date else 0, v.pk)
        if v.product_id not in best or key > best[v.product_id][0]:
            best[v.product_id] = (key, v)
    best = {pid: v for pid, (_k, v) in best.items()}

    sections = {key: {"key": key, "title": title, "rows": []} for key, title, _c in SECTIONS}
    stats = {"updates": 0, "at_risk": 0, "custom": 0, "not_installed": 0}
    for r in records:
        product, version = r.product, r.version
        name = str(product) if product else (r.custom_software or "?")
        ver = version.version if version else (r.custom_version or "")
        lifecycle = _val(version.lifecycle) if version else None
        rec = best.get(r.product_id)
        update = None
        if version and rec and rec.pk != version.pk and (
                rec.release_date and version.release_date and rec.release_date > version.release_date):
            update = rec
        status = _val(r.status)
        custom = product is None or version is None
        stats["updates"] += bool(update)
        stats["at_risk"] += lifecycle in ("vulnerable", "eol")
        stats["custom"] += custom
        stats["not_installed"] += bool(status and status != "installed")
        sections[section_for(_val(r.category))]["rows"].append({
            "obj": r, "name": name, "product": product, "vendor": getattr(product, "vendor", None),
            "version": ver, "version_obj": version, "custom": custom,
            "lifecycle": lifecycle, "lifecycle_class": LIFECYCLE_BADGE.get(lifecycle, "text-bg-secondary"),
            "update": update, "status": status, "last_seen": r.last_seen, "source": r.source,
        })
    for s in sections.values():
        s["rows"].sort(key=lambda x: x["name"].lower())
    return list(sections.values()), len(records), stats


def urls(device):
    kind = "vms" if target_field(device) == "virtual_machine" else "devices"
    return {
        "add_url": f"/plugins/software-ui/{kind}/{device.pk}/add-software/",
        "list_url": f"/plugins/custom-objects/{INSTALLED_SLUG}/?{target_field(device)}_id={device.pk}",
        "tab_url": f"{device.get_absolute_url()}custom-objects/",
    }
