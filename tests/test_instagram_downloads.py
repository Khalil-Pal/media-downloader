from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

import yt_dlp

os.environ.setdefault("BOT_TOKEN", "123456:test-token")

from services import downloader


class InstagramDownloadTests(unittest.TestCase):
    def test_rejected_instagram_cookie_session_retries_as_public(self) -> None:
        url = "https://www.instagram.com/reel/example/"
        for download in (False, True):
            with self.subTest(download=download):
                cookie_session = MagicMock()
                cookie_session.__enter__.return_value.extract_info.side_effect = (
                    yt_dlp.utils.DownloadError("Video info extraction failed: HTTP Error 401: Unauthorized")
                )
                public_session = MagicMock()
                info = {"title": "Public reel"}
                public_session.__enter__.return_value.extract_info.return_value = info
                options = {"cookiefile": "instagram_cookies.txt", "quiet": True}

                with patch.object(yt_dlp, "YoutubeDL", side_effect=[cookie_session, public_session]) as ydl:
                    self.assertEqual(downloader._extract_with_yt_dlp(url, options, download=download), info)

                self.assertEqual(ydl.call_args_list[0].args, (options,))
                self.assertEqual(ydl.call_args_list[1].args, ({"quiet": True},))
                public_session.__enter__.return_value.extract_info.assert_called_once_with(url, download=download)
