from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yt_dlp

os.environ.setdefault("BOT_TOKEN", "123456:test-token")

from services import downloader


class YouTubeDownloadTests(unittest.TestCase):
    def test_local_node_is_enabled_when_deno_is_unavailable(self) -> None:
        with (
            patch.dict(os.environ, {"DENO_PATH": ""}),
            patch.object(downloader.shutil, "which", side_effect=[None, "node.exe"]),
        ):
            self.assertEqual(
                downloader._get_runtime_options("https://youtu.be/example"),
                {"js_runtimes": {"node": {"path": "node.exe"}}},
            )

    def test_retries_keep_cookies_deno_chunks_and_original_client_order(self) -> None:
        url = "https://youtu.be/example"
        attempts = []

        def on_progress(_status):
            pass

        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory)
            source = session / "media.mp4"
            prepared = session / "media_telegram.mp4"

            @contextmanager
            def youtube_dl(options):
                attempts.append(options)

                def extract_info(actual_url, *, download):
                    self.assertEqual(actual_url, url)
                    self.assertTrue(download)
                    self.assertFalse(source.exists())
                    source.write_bytes(b"media")
                    retry_errors = (
                        "Requested format is not available",
                        "Sign in to confirm you’re not a bot",
                        "HTTP Error 403: Forbidden",
                    )
                    if len(attempts) <= len(retry_errors):
                        raise yt_dlp.utils.DownloadError(retry_errors[len(attempts) - 1])
                    return {"extractor_key": "Youtube"}

                yield SimpleNamespace(extract_info=extract_info)

            with (
                patch.dict(os.environ, {"DENO_PATH": "/usr/local/bin/deno"}),
                patch.object(downloader.yt_dlp, "YoutubeDL", side_effect=youtube_dl),
                patch.object(downloader, "get_youtube_cookies_file", return_value="test-cookies.txt"),
                patch.object(downloader, "_normalise_video_for_telegram", return_value=prepared) as normalise,
                self.assertLogs(downloader.logger, level="INFO") as logs,
            ):
                path, _ = downloader._download_sync(
                    url, session, downloader.QUALITY_FORMATS["720"], False, on_progress,
                )
            normalise.assert_called_once_with(source)
            self.assertEqual(path, prepared)
            self.assertIn("telegram_prepare_seconds=", logs.output[-1])

        self.assertEqual(
            [options["extractor_args"].get("youtube", {}).get("player_client") for options in attempts],
            [["mweb"], ["web"], ["android"], None],
        )
        self.assertIn("server_home", attempts[0]["extractor_args"]["youtubepot-bgutilscript"])
        for options in attempts:
            self.assertIn("deno", options["js_runtimes"])
            self.assertEqual(options["cookiefile"], "test-cookies.txt")
            self.assertEqual(options["http_chunk_size"], 10 * 1024 * 1024)
            self.assertEqual(options["progress_hooks"], [on_progress])
            self.assertEqual(options["format"], downloader.QUALITY_FORMATS["720"])
            self.assertEqual(options["merge_output_format"], "mp4")
            self.assertNotIn("concurrent_fragment_downloads", options)
