# Nextcloud MCP Server

A small MCP server that lets an AI agent inspect and organize Nextcloud files over WebDAV. The agent can list files, read text files, and propose a sorting plan. Creating folders and moving files are separate write actions and should only happen after explicit approval.

## Features

| Tool | Description |
| --- | --- |
| `list_files` | List files and folders, optionally recursively |
| `read_file` | Read UTF-8 text files up to a configured size limit |
| `get_metadata` | Get metadata for a file or folder |
| `create_folder` | Create a folder; existing folders are left unchanged |
| `move_file` | Move a file or folder without overwriting the destination |

The server does not delete files or overwrite existing destinations. Binary files are not read as text.

## Security

- Nextcloud uses an **app password**, not your regular Nextcloud password. You can create one in your Nextcloud personal settings.
- `NEXTCLOUD_WEBDAV_URL` must be an HTTPS URL.
- The HTTP transport requires a bearer token stored in `MCP_AUTH_TOKEN`.
- The default bind address for local development is `127.0.0.1`.
- The Proxmox installer configures the server in the LXC with bearer authentication, but it does **not** create port forwarding, reverse-proxy rules, or public firewall rules.
- Credentials do not belong in this repository or in chat.

## Configuration

| Variable | Description |
| --- | --- |
| `NEXTCLOUD_WEBDAV_URL` | Full WebDAV URL, for example `https://cloud.example.com/remote.php/dav/files/user/` |
| `NEXTCLOUD_USERNAME` | Nextcloud username |
| `NEXTCLOUD_APP_PASSWORD` | Nextcloud app password |
| `NEXTCLOUD_REQUEST_TIMEOUT` | Optional timeout in seconds; defaults to `30` |
| `MCP_TRANSPORT` | `stdio` for local MCP clients or `streamable-http` for HTTP |
| `MCP_HOST` | HTTP bind address; defaults to `127.0.0.1` |
| `MCP_PORT` | HTTP port; defaults to `8000` |
| `MCP_AUTH_TOKEN` | Required for `streamable-http` |

## Run locally

Requirements: Python 3.11 or newer and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev

export NEXTCLOUD_WEBDAV_URL="https://cloud.example.com/remote.php/dav/files/user/"
export NEXTCLOUD_USERNAME="user"
export NEXTCLOUD_APP_PASSWORD="your-app-password"

uv run nextcloud-mcp
```

For HTTP instead of stdio:

```bash
export MCP_TRANSPORT="streamable-http"
export MCP_HOST="127.0.0.1"
export MCP_PORT="8000"
export MCP_AUTH_TOKEN="a-long-random-token"

uv run nextcloud-mcp
```

The MCP endpoint is then `http://127.0.0.1:8000/mcp`. Clients must send the header `Authorization: Bearer <token>`.

## Install on Proxmox VE

The script `ct/nextcloud-mcp.sh` is intended for the **Proxmox VE host**. It:

1. creates an unprivileged Debian 12 LXC,
2. assigns 2 CPU cores, 2048 MB RAM, and 8 GB disk by default,
3. copies the project into the container,
4. installs Python and the Python dependencies,
5. creates and starts a systemd service.

Because the repository is public, the installer can be downloaded directly with raw `curl`. Run this command in the Proxmox Linux shell:

```bash
var_cpu=2 var_ram=2048 var_disk=8 bash -c "$(curl -fsSL https://raw.githubusercontent.com/unterdacker/mistral_nextcloud_mcp_server/main/ct/nextcloud-mcp.sh)"
```

You can adjust the resources:

- `var_cpu`: number of CPU cores
- `var_ram`: RAM in MB
- `var_disk`: disk size in GB

Additional options are `NODE`, `STORAGE`, `TEMPLATE_STORAGE`, `CT_TEMPLATE`, `CT_ID`, `NET0`, and `PROJECT_ARCHIVE_URL`.

The installer asks for the Nextcloud WebDAV URL, username, and app password. It generates a bearer token and stores the configuration in `/etc/nextcloud-mcp.env` inside the LXC. The token is not printed.

Alternatively, run the script from a local clone:

```bash
sudo bash /path/to/repository/ct/nextcloud-mcp.sh
```

After installation, the MCP endpoint inside the LXC is shown, for example `http://<CT-IP>:8000/mcp`. Mistral Studio requires a securely provided HTTPS URL with bearer authentication; this installer does not configure that public access.

View logs:

```bash
pct exec <CT-ID> -- journalctl -u nextcloud-mcp.service -f
```

## Tests

```bash
uv sync --extra dev
uv run pytest -q
bash -n ct/nextcloud-mcp.sh proxmox/ct-setup.sh
```

## Project structure

```text
src/nextcloud_mcp/   Python server and WebDAV client
tests/               Unit tests
ct/                  Proxmox LXC installer
proxmox/             In-container service setup
```
