import json
import unittest
from dataclasses import asdict
from unittest.mock import patch

import httpx

from backend.DataContract.data_contracts import RealEstateDocumentAnalysis
from backend.document_extractor.summarize import DEEPSEEK_API_URL, RealEstateSummarizer


class RealEstateSummarizerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.expected = asdict(RealEstateDocumentAnalysis(document_type="other"))
        self.body = {
            "choices": [{
                "finish_reason": "stop",
                "message": {"content": json.dumps(self.expected)},
            }]
        }
        self.status = 200
        self.requests = []

        def respond(request):
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body)

        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        patcher = patch(
            "backend.document_extractor.summarize.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.summarizer = RealEstateSummarizer(api_key="test-key")

    async def test_send_prompt_and_return_parsed_json(self):
        text = "Lô đất 100 m², giá 2 tỷ đồng."
        self.assertEqual(await self.summarizer.summarize_real_estate(text), self.expected)
        request = self.requests[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(str(request.url), DEEPSEEK_API_URL)
        self.assertEqual(request.headers["Authorization"], "Bearer test-key")
        payload = json.loads(request.content)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["messages"], [
            {"role": "system", "content": self.summarizer.prompt},
            {"role": "user", "content": text},
        ])

    async def test_http_error(self):
        self.status = 401
        self.body = {"error": {"message": "Unauthorized"}}
        with self.assertRaises(httpx.HTTPStatusError):
            await self.summarizer.summarize_real_estate("Lô đất")

    async def test_truncated_response(self):
        self.body["choices"][0]["finish_reason"] = "length"
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            await self.summarizer.summarize_real_estate("Lô đất")

    async def test_invalid_json(self):
        self.body["choices"][0]["message"]["content"] = ""
        with self.assertRaises(json.JSONDecodeError):
            await self.summarizer.summarize_real_estate("Lô đất")

    async def test_non_object_json(self):
        self.body["choices"][0]["message"]["content"] = "[]"
        with self.assertRaisesRegex(ValueError, "JSON object"):
            await self.summarizer.summarize_real_estate("Lô đất")
