import httpx
import pytest

from nextcloud_mcp.webdav import WebDAVClient, normalize_relative_path


BASE_URL = "https://cloud.example.com/remote.php/dav/files/alice/"

ROOT_XML = """<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:">
  <d:response>
    <d:href>/remote.php/dav/files/alice/</d:href>
    <d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/alice/Documents</d:href>
    <d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/alice/notes.txt</d:href>
    <d:propstat><d:prop>
      <d:resourcetype/>
      <d:getcontentlength>5</d:getcontentlength>
      <d:getlastmodified>Mon, 01 Jan 2024 00:00:00 GMT</d:getlastmodified>
      <d:getcontenttype>text/plain</d:getcontenttype>
      <d:getetag>etag-1</d:getetag>
    </d:prop></d:propstat>
  </d:response>
</d:multistatus>
"""

FILE_XML = """<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:">
  <d:response>
    <d:href>/remote.php/dav/files/alice/notes.txt</d:href>
    <d:propstat><d:prop>
      <d:resourcetype/>
      <d:getcontentlength>5</d:getcontentlength>
    </d:prop></d:propstat>
  </d:response>
</d:multistatus>
"""


def make_client(handler) -> WebDAVClient:
    return WebDAVClient(
        BASE_URL,
        "alice",
        "app-password",
        transport=httpx.MockTransport(handler),
    )


async def test_list_directory_parses_webdav_entries():
    async def handler(request):
        assert request.method == "PROPFIND"
        assert request.headers["depth"] == "1"
        return httpx.Response(207, text=ROOT_XML)

    result = await make_client(handler).list_directory()
    assert [entry["path"] for entry in result["entries"]] == [
        "Documents",
        "notes.txt",
    ]
    assert result["entries"][1]["size"] == 5
    assert result["truncated"] is False


async def test_read_file_returns_text():
    async def handler(request):
        if request.method == "PROPFIND":
            return httpx.Response(207, text=FILE_XML)
        assert request.method == "GET"
        return httpx.Response(200, content=b"hello")

    result = await make_client(handler).read_file("notes.txt")
    assert result["content"] == "hello"
    assert result["truncated"] is False


async def test_move_file_uses_destination_and_no_overwrite():
    async def handler(request):
        assert request.method == "MOVE"
        assert request.headers["destination"] == BASE_URL + "Archive/notes.txt"
        assert request.headers["overwrite"] == "F"
        return httpx.Response(201)

    result = await make_client(handler).move_file("notes.txt", "Archive/notes.txt")
    assert result["moved"] is True


async def test_create_folder_is_idempotent():
    async def handler(request):
        if request.method == "MKCOL":
            return httpx.Response(405)
        assert request.method == "PROPFIND"
        return httpx.Response(
            207,
            text="""<d:multistatus xmlns:d="DAV:"><d:response>
                <d:href>/remote.php/dav/files/alice/Documents</d:href>
                <d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat>
            </d:response></d:multistatus>""",
        )

    result = await make_client(handler).create_folder("Documents")
    assert result == {"path": "Documents", "created": False}


def test_parent_path_segments_are_rejected():
    with pytest.raises(ValueError, match="Parent path"):
        normalize_relative_path("../secret")
