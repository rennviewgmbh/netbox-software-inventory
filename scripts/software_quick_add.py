"""Quick software entry for devices (netbox-custom-objects software inventory).

Pick one or more devices, optionally a software profile, and/or paste one item per line:

    Linux kernel 6.8.0-49-generic
    PHP 8.3.37
    Nextcloud 34.0.6
    nginx = 1.28.0
    My in-house tool : 2.1

Names matching the catalog (or a known alias) become catalog entries; unknown names become
custom software. A line without a version uses the catalog's recommended/latest version.
Existing entries for the same device and software are updated, not duplicated.
"""
import re
from datetime import date

from django.db.models import Q
from django.utils import timezone

from dcim.models import Device
from extras.scripts import BooleanVar, ChoiceVar, MultiObjectVar, Script, TextVar

PROFILES = {
    "": ("(none)", []),
    "nextcloud_nginx": ("Nextcloud on nginx (Debian)", ["Linux kernel", "Debian", "nginx", "PHP", "Nextcloud Server", "MariaDB Server", "Redis"]),
    "nextcloud_apache": ("Nextcloud on Apache (Debian)", ["Linux kernel", "Debian", "Apache HTTP Server", "PHP", "Nextcloud Server", "MariaDB Server", "Redis"]),
    "lamp": ("LAMP web server (Ubuntu)", ["Linux kernel", "Ubuntu Server", "Apache HTTP Server", "PHP", "MariaDB Server"]),
    "lemp_postgres": ("nginx + PHP + PostgreSQL (Ubuntu)", ["Linux kernel", "Ubuntu Server", "nginx", "PHP", "PostgreSQL"]),
    "windows_server": ("Windows Server", ["Windows kernel", "Windows Server"]),
    "proxmox_host": ("Proxmox VE host", ["Linux kernel", "Proxmox VE"]),
    "esxi_host": ("VMware ESXi host", ["ESXi"]),
}

ALIASES = {
    "kernel": "Linux kernel", "linux": "Linux kernel", "linux-kernel": "Linux kernel",
    "windows-kernel": "Windows kernel", "nt kernel": "Windows kernel",
    "nextcloud": "Nextcloud Server", "apache": "Apache HTTP Server", "httpd": "Apache HTTP Server",
    "apache2": "Apache HTTP Server", "mariadb": "MariaDB Server", "mysql": "MariaDB Server",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "ubuntu": "Ubuntu Server",
    "windows": "Windows Server", "proxmox": "Proxmox VE", "pve": "Proxmox VE", "vmware esxi": "ESXi",
    "php-fpm": "PHP", "redis-server": "Redis", "veeam": "Veeam Agent for Linux",
}

VERSION_RE = re.compile(r"^[vV]?\d[\w.\-+~:]*$")


def parse_line(line):
    """Return (name, version or None)."""
    for sep in ("\t", "=", " : ", ":"):
        if sep in line:
            name, ver = line.split(sep, 1)
            return name.strip(), (ver.strip() or None)
    parts = line.rsplit(None, 1)
    if len(parts) == 2 and VERSION_RE.match(parts[1]):
        return parts[0].strip(), parts[1].strip()
    return line.strip(), None


class AddSoftwareToDevices(Script):
    class Meta:
        name = "Add software to devices"
        description = "Quickly add or update the installed software list of one or more devices"
        commit_default = True
        scheduling_enabled = False
        fieldsets = (
            ("Devices", ("devices",)),
            ("Software", ("profile", "software")),
            ("Options", ("add_versions", "mark_missing_removed")),
        )

    devices = MultiObjectVar(model=Device, description="Devices to update")
    profile = ChoiceVar(choices=[(k, v[0]) for k, v in PROFILES.items()], required=False,
                        description="Optional preset list; versions default to the catalog's recommended version")
    software = TextVar(required=False, label="Software list",
                       description="One per line: 'Name version', 'Name = version' or 'Name : version'. "
                                   "Overrides profile entries with the same name.")
    add_versions = BooleanVar(default=True, label="Add unknown versions to catalog",
                              description="For catalog software, create the typed version (linked after the latest one) if it is missing")
    mark_missing_removed = BooleanVar(default=False, label="Mark unlisted software as removed",
                                      description="Set status 'removed' on this device's other software entries")

    def run(self, data, commit):
        from netbox_custom_objects.models import CustomObjectType
        Product = CustomObjectType.objects.get(slug="software_product").get_model()
        Version = CustomObjectType.objects.get(slug="software_version").get_model()
        Installed = CustomObjectType.objects.get(slug="installed_software").get_model()

        # Build the requested list: profile first, typed lines override by name.
        wanted = {}
        for name in PROFILES.get(data.get("profile") or "", ("", []))[1]:
            wanted[name.lower()] = (name, None)
        for raw in (data.get("software") or "").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            name, ver = parse_line(line)
            canonical = ALIASES.get(name.lower(), name)
            wanted[canonical.lower()] = (canonical, ver)
        if not wanted:
            self.log_failure("Nothing to add: choose a profile or enter at least one software line.")
            return

        def find_product(name):
            return Product.objects.filter(name__iexact=name).first()

        def latest_version(product):
            qs = Version.objects.filter(product=product)
            return (qs.filter(lifecycle="recommended").order_by("-release_date", "-id").first()
                    or qs.order_by("-release_date", "-id").first())

        resolved = []  # (label, product or None, version obj or None, custom name, custom version)
        for name, ver in wanted.values():
            product = find_product(name)
            if product:
                if ver:
                    vobj = Version.objects.filter(product=product, version=ver).first()
                    if not vobj and data["add_versions"]:
                        parent = Version.objects.filter(product=product).order_by("-release_date", "-id").first()
                        vobj = Version(product=product, version=ver, parent_version=parent)
                        vobj.full_clean()
                        vobj.save()
                        self.log_info(f"Catalog: added {product.name} version {ver}")
                    if vobj:
                        resolved.append((f"{product.name} {ver}", product, vobj, None, None))
                    else:
                        resolved.append((f"{product.name} {ver} (custom version)", product, None, None, ver))
                else:
                    vobj = latest_version(product)
                    if not vobj:
                        self.log_failure(f"{product.name}: no version given and none in the catalog; skipped")
                        continue
                    resolved.append((f"{product.name} {vobj.version}", product, vobj, None, None))
            else:
                if not ver:
                    self.log_failure(f"'{name}': not in the catalog and no version given; skipped")
                    continue
                resolved.append((f"{name} {ver} (custom)", None, None, name, ver))

        now, today = timezone.now(), date.today()
        source = f"quick-add by {self.request.user.username}" if getattr(self, "request", None) else "quick-add"
        counts = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0}
        for device in data["devices"]:
            keep_ids = []
            for label, product, vobj, cname, cver in resolved:
                if product:
                    obj = Installed.objects.filter(device=device, product=product).first()
                else:
                    obj = Installed.objects.filter(device=device, product__isnull=True,
                                                   custom_software__iexact=cname).first()
                new = obj is None
                if new:
                    obj = Installed(device=device, installed_on=today)
                before = (obj.product_id if not new else None, getattr(obj, "version_id", None),
                          getattr(obj, "custom_software", None), getattr(obj, "custom_version", None),
                          getattr(obj, "status", None))
                obj.product, obj.version = product, vobj
                obj.custom_software, obj.custom_version = cname, cver
                obj.status = "installed"
                changed = new or before != (obj.product_id, obj.version_id, cname, cver, "installed")
                if changed:
                    obj.last_seen, obj.source = now, source
                    if not new:
                        if hasattr(obj, "snapshot"):
                            obj.snapshot()  # record pre-change state in the change log
                    obj.full_clean()
                    obj.save()
                    counts["added" if new else "updated"] += 1
                    self.log_success(f"{device}: {'added' if new else 'updated'} {label}", obj)
                else:
                    counts["unchanged"] += 1
                keep_ids.append(obj.pk)
            if data["mark_missing_removed"]:
                for other in Installed.objects.filter(device=device).exclude(pk__in=keep_ids).exclude(status="removed"):
                    if hasattr(other, "snapshot"):
                        other.snapshot()
                    other.status = "removed"
                    other.save()
                    counts["removed"] += 1
                    self.log_warning(f"{device}: marked removed {other}", other)

        summary = ", ".join(f"{v} {k}" for k, v in counts.items())
        self.log_info(f"{len(data['devices'])} device(s): {summary}" + ("" if commit else " (dry run, nothing saved)"))
        return summary
