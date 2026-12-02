# Order matters: netbox_software_ui must come after netbox_custom_objects.
PLUGINS = [
    "netbox_custom_objects",
    "netbox_software_ui",
]

PLUGINS_CONFIG = {}
