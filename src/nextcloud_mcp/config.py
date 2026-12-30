import os
from dataclasses import dataclass, field
from urllib.parse import urlparse


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    webdav_url: str
    username: str
    app_password: str = field(repr=False)
    request_timeout: float = 30.0
    host: str = "127.0.0.1"
    port: int = 8000
    transport: str = "stdio"
    auth_token: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, environ=None) -> "Settings":
        env = os.environ if environ is None else environ
        webdav_url = env.get("NEXTCLOUD_WEBDAV_URL", "").strip()
        username = env.get("NEXTCLOUD_USERNAME", "").strip()
        app_password = env.get("NEXTCLOUD_APP_PASSWORD", "")
        missing = [
            name
            for name, value in (
                ("NEXTCLOUD_WEBDAV_URL", webdav_url),
                ("NEXTCLOUD_USERNAME", username),
                ("NEXTCLOUD_APP_PASSWORD", app_password),
            )
            if not value
        ]
        if missing:
            raise ConfigError(
                "Missing required environment variables: " + ", ".join(missing)
            )

        parsed = urlparse(webdav_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ConfigError("NEXTCLOUD_WEBDAV_URL must be a valid HTTPS URL")
        if not webdav_url.endswith("/"):
            webdav_url += "/"

        transport = env.get("MCP_TRANSPORT", "stdio").strip().lower()
        if transport not in {"stdio", "streamable-http"}:
            raise ConfigError("MCP_TRANSPORT must be stdio or streamable-http")

        host = env.get("MCP_HOST", "127.0.0.1").strip()
        try:
            port = int(env.get("MCP_PORT", "8000"))
        except ValueError as exc:
            raise ConfigError("MCP_PORT must be an integer") from exc
        if not 1 <= port <= 65535:
            raise ConfigError("MCP_PORT must be between 1 and 65535")

        try:
            request_timeout = float(env.get("NEXTCLOUD_REQUEST_TIMEOUT", "30"))
        except ValueError as exc:
            raise ConfigError("NEXTCLOUD_REQUEST_TIMEOUT must be a number") from exc
        if request_timeout <= 0:
            raise ConfigError("NEXTCLOUD_REQUEST_TIMEOUT must be positive")

        auth_token = env.get("MCP_AUTH_TOKEN", "")
        if transport == "streamable-http" and not auth_token:
            raise ConfigError(
                "MCP_AUTH_TOKEN is required for streamable-http transport"
            )

        return cls(
            webdav_url=webdav_url,
            username=username,
            app_password=app_password,
            request_timeout=request_timeout,
            host=host,
            port=port,
            transport=transport,
            auth_token=auth_token or None,
        )
