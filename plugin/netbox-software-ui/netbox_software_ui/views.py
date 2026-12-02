from datetime import date

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from .constants import INSTALLED_SLUG, PRODUCT_SLUG, VERSION_SLUG

QUICK_ADD_MODULE = "software_quick_add.py"
QUICK_ADD_CLASS = "AddSoftwareToDevices"

ALIASES = {
    "kernel": "Linux kernel", "linux": "Linux kernel", "nextcloud": "Nextcloud Server",
    "apache": "Apache HTTP Server", "httpd": "Apache HTTP Server", "apache2": "Apache HTTP Server",
    "mariadb": "MariaDB Server", "mysql": "MariaDB Server", "postgres": "PostgreSQL",
    "ubuntu": "Ubuntu Server", "windows": "Windows Server", "proxmox": "Proxmox VE",
}


def quick_add_url(device_id=None):
    from extras.models import Script
    script = Script.objects.filter(module__file_path=QUICK_ADD_MODULE, name=QUICK_ADD_CLASS).first()
    if not script:
        return None
    url = f"/extras/scripts/{script.pk}/"
    return f"{url}?devices={device_id}" if device_id else url


class QuickAddRedirectView(LoginRequiredMixin, View):
    """Stable URL for the bulk quick-add script (profiles, many devices)."""

    def get(self, request):
        url = quick_add_url(request.GET.get("devices"))
        if not url:
            raise Http404("Quick-add script software_quick_add.py is not installed")
        return redirect(url)


def _models():
    from netbox_custom_objects.models import CustomObjectType
    return tuple(CustomObjectType.objects.get(slug=s).get_model() for s in (PRODUCT_SLUG, VERSION_SLUG, INSTALLED_SLUG))


def _category_choices():
    from extras.models import CustomFieldChoiceSet
    cs = CustomFieldChoiceSet.objects.filter(name="software_category").first()
    return [(c[0], c[1]) for c in (cs.extra_choices if cs else [])]


def _val(v):
    return getattr(v, "value", v) or None


class AddSoftwareForm(forms.Form):
    category = forms.ChoiceField(label="Type")
    name = forms.CharField(label="Software name", max_length=200)
    version = forms.CharField(label="Version", max_length=100)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = _category_choices()
        self.fields["category"].widget.attrs.update({"class": "form-select", "id": "sw-category"})
        self.fields["name"].widget.attrs.update({"class": "form-control", "list": "sw-products", "id": "sw-name",
                                                 "autocomplete": "off", "placeholder": "e.g. PHP, nginx, My tool"})
        self.fields["version"].widget.attrs.update({"class": "form-control", "list": "sw-versions", "id": "sw-version",
                                                    "autocomplete": "off", "placeholder": "e.g. 8.3.37"})


class DeviceAddSoftwareView(LoginRequiredMixin, View):
    """Add or update one software entry on a device or VM: type, name, version."""
    template_name = "netbox_software_ui/device_add_software.html"
    kind = "device"  # or "virtual_machine"

    def _device(self, request, pk):
        if self.kind == "virtual_machine":
            from virtualization.models import VirtualMachine as Model
            perm = "virtualization.change_virtualmachine"
        else:
            from dcim.models import Device as Model
            perm = "dcim.change_device"
        device = get_object_or_404(Model.objects.restrict(request.user, "view"), pk=pk)
        if not request.user.has_perm(perm):
            raise PermissionDenied
        return device

    def _context(self, device, form):
        Product, Version, Installed = _models()
        catalog = {}
        for p in Product.objects.all().order_by("name"):
            catalog[p.name] = {"category": _val(p.category), "vendor": str(p.vendor or ""), "versions": []}
        for v in Version.objects.select_related("product").order_by("-release_date", "-pk"):
            if v.product and v.product.name in catalog:
                catalog[v.product.name]["versions"].append(v.version)
        installed = Installed.objects.filter(**{self.kind: device.pk}).order_by("pk")
        return {"object": device, "form": form, "catalog": catalog,
                "installed": [str(i).split(": ", 1)[-1] for i in installed],
                "return_url": device.get_absolute_url()}

    def get(self, request, pk):
        device = self._device(request, pk)
        initial = {"category": request.GET.get("category", "application")}
        return render(request, self.template_name, self._context(device, AddSoftwareForm(initial=initial)))

    def post(self, request, pk):
        device = self._device(request, pk)
        form = AddSoftwareForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, self._context(device, form))
        Product, Version, Installed = _models()
        category = form.cleaned_data["category"]
        name = form.cleaned_data["name"].strip()
        ver = form.cleaned_data["version"].strip()
        product = Product.objects.filter(name__iexact=ALIASES.get(name.lower(), name)).first()
        try:
            with transaction.atomic():
                if product:
                    vobj = Version.objects.filter(product=product, version=ver).first()
                    if vobj is None:  # new version: add to catalog, linked after the newest one
                        parent = Version.objects.filter(product=product).order_by("-release_date", "-pk").first()
                        vobj = Version(product=product, version=ver, parent_version=parent)
                        vobj.full_clean()
                        vobj.save()
                    obj = Installed.objects.filter(**{self.kind: device.pk}, product=product).first()
                    label = f"{product.name} {ver}"
                else:
                    vobj = None
                    obj = Installed.objects.filter(**{self.kind: device.pk}, product__isnull=True,
                                                   custom_software__iexact=name).first()
                    label = f"{name} {ver} (custom)"
                created = obj is None
                if created:
                    obj = Installed(**{self.kind: device}, installed_on=date.today())
                elif hasattr(obj, "snapshot"):
                    obj.snapshot()
                obj.product, obj.version = product, vobj
                obj.custom_software = None if product else (obj.custom_software or name)  # keep original spelling
                obj.custom_version = None if product else ver
                obj.category = _val(product.category) if product else category
                obj.status = "installed"
                obj.source = f"manual ({request.user.username})"
                obj.full_clean()
                obj.save()
        except ValidationError as e:
            for msg in e.messages:
                form.add_error(None, msg)
            return render(request, self.template_name, self._context(device, form))

        note = ""
        if product and _val(product.category) != category:
            note = f" (type taken from the catalog: {_val(product.category)})"
        messages.success(request, f"{'Added' if created else 'Updated'} {label} on {device}{note}.")
        if "_addanother" in request.POST:
            return redirect(f"{request.path}?category={category}")
        return redirect(device.get_absolute_url())
