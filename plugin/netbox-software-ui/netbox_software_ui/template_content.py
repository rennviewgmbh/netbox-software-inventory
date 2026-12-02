import logging

from netbox.plugins import PluginTemplateExtension

from .summary import device_software, urls

logger = logging.getLogger("netbox_software_ui")


class DeviceSoftwarePanel(PluginTemplateExtension):
    models = ["dcim.device", "virtualization.virtualmachine"]

    def full_width_page(self):
        device = self.context["object"]
        data = device_software(device)
        if data is None:
            return ""
        sections, total, _stats = data
        u = urls(device)
        return self.render("netbox_software_ui/device_software.html", extra_context={
            "sections": sections, "total": total, "add_url": u["add_url"], "list_url": u["list_url"],
        })

    def buttons(self):
        """Add 'Software' to the device page's 'Add Components' dropdown."""
        device = self.context["object"]
        url = urls(device)["add_url"]
        return (
            "<script>document.addEventListener('DOMContentLoaded',function(){"
            "var m=document.querySelector('ul.dropdown-menu[aria-labelledby=\"add-components\"]');"
            "if(!m||m.querySelector('[data-sw-add]'))return;"
            "var d=document.createElement('li');d.innerHTML='<hr class=\"dropdown-divider\">';m.appendChild(d);"
            "var li=document.createElement('li');var a=document.createElement('a');"
            f"a.className='dropdown-item';a.href='{url}';a.dataset.swAdd='1';"
            "a.innerHTML='<i class=\"mdi mdi-package-variant-closed\"></i> Software';"
            "li.appendChild(a);m.appendChild(li);});</script>"
        )


template_extensions = [DeviceSoftwarePanel]
