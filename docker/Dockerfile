# NetBox image with the software inventory plugins, for netbox-docker deployments.
#
#   docker build -t netbox-software-inventory:latest -f docker/Dockerfile .
#
# Override the base image to match your NetBox version (netbox-docker tag), e.g.
#   --build-arg NETBOX_IMAGE=docker.io/netboxcommunity/netbox:v4.7-5.1.2
ARG NETBOX_IMAGE=docker.io/netboxcommunity/netbox:v4.7-5.1.2
FROM ${NETBOX_IMAGE}

COPY docker/plugin_requirements.txt /opt/netbox/plugin_requirements.txt
COPY plugin/netbox-software-ui /opt/netbox/local-plugins/netbox-software-ui
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python -r /opt/netbox/plugin_requirements.txt \
 && /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/local-plugins/netbox-software-ui

# Collect the plugins' static files into the image (the dummy key is only used for this build step).
COPY docker/configuration/plugins.py /etc/netbox/config/plugins.py
RUN SECRET_KEY="build-only-not-used-at-runtime-0123456789abcdefghijklmnop" \
    /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
