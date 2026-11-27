from __future__ import annotations

import os
import unittest

from yt_dlp.extractor.tiktok import TikTokIE, TikTokVMIE

os.environ.setdefault("BOT_TOKEN", "123456:test-token")

from services.downloader import _normalize_tiktok_url
from utils.validators import detect_platform


class TikTokDownloadTests(unittest.TestCase):
    def test_video_and_share_urls_route_to_the_installed_extractors(self) -> None:
        cases = (
            ("https://www.tiktok.com/@creator/video/1234567890", TikTokIE),
            ("https://tiktok.com/@creator/video/1234567890?lang=en", TikTokIE),
            ("https://www.tiktok.com/embed/1234567890", TikTokIE),
            ("https://www.tiktok.com/share/video/1234567890/", TikTokIE),
            ("https://tiktokv.com/share/video/1234567890/", TikTokIE),
            ("https://www.tiktok.com/t/ZS12345/", TikTokVMIE),
            ("https://vm.tiktok.com/ZS12345/", TikTokVMIE),
            ("https://vt.tiktok.com/ZS12345/", TikTokVMIE),
        )
        for url, extractor in cases:
            with self.subTest(url=url):
                self.assertEqual(detect_platform(url), "TikTok")
                self.assertTrue(extractor.suitable(_normalize_tiktok_url(url)))

        self.assertEqual(
            _normalize_tiktok_url("https://tiktok.com/@creator/video/1234567890?lang=en"),
            "https://www.tiktok.com/@creator/video/1234567890?lang=en",
        )
        self.assertEqual(detect_platform("https://example.com/?url=https://vm.tiktok.com/ZS12345/"), "Unknown")
