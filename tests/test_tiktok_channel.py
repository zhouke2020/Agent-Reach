# -*- coding: utf-8 -*-

import json
from unittest.mock import Mock, patch

from agent_reach.channels.tiktok import TikTokChannel
from agent_reach.probe import ProbeResult


def _probe(status="ok", output="", hint=""):
    return ProbeResult(status=status, output=output, hint=hint)


def _cp(stdout="", stderr="", returncode=0):
    m = Mock()
    m.stdout = stdout
    m.stderr = stderr
    m.returncode = returncode
    return m


# --- can_handle ---

def test_can_handle_standard_url():
    assert TikTokChannel().can_handle("https://www.tiktok.com/@creator/video/123456")


def test_can_handle_vm_short_url():
    assert TikTokChannel().can_handle("https://vm.tiktok.com/abcdef/")


def test_can_handle_rejects_non_tiktok():
    assert not TikTokChannel().can_handle("https://www.youtube.com/watch?v=abc")


def test_can_handle_rejects_youtube_shorts():
    assert not TikTokChannel().can_handle("https://youtube.com/shorts/abc")


# --- check ---

def test_check_ytdlp_ok():
    ch = TikTokChannel()
    with patch("agent_reach.channels.tiktok.probe_command", return_value=_probe("ok", "2024.1.1")):
        status, msg = ch.check()
    assert status == "ok"
    assert ch.active_backend == "yt-dlp"


def test_check_ytdlp_missing():
    ch = TikTokChannel()
    with patch("agent_reach.channels.tiktok.probe_command", return_value=_probe("missing")):
        status, msg = ch.check()
    assert status == "off"
    assert ch.active_backend is None
    assert "yt-dlp" in msg


def test_check_ytdlp_broken():
    ch = TikTokChannel()
    with patch("agent_reach.channels.tiktok.probe_command",
               return_value=_probe("broken", hint="reinstall hint")):
        status, msg = ch.check()
    assert status == "error"
    assert ch.active_backend is None
    assert "reinstall hint" in msg


def test_check_ytdlp_runtime_error():
    ch = TikTokChannel()
    with patch("agent_reach.channels.tiktok.probe_command",
               return_value=_probe("error", output="some error")):
        status, msg = ch.check()
    assert status == "error"
    assert ch.active_backend is None


# --- read ---

_VIDEO_JSON = {
    "title": "Test Video #fyp",
    "uploader": "Test Creator",
    "uploader_id": "@testcreator",
    "like_count": 1000,
    "comment_count": 50,
    "view_count": 10000,
    "upload_date": "20240101",
    "duration": 30,
    "tags": ["fyp", "test"],
    "webpage_url": "https://www.tiktok.com/@testcreator/video/123456",
}


def test_read_returns_metadata():
    ch = TikTokChannel()
    with patch("subprocess.run", return_value=_cp(stdout=json.dumps(_VIDEO_JSON), returncode=0)):
        result = ch.read("https://www.tiktok.com/@testcreator/video/123456")
    assert result["title"] == "Test Video #fyp"
    assert result["uploader"] == "Test Creator"
    assert result["like_count"] == 1000
    assert result["view_count"] == 10000
    assert result["tags"] == ["fyp", "test"]
    assert "tiktok.com" in result["url"]


def test_read_raises_on_ytdlp_error():
    ch = TikTokChannel()
    with patch("subprocess.run", return_value=_cp(stderr="HTTP Error 404", returncode=1)):
        try:
            ch.read("https://www.tiktok.com/@testcreator/video/123456")
            assert False, "Expected RuntimeError"
        except RuntimeError as e:
            assert "404" in str(e)


# --- get_user_videos ---

def test_get_user_videos_returns_list():
    ch = TikTokChannel()
    items = [
        {
            "title": f"Video {i}",
            "url": f"https://www.tiktok.com/@user/video/{i}",
            "view_count": i * 100,
            "like_count": i * 10,
            "upload_date": "20240101",
        }
        for i in range(3)
    ]
    stdout = "\n".join(json.dumps(item) for item in items)
    with patch("subprocess.run", return_value=_cp(stdout=stdout, returncode=0)):
        result = ch.get_user_videos("testuser", limit=3)
    assert len(result) == 3
    assert result[0]["title"] == "Video 0"
    assert result[2]["view_count"] == 200


def test_get_user_videos_skips_malformed_lines():
    ch = TikTokChannel()
    stdout = json.dumps({"title": "Good", "url": "https://tiktok.com/v/1"}) + "\nnot-json\n"
    with patch("subprocess.run", return_value=_cp(stdout=stdout, returncode=0)):
        result = ch.get_user_videos("testuser")
    assert len(result) == 1
    assert result[0]["title"] == "Good"


def test_get_user_videos_raises_on_error():
    ch = TikTokChannel()
    with patch("subprocess.run", return_value=_cp(stderr="User not found", returncode=1)):
        try:
            ch.get_user_videos("nonexistent")
            assert False, "Expected RuntimeError"
        except RuntimeError as e:
            assert "User not found" in str(e)


# --- search ---

def test_search_returns_exa_suggestion():
    ch = TikTokChannel()
    result = ch.search("python tutorial")
    assert len(result) == 1
    assert "error" in result[0]
    assert "Exa" in result[0]["error"]
    assert "python tutorial" in result[0]["error"]


def test_search_embeds_query_in_suggestion():
    ch = TikTokChannel()
    result = ch.search("cooking recipes")
    assert "cooking recipes" in result[0]["error"]
