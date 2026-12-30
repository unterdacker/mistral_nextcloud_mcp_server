import pytest

from nextcloud_mcp.config import ConfigError, Settings


BASE_ENV = {
    "NEXTCLOUD_WEBDAV_URL": "https://cloud.example.com/remote.php/dav/files/alice/",
    "NEXTCLOUD_USERNAME": "alice",
    "NEXTCLOUD_APP_PASSWORD": "app-password",
}


def test_settings_from_env():
    settings = Settings.from_env(BASE_ENV)
    assert settings.host == "127.0.0.1"
    assert settings.transport == "stdio"
    assert settings.webdav_url.endswith("/")


def test_missing_credentials_are_rejected():
    with pytest.raises(ConfigError, match="NEXTCLOUD_USERNAME"):
        Settings.from_env({**BASE_ENV, "NEXTCLOUD_USERNAME": ""})


def test_http_transport_requires_auth_token():
    with pytest.raises(ConfigError, match="MCP_AUTH_TOKEN"):
        Settings.from_env({**BASE_ENV, "MCP_TRANSPORT": "streamable-http"})


def test_insecure_webdav_url_is_rejected():
    with pytest.raises(ConfigError, match="HTTPS"):
        Settings.from_env(
            {**BASE_ENV, "NEXTCLOUD_WEBDAV_URL": "http://cloud.example.com/dav/"}
        )
