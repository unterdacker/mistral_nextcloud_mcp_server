import logging
import os
import secrets

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse

from .config import ConfigError, Settings
from .webdav import WebDAVClient


class BearerAuthMiddleware:
    def __init__(self, app, token: str):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        expected = f"Bearer {self.token}"
        if not secrets.compare_digest(authorization, expected):
            response = JSONResponse({"error": "unauthorized"}, status_code=401)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def create_server(settings: Settings) -> FastMCP:
    client = WebDAVClient(
        base_url=settings.webdav_url,
        username=settings.username,
        password=settings.app_password,
        timeout=settings.request_timeout,
    )
    server = FastMCP(
        "nextcloud",
        instructions=(
            "Organize Nextcloud files with the user. Read files and folders, "
            "propose a sorting plan, and wait for explicit approval before "
            "creating folders or moving files. Never delete files or overwrite "
            "existing files."
        ),
    )
    read_only = ToolAnnotations(read_only_hint=True)
    write_access = ToolAnnotations(read_only_hint=False)

    @server.tool(annotations=read_only)
    async def list_files(path: str = "", recursive: bool = False, max_items: int = 500) -> dict:
        """List files and folders below a Nextcloud WebDAV path."""
        return await client.list_directory(path, recursive, max_items)

    @server.tool(annotations=read_only)
    async def read_file(path: str, max_bytes: int = 200_000) -> dict:
        """Read a UTF-8 text file, up to a configurable size limit."""
        return await client.read_file(path, max_bytes)

    @server.tool(annotations=read_only)
    async def get_metadata(path: str = "") -> dict:
        """Get metadata for a Nextcloud file or folder."""
        return await client.get_metadata(path)

    @server.tool(annotations=write_access)
    async def create_folder(path: str) -> dict:
        """Create a folder. Existing folders are returned unchanged."""
        return await client.create_folder(path)

    @server.tool(annotations=write_access)
    async def move_file(source: str, destination: str) -> dict:
        """Move a file or folder without overwriting an existing destination."""
        return await client.move_file(source, destination)

    return server


def create_http_app(server: FastMCP, auth_token: str):
    return BearerAuthMiddleware(server.streamable_http_app(), auth_token)


def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        raise SystemExit(str(exc)) from exc

    server = create_server(settings)
    if settings.transport == "stdio":
        server.run(transport="stdio")
        return

    import uvicorn

    app = create_http_app(server, settings.auth_token or "")
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
