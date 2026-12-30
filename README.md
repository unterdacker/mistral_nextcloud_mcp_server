# Nextcloud MCP Server

Ein kleiner MCP-Server, mit dem ein KI-Agent Nextcloud-Dateien über WebDAV untersuchen und ordnen kann. Der Agent kann Dateien auflisten, Textdateien lesen und einen Sortierplan vorschlagen. Ordner erstellen und Dateien verschieben sind Separate Schreibaktionen und sollten nur nach einer ausdrücklichen Freigabe erfolgen.

## Was der Server kann

| Tool | Funktion |
| --- | --- |
| `list_files` | Dateien und Ordner auflisten, optional rekursiv |
| `read_file` | UTF-8-Textdateien bis zu einer konfigurierten Größe lesen |
| `get_metadata` | Metadaten einer Datei oder eines Ordners abrufen |
| `create_folder` | Einen Ordner erstellen; vorhandene Ordner bleiben unverändert |
| `move_file` | Eine Datei oder einen Ordner verschieben, ohne zu überschreiben |

Der Server löscht keine Dateien und überschreibt keine Zieldateien. Binäre Dateien werden nicht als Text gelesen.

## Sicherheitshinweise

- Für Nextcloud wird ein **App-Passwort** verwendet, nicht das normale Nextcloud-Passwort. Du kannst es in Nextcloud unter den persönlichen Einstellungen erstellen.
- `NEXTCLOUD_WEBDAV_URL` muss eine HTTPS-URL sein.
- Der HTTP-Transport verlangt einen Bearer-Token. Der Token steht in `MCP_AUTH_TOKEN`.
- Für die lokale Entwicklung ist der Standard-Bind `127.0.0.1`.
- Das Proxmox-Installationsskript konfiguriert den Server im LXC mit Bearer-Authentifizierung, legt aber **kein Port-Forwarding, keine Reverse-Proxy-Regeln und keine öffentlichen Firewall-Regeln** an.
- Zugangsdaten gehören nicht in dieses Repository und nicht in den Chat.

## Konfiguration

| Variable | Bedeutung |
| --- | --- |
| `NEXTCLOUD_WEBDAV_URL` | Vollständige WebDAV-URL, zum Beispiel `https://cloud.example.com/remote.php/dav/files/benutzer/` |
| `NEXTCLOUD_USERNAME` | Nextcloud-Benutzername |
| `NEXTCLOUD_APP_PASSWORD` | Nextcloud-App-Passwort |
| `NEXTCLOUD_REQUEST_TIMEOUT` | Optional, Timeout in Sekunden, Standard `30` |
| `MCP_TRANSPORT` | `stdio` für lokale MCP-Clients oder `streamable-http` für HTTP |
| `MCP_HOST` | HTTP-Bind-Adresse, Standard `127.0.0.1` |
| `MCP_PORT` | HTTP-Port, Standard `8000` |
| `MCP_AUTH_TOKEN` | Erforderlich für `streamable-http` |

## Lokal starten

Voraussetzungen: Python 3.11 oder neuer und [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev

export NEXTCLOUD_WEBDAV_URL="https://cloud.example.com/remote.php/dav/files/benutzer/"
export NEXTCLOUD_USERNAME="benutzer"
export NEXTCLOUD_APP_PASSWORD="dein-app-passwort"

uv run nextcloud-mcp
```

Für HTTP statt stdio:

```bash
export MCP_TRANSPORT="streamable-http"
export MCP_HOST="127.0.0.1"
export MCP_PORT="8000"
export MCP_AUTH_TOKEN="ein-langer-zufälliger-token"

uv run nextcloud-mcp
```

Der MCP-Endpunkt ist dann `http://127.0.0.1:8000/mcp`. Clients müssen den Header `Authorization: Bearer <token>` senden.

## Installation auf Proxmox VE

Das Skript `proxmox/install.sh` ist für den **Proxmox-VE-Host** gedacht. Es:

1. legt einen unprivilegierten Debian-12-LXC an,
2. weist standardmäßig 2 CPU-Kerne, 2048 MB RAM und 8 GB Disk zu,
3. kopiert das Projekt in den Container,
4. installiert Python und die Python-Abhängigkeiten,
5. erstellt einen systemd-Dienst und startet ihn.

Standardwerte können über Umgebungsvariablen geändert werden, zum Beispiel `NODE`, `STORAGE`, `TEMPLATE_STORAGE`, `CT_TEMPLATE`, `CT_ID`, `CORES`, `RAM`, `DISK` und `NET0`.

Da dieses Repository privat ist, funktioniert ein anonymer Download nicht. Klone das Repository auf dem Proxmox-Host; Git fragt nach deinen GitHub-Zugangsdaten:

```bash
git clone --depth 1 https://github.com/unterdacker/mistral_nextcloud_mcp_server.git /tmp/mistral-nextcloud-mcp && sudo bash /tmp/mistral-nextcloud-mcp/proxmox/install.sh
```

Du kannst das Skript auch direkt aus einem bereits geklonten Repository starten:

```bash
sudo bash /pfad/zum/repository/proxmox/install.sh
```

Der Installer fragt nach der Nextcloud-WebDAV-URL, dem Benutzernamen und dem App-Passwort. Er erzeugt einen Bearer-Token und speichert alle Konfiguration unter `/etc/nextcloud-mcp.env` im LXC. Der Token wird nicht ausgegeben.

Nach der Installation siehst du den MCP-Endpunkt im LXC, zum Beispiel `http://<CT-IP>:8000/mcp`. Für Mistral Studio wird eine von dir sicher bereitgestellte HTTPS-URL mit Bearer-Authentifizierung benötigt; diese Installation richtet diese öffentliche Erreichbarkeit nicht ein.

Logs anzeigen:

```bash
pct exec <CT-ID> -- journalctl -u nextcloud-mcp.service -f
```

## Tests

```bash
uv sync --extra dev
uv run pytest -q
bash -n proxmox/install.sh proxmox/ct-setup.sh
```

## Projektstruktur

```text
src/nextcloud_mcp/   Python-Server und WebDAV-Client
tests/               Unit-Tests
proxmox/             LXC-Installation und Dienst-Setup
```
