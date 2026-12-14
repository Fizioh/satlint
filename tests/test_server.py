"""The MCP server, called in-process through an MCP client."""

import asyncio
from typing import Any

import pytest

from .test_cli import _with_streak_on_the_prediction

mcp = pytest.importorskip("mcp")

from satlint.server import create_server  # noqa: E402


def call(server, tool: str, arguments: dict[str, Any]):
    async def run():
        async with mcp.Client(server) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def list_tools(server):
    async def run():
        async with mcp.Client(server) as client:
            return (await client.list_tools()).tools

    return asyncio.run(run())


def test_two_read_only_tools(tmp_path):
    tools = {t.name: t for t in list_tools(create_server(tmp_path))}
    assert set(tools) == {"predict_trails", "lint_image"}
    for tool in tools.values():
        assert tool.description
        assert tool.annotations.read_only_hint is True


def test_predict_trails(image_on_satellite, elements_file):
    server = create_server(image_on_satellite.parent)
    result = call(
        server,
        "predict_trails",
        {"image": image_on_satellite.name, "elements_file": elements_file.name},
    )
    assert not result.is_error
    (track,) = result.structured_content["tracks"]
    assert track["norad_id"] == 70001


def test_lint_image(image_on_satellite, elements_file):
    pytest.importorskip("skimage")
    _with_streak_on_the_prediction(image_on_satellite, elements_file, shift_px=4.0)
    server = create_server(image_on_satellite.parent)
    result = call(
        server,
        "lint_image",
        {"image": image_on_satellite.name, "elements_file": elements_file.name},
    )
    assert not result.is_error
    (s,) = result.structured_content["streaks"]
    assert s["status"] == "matched"
    assert s["norad_id"] == 70001


def test_paths_outside_the_root_and_bad_images_are_tool_errors(tmp_path, image_on_satellite):
    server = create_server(tmp_path / "sub")
    (tmp_path / "sub").mkdir()
    result = call(server, "predict_trails", {"image": "../" + image_on_satellite.name})
    assert result.is_error
    assert "outside" in result.content[0].text
    (tmp_path / "sub" / "bad.fits").write_text("not a fits file")
    result = call(server, "predict_trails", {"image": "bad.fits"})
    assert result.is_error
