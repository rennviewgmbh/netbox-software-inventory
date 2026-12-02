from netbox.plugins import PluginConfig


class SoftwareUIConfig(PluginConfig):
    name = "netbox_software_ui"
    verbose_name = "Software inventory UI"
    description = "Software panel on device pages and a Software menu (uses netbox-custom-objects types)"
    version = "0.4.0"
    base_url = "software-ui"
    min_version = "4.7.0"
    max_version = "4.7.99"
    menu = "navigation.menu"
    template_extensions = "template_content.template_extensions"

    def ready(self):
        super().ready()
        import logging
        from . import signals  # noqa: F401
        from .panels import install_device_panel, rename_custom_objects_tabs

        log = logging.getLogger("netbox_software_ui")
        try:
            if not install_device_panel():
                log.warning("Software summary panel: DeviceView layout not found")
            rename_custom_objects_tabs("Software")
        except Exception:  # never block NetBox startup
            log.exception("Software UI: could not adjust device page")


config = SoftwareUIConfig
