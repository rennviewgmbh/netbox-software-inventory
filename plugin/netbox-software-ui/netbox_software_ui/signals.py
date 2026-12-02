"""Keep installed_software.category in step with the catalog product's category.

Applies to every write path (UI forms, REST API, scripts). Custom entries without a product
keep the chosen category, defaulting to "custom".
"""
import logging

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .constants import INSTALLED_SLUG, PRODUCT_SLUG

logger = logging.getLogger("netbox_software_ui")


def _type_slug(instance):
    """Slug of the Custom Object Type behind a generated model instance, or None."""
    if not type(instance).__module__.startswith("netbox_custom_objects"):
        return None
    cot = getattr(instance, "custom_object_type", None)
    return getattr(cot, "slug", None)


def _category_value(obj):
    value = getattr(obj, "category", None)
    return getattr(value, "value", value) or None


@receiver(pre_save)
def set_installed_category(sender, instance, **kwargs):
    if _type_slug(instance) != INSTALLED_SLUG:
        return
    product = getattr(instance, "product", None)
    if product is not None:
        instance.category = _category_value(product)
    elif not _category_value(instance):
        instance.category = "custom"


@receiver(post_save)
def sync_product_category(sender, instance, created, **kwargs):
    if created or _type_slug(instance) != PRODUCT_SLUG:
        return
    try:
        from netbox_custom_objects.models import CustomObjectType
        Installed = CustomObjectType.objects.get(slug=INSTALLED_SLUG).get_model()
        cat = _category_value(instance)
        for obj in Installed.objects.filter(product=instance.pk).exclude(category=cat):
            if hasattr(obj, "snapshot"):
                obj.snapshot()
            obj.category = cat
            obj.save()
    except Exception:  # never block saving the product
        logger.exception("Could not sync installed_software categories for product %s", instance.pk)
