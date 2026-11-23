import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from backend.document_extractor.ocr_llm import DEEPSEEK_OCR_API_URL, OCRLLM


class OCRLLMTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.image = Path(directory.name) / "image.png"
        self.image.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.requests = []
        self.status = 200
        self.body = {"pages": [{"text": "Nội dung ảnh", "finish_reason": "stop"}]}

        # Keep these HTTP unit tests independent of executor thread shutdown.
        file_patcher = patch(
            "backend.document_extractor.ocr_llm.asyncio.to_thread",
            new=AsyncMock(side_effect=lambda read: read()),
        )
        file_patcher.start()
        self.addCleanup(file_patcher.stop)

        def respond(request):
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body)

        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        patcher = patch(
            "backend.document_extractor.ocr_llm.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ocr = OCRLLM(api_key="test-key")

    async def test_upload_image_and_extract_text(self):
        self.assertEqual(await self.ocr.extract(self.image), "Nội dung ảnh")
        request = self.requests[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(str(request.url), DEEPSEEK_OCR_API_URL)
        self.assertEqual(request.headers["Authorization"], "Bearer test-key")
        self.assertIn("multipart/form-data", request.headers["Content-Type"])
        self.assertIn(b'name="purpose"\r\n\r\ntext_recognition', request.content)
        self.assertIn(b'filename="image.png"', request.content)
        self.assertIn(b"Content-Type: image/png", request.content)
        self.assertIn(self.image.read_bytes(), request.content)

    async def test_http_error(self):
        self.status = 401
        self.body = {"error": {"message": "Unauthorized"}}
        with self.assertRaises(httpx.HTTPStatusError):
            await self.ocr.extract(self.image)

    async def test_recognition_error_with_http_200(self):
        self.body = {"error": {"message": "OCR did not finish in time"}}
        with self.assertRaisesRegex(RuntimeError, "OCR did not finish in time"):
            await self.ocr.extract(self.image)

    async def test_incomplete_recognition(self):
        self.body["pages"][0]["finish_reason"] = "length"
        with self.assertRaisesRegex(RuntimeError, "incomplete text"):
            await self.ocr.extract(self.image)

    async def test_missing_image_does_not_send_request(self):
        with self.assertRaises(FileNotFoundError):
            await self.ocr.extract(self.image.parent / "missing.png")
        self.assertEqual(self.requests, [])
