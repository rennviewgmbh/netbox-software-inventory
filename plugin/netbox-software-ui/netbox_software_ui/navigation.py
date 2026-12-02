from netbox.plugins import PluginMenu, PluginMenuButton, PluginMenuItem

from .constants import INSTALLED_SLUG, PRODUCT_SLUG, SECTIONS, VERSION_SLUG, list_url

CO = "/plugins/custom-objects"
PERMS = ["netbox_custom_objects.view_customobjecttype"]


def _item(label, url, add_url=None):
    # link="" skips reverse(); the custom-object list views are dynamic, so set the URL directly.
    item = PluginMenuItem(link="", link_text=label, permissions=PERMS)
    item.url = url
    if add_url:
        button = PluginMenuButton(link="", title="Add", icon_class="mdi mdi-plus-thick")
        button.url = add_url
        item.buttons = (button,)
    return item


installed = [_item("All installed software", f"{CO}/{INSTALLED_SLUG}/", f"{CO}/{INSTALLED_SLUG}/add/")]
installed += [_item(title, list_url(cats)) for _key, title, cats in SECTIONS]

menu = PluginMenu(
    label="Software",
    icon_class="mdi mdi-package-variant-closed",
    groups=(
        ("Installed on devices", tuple(installed)),
        ("Catalog", (
            _item("Products", f"{CO}/{PRODUCT_SLUG}/", f"{CO}/{PRODUCT_SLUG}/add/"),
            _item("Versions", f"{CO}/{VERSION_SLUG}/", f"{CO}/{VERSION_SLUG}/add/"),
        )),
        ("Tools", (
            _item("Bulk add with profiles", "/plugins/software-ui/quick-add/"),
        )),
    ),
)
