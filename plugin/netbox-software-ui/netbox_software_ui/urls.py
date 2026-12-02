from django.urls import path

from . import views

urlpatterns = [
    path("quick-add/", views.QuickAddRedirectView.as_view(), name="quick_add"),
    path("devices/<int:pk>/add-software/", views.DeviceAddSoftwareView.as_view(), name="device_add_software"),
    path("vms/<int:pk>/add-software/", views.DeviceAddSoftwareView.as_view(kind="virtual_machine"), name="vm_add_software"),
]
