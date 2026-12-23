import json
import unittest
from unittest.mock import patch

import server


class ProbeTests(unittest.TestCase):
    def test_stream_input(self):
        url = "rtsp://192.0.2.10:554/stream1"
        self.assertEqual(server.parse_urls([url, "# skipped", url]), [url])
        self.assertEqual(server.parse_urls(["camera 1", "http://example.org"]), [])

    def test_endpoint_only(self):
        url = "rtsp://viewer@192.0.2.10:554/stream1?profile=low#preview"
        self.assertEqual(server.mask_url(url), "rtsp://192.0.2.10:554")
        self.assertEqual(server.parse_targets(url)[0]["source"], server.mask_url(url))

    def test_panel_and_sip(self):
        self.assertEqual(set(server.parse_ports("panel", "", [])), {80, 443, 554, 5060, 8080})
        self.assertEqual(set(server.parse_ports("sip", "", [])), {5060, 5061})

    def test_video(self):
        stream = {
            "codec_type": "video",
            "codec_name": "h264",
            "width": 1920,
            "height": 1080,
            "avg_frame_rate": "25/1",
        }
        result = server.analyze_probe(1, "rtsp://192.0.2.10/stream1", {"streams": [stream]}, 42)
        self.assertEqual(result["resolution"], "1920x1080")
        self.assertEqual(result["fps"], 25)
        self.assertNotIn("stream1", json.dumps(result))

    def test_no_video(self):
        result = server.analyze_probe(1, "rtsp://192.0.2.10/audio", {"streams": []}, 42)
        self.assertEqual(result["status"], "warn")

    def test_connection_refused(self):
        self.assertEqual(server.classify_error("Connection refused"), "refused")

    def test_health_contains_no_installation_paths(self):
        with (
            patch.object(server, "ffprobe_path", return_value="local/bin/ffprobe"),
            patch.object(server, "ffmpeg_path", return_value="local/bin/ffmpeg"),
            patch.object(server, "vlc_path", return_value=None),
        ):
            self.assertEqual(
                server.tool_status(),
                {
                    "ok": True,
                    "ffprobe_available": True,
                    "ffmpeg_available": True,
                    "vlc_available": False,
                },
            )

    def test_stream_details_stay_out_of_failure_reports(self):
        url = "rtsp://viewer@192.0.2.10:554/live?profile=internal"
        report = server.failure(1, url, server.time.perf_counter(), "timeout", "Failed " + url)
        self.assertEqual(report["url"], "rtsp://192.0.2.10:554")
        for part in ("viewer", "/live", "profile="):
            self.assertNotIn(part, json.dumps(report))
