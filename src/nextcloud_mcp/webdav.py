from collections import deque
from urllib.parse import quote, unquote, urljoin, urlparse
import xml.etree.ElementTree as ET

import httpx


DAV_NAMESPACES = {"d": "DAV:"}


class WebDAVError(RuntimeError):
    pass


def normalize_relative_path(path: str) -> str:
    if not isinstance(path, str):
        raise ValueError("Path must be a string")
    if "\x00" in path:
        raise ValueError("Path contains a null byte")
    if "://" in path:
        raise ValueError("Use a path relative to the WebDAV root")

    parts = []
    for part in path.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise ValueError("Parent path segments are not allowed")
        parts.append(part)
    return "/".join(parts)


class WebDAVClient:
    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url if base_url.endswith("/") else base_url + "/"
        self.username = username
        self.password = password
        self.timeout = timeout
        self.transport = transport
        self.base_path = unquote(urlparse(self.base_url).path)
        if not self.base_path.endswith("/"):
            self.base_path += "/"

    def url_for(self, path: str = "") -> str:
        relative_path = normalize_relative_path(path)
        return urljoin(self.base_url, quote(relative_path, safe="/"))

    async def _request(
        self,
        method: str,
        path: str = "",
        *,
        expected: set[int],
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        async with httpx.AsyncClient(
            auth=(self.username, self.password),
            timeout=self.timeout,
            transport=self.transport,
            follow_redirects=False,
        ) as client:
            response = await client.request(
                method,
                self.url_for(path),
                headers=headers or {},
            )

        if response.status_code not in expected:
            detail = response.text[:300].replace("\n", " ")
            raise WebDAVError(
                f"WebDAV {method} {path or '/'} failed with HTTP "
                f"{response.status_code}: {detail}"
            )
        return response

    def _href_to_relative(self, href: str) -> str:
        absolute_href = urljoin(self.base_url, href)
        href_path = unquote(urlparse(absolute_href).path)
        base_without_slash = self.base_path.rstrip("/")
        href_without_slash = href_path.rstrip("/")
        if href_without_slash == base_without_slash:
            return ""
        if href_path.startswith(self.base_path):
            return href_path[len(self.base_path) :].strip("/")
        raise WebDAVError(f"WebDAV returned an unexpected path: {href}")

    def _parse_multistatus(self, xml_content: str) -> list[dict]:
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as exc:
            raise WebDAVError("WebDAV returned invalid XML") from exc

        entries = []
        for response_element in root.findall("d:response", DAV_NAMESPACES):
            href = response_element.findtext(
                "d:href", default="", namespaces=DAV_NAMESPACES
            )
            if not href:
                continue
            prop = response_element.find("d:propstat/d:prop", DAV_NAMESPACES)
            if prop is None:
                continue

            resource_type = prop.find("d:resourcetype", DAV_NAMESPACES)
            is_directory = (
                resource_type is not None
                and resource_type.find("d:collection", DAV_NAMESPACES) is not None
            )
            size_text = prop.findtext(
                "d:getcontentlength", default="", namespaces=DAV_NAMESPACES
            )
            try:
                size = int(size_text) if size_text else (0 if is_directory else None)
            except ValueError:
                size = None

            entries.append(
                {
                    "path": self._href_to_relative(href),
                    "is_directory": is_directory,
                    "size": size,
                    "modified": prop.findtext(
                        "d:getlastmodified", default="", namespaces=DAV_NAMESPACES
                    )
                    or None,
                    "mime_type": prop.findtext(
                        "d:getcontenttype", default="", namespaces=DAV_NAMESPACES
                    )
                    or None,
                    "etag": prop.findtext(
                        "d:getetag", default="", namespaces=DAV_NAMESPACES
                    )
                    or None,
                }
            )
        return entries

    async def get_metadata(self, path: str = "") -> dict:
        relative_path = normalize_relative_path(path)
        response = await self._request(
            "PROPFIND", relative_path, expected={200, 207}, headers={"Depth": "0"}
        )
        entries = self._parse_multistatus(response.text)
        for entry in entries:
            if entry["path"] == relative_path:
                return entry
        if entries:
            return entries[0]
        raise WebDAVError(f"No metadata returned for {relative_path or '/'}")

    async def _list_once(self, path: str) -> list[dict]:
        response = await self._request(
            "PROPFIND", path, expected={200, 207}, headers={"Depth": "1"}
        )
        return self._parse_multistatus(response.text)

    async def list_directory(
        self, path: str = "", recursive: bool = False, max_items: int = 500
    ) -> dict:
        if not 1 <= max_items <= 10000:
            raise ValueError("max_items must be between 1 and 10000")
        root = normalize_relative_path(path)

        if not recursive:
            entries = [
                entry
                for entry in await self._list_once(root)
                if entry["path"] != root
            ]
            return {
                "path": root,
                "entries": entries[:max_items],
                "truncated": len(entries) > max_items,
            }

        results = []
        queue = deque([root])
        visited = set()
        truncated = False
        while queue and len(results) < max_items:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            for entry in await self._list_once(current):
                if entry["path"] == current:
                    continue
                if len(results) >= max_items:
                    truncated = True
                    break
                results.append(entry)
                if entry["is_directory"]:
                    queue.append(entry["path"])
            if len(results) >= max_items and queue:
                truncated = True

        return {"path": root, "entries": results, "truncated": truncated}

    async def read_file(self, path: str, max_bytes: int = 200_000) -> dict:
        if not 1 <= max_bytes <= 5_000_000:
            raise ValueError("max_bytes must be between 1 and 5000000")
        relative_path = normalize_relative_path(path)
        if not relative_path:
            raise ValueError("A file path is required")

        metadata = await self.get_metadata(relative_path)
        if metadata["is_directory"]:
            raise ValueError(f"{relative_path} is a folder")
        size = metadata.get("size")
        if size is not None and size > max_bytes:
            raise ValueError(
                f"File is {size} bytes; maximum allowed is {max_bytes} bytes"
            )

        response = await self._request("GET", relative_path, expected={200, 206})
        content = response.content
        truncated = len(content) > max_bytes
        if truncated:
            content = content[:max_bytes]
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("File is not UTF-8 text; binary files are not supported") from exc
        return {
            "path": relative_path,
            "content": text,
            "truncated": truncated,
            "size": len(content),
        }

    async def create_folder(self, path: str) -> dict:
        relative_path = normalize_relative_path(path)
        if not relative_path:
            raise ValueError("A folder path is required")
        response = await self._request(
            "MKCOL", relative_path, expected={201, 204, 205, 405}
        )
        if response.status_code == 405:
            metadata = await self.get_metadata(relative_path)
            if metadata["is_directory"]:
                return {"path": relative_path, "created": False}
            raise WebDAVError(f"{relative_path} exists but is not a folder")
        return {"path": relative_path, "created": True}

    async def move_file(self, source: str, destination: str) -> dict:
        source_path = normalize_relative_path(source)
        destination_path = normalize_relative_path(destination)
        if not source_path or not destination_path:
            raise ValueError("Source and destination are required")
        if source_path == destination_path:
            return {"source": source_path, "destination": destination_path, "moved": False}

        await self._request(
            "MOVE",
            source_path,
            expected={201, 204},
            headers={
                "Destination": self.url_for(destination_path),
                "Overwrite": "F",
            },
        )
        return {"source": source_path, "destination": destination_path, "moved": True}
