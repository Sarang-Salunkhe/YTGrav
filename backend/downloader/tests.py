from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .views import _get_search_query


class SearchVideosTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("downloader.views.yt_dlp.YoutubeDL")
    def test_search_accepts_form_data_and_skips_invalid_entries(self, youtube_dl):
        youtube_dl.return_value.__enter__.return_value.extract_info.return_value = {
            "entries": [
                {
                    "id": "video-id",
                    "title": "Lofi mix",
                    "thumbnails": [{"url": "https://example.test/thumb.jpg"}],
                    "duration": 120,
                    "channel": "Example channel",
                },
                None,
                {"title": "Unavailable video"},
            ]
        }

        response = self.client.post(
            "/api/search/",
            {"query": "lofi hip hop"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [{
            "title": "Lofi mix",
            "url": "https://www.youtube.com/watch?v=video-id",
            "thumbnail": "https://example.test/thumb.jpg",
            "duration": 120,
            "uploader": "Example channel",
        }])
        youtube_dl.return_value.__enter__.return_value.extract_info.assert_called_once_with(
            "ytsearch10:lofi hip hop",
            download=False,
        )

    @patch("downloader.views.yt_dlp.YoutubeDL")
    def test_search_accepts_json_query_alias(self, youtube_dl):
        youtube_dl.return_value.__enter__.return_value.extract_info.return_value = {
            "entries": []
        }

        response = self.client.post(
            "/api/search/",
            {"q": "ambient"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])
        youtube_dl.return_value.__enter__.return_value.extract_info.assert_called_once_with(
            "ytsearch10:ambient",
            download=False,
        )

    @patch("downloader.views.yt_dlp.YoutubeDL")
    def test_search_accepts_query_string(self, youtube_dl):
        youtube_dl.return_value.__enter__.return_value.extract_info.return_value = {
            "entries": []
        }

        response = self.client.get(
            "/api/search/",
            {"query": "lofi hip hop"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])
        youtube_dl.return_value.__enter__.return_value.extract_info.assert_called_once_with(
            "ytsearch10:lofi hip hop",
            download=False,
        )

    def test_search_rejects_blank_query(self):
        response = self.client.post("/api/search/", {"query": "   "})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "No search query provided")

    def test_search_falls_back_to_raw_form_body_when_parsed_data_is_empty(self):
        request = SimpleNamespace(
            body=b"query=lofi+hip+hop",
            data={},
            query_params={},
        )

        self.assertEqual(_get_search_query(request), "lofi hip hop")


class DownloadMp3Tests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("downloader.views.yt_dlp.YoutubeDL")
    def test_download_returns_extracted_mp3(self, youtube_dl):
        ydl = youtube_dl.return_value.__enter__.return_value

        def create_mp3(urls):
            self.assertEqual(urls, ["https://www.youtube.com/watch?v=video-id"])
            output_template = youtube_dl.call_args.args[0]["outtmpl"]
            mp3_path = Path(
                output_template.replace("%(title)s.%(ext)s", "sample.mp3")
            )
            mp3_path.write_bytes(b"mp3-data")

        ydl.download.side_effect = create_mp3

        response = self.client.post(
            "/api/download/mp3/",
            {"url": "https://www.youtube.com/watch?v=video-id"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "audio/mpeg")
        self.assertEqual(response["X-Filename"], "sample.mp3")
        self.assertEqual(b"".join(response.streaming_content), b"mp3-data")
        self.assertEqual(
            youtube_dl.call_args.args[0]["postprocessors"][0]["preferredcodec"],
            "mp3",
        )
        response.close()
