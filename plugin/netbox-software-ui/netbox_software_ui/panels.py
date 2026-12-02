"""Brief 'Software' summary panel for the device page's main layout (NetBox 4.7 UI panels)."""
from netbox.ui.panels import Panel

from .summary import device_software, urls


class SoftwareSummaryPanel(Panel):
    template_name = "netbox_software_ui/panel_software_summary.html"
    title = "Software"

    def get_context(self, context):
        ctx = super().get_context(context)
        device = ctx.get("object")
        data = device_software(device) if device is not None else None
        if data is None:
            ctx["unavailable"] = True
            return ctx
        sections, total, stats = data
        ctx.update({"sections": sections, "total": total, "stats": stats, **urls(device)})
        return ctx


def install_device_panel():
    """Insert the summary into the Device and VM layouts: after the main panel, before Custom Fields."""
    from dcim.views import DeviceView
    from virtualization.views import VirtualMachineView

    done = 0
    for view, anchor in ((DeviceView, "DevicePanel"), (VirtualMachineView, "VirtualMachinePanel")):
        layout = getattr(view, "layout", None)
        if layout is None:
            continue
        for row in layout.rows:
            for column in row.columns:
                panels = list(column.panels)
                names = [type(p).__name__ for p in panels]
                if anchor not in names:
                    continue
                if not any(isinstance(p, SoftwareSummaryPanel) for p in panels):
                    idx = names.index("CustomFieldsPanel") if "CustomFieldsPanel" in names else names.index(anchor) + 1
                    panels.insert(idx, SoftwareSummaryPanel())
                    column.panels = tuple(panels)
                done += 1
    return done == 2


def rename_custom_objects_tabs(label="Software"):
    """Relabel the custom-objects plugin's combined tab (registered at its startup)."""
    from netbox.registry import registry

    renamed = 0
    for models in registry["views"].values():
        for entries in models.values():
            for entry in entries:
                tab = getattr(entry.get("view"), "tab", None)
                if entry.get("name") == "custom_objects" and tab is not None:
                    tab.label = label
                    renamed += 1
    return renamed
