# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| New fields are missing from API responses, writes to them are silently ignored, or there is a `500 Invalid field name/lookup` after setup | Some NetBox worker processes still use the old model. Restart NetBox web + worker (`docker compose restart netbox netbox-worker`). `./install.sh setup` does this automatically when `NETBOX_DOCKER_DIR` is set. |
| `The netbox-custom-objects plugin API is not reachable` | The plugin is not in `PLUGINS`, or NetBox was not restarted or migrated. Check the version under **Admin → Plugins**. |
| `401 Invalid v1 token` | A v2 token was sent as `Token ...`. Send it as `Bearer nbt_<key>.<token>`, or set `NETBOX_TOKEN` to the bare `nbt_...` value and the scripts pick the right scheme. |
| `403` on setup | The token is read-only, or the user lacks permission to add custom fields, choice sets or custom object types. |
| A new category does not appear in drop-downs after setup | Choices were added to an existing choice set. Restart `netbox` and `netbox-worker`. |
| No *Software* panel or *Add software* entry on the device page | `netbox_software_ui` is not loaded or must be listed after `netbox_custom_objects`. Check the NetBox log for `Software UI:` warnings. The plugin supports NetBox 4.7.x only. |
| Category stays empty for API-created entries | The UI plugin sets it on save. Without the plugin, send `category` yourself. |
| Script upload fails in `setup` | The script is optional. Upload `scripts/software_quick_add.py` in **Customization → Scripts → Add**, or check that scripts are stored in the default storage. |
| Static files (CSS) missing after a manual build | Run `manage.py collectstatic --no-input` in the image or on the host. |
| `docker-compose.override.yml exists already` | Add `image: netbox-software-inventory:latest` and `pull_policy: never` to `netbox` and `netbox-worker` in your existing override. |
