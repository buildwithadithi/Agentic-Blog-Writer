import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from blog_writer.integrations.wordpress_mcp import WordPressMCPClient


class WordPressPublishingClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_publish_post_uses_existing_update_ability_and_post_id(self):
        response = SimpleNamespace(
            is_error=False,
            structuredContent={
                "data": {
                    "id": 871,
                    "title": "Approved article",
                    "status": "publish",
                    "link": "https://example.test/article/",
                }
            },
            structured_content=None,
            content=[],
        )
        session = SimpleNamespace(call_tool=AsyncMock(return_value=response))
        client = WordPressMCPClient()
        client.session = session

        with patch.object(client, "_print_post"):
            result = await client.publish_post(871, confirmed=True)

        self.assertEqual(result["id"], 871)
        self.assertEqual(result["status"], "publish")
        session.call_tool.assert_awaited_once()
        tool_name, = session.call_tool.await_args.args
        arguments = session.call_tool.await_args.kwargs["arguments"]
        self.assertEqual(tool_name, "execute")
        self.assertEqual(arguments["name"], "wpcom-mcp/posts-update")
        self.assertEqual(arguments["input"]["id"], 871)
        self.assertEqual(arguments["input"]["status"], "publish")
        self.assertEqual(
            arguments["input"]["meta"],
            {"_jetpack_dont_email_post_to_subs": True},
        )
        self.assertTrue(arguments["user_confirmed"])
        self.assertIn("Publish WordPress post ID 871", arguments["summary"])

    async def test_publish_post_requires_explicit_confirmation(self):
        client = WordPressMCPClient()

        with self.assertRaisesRegex(ValueError, "Explicit confirmation"):
            await client.publish_post(871)

    async def test_get_post_reads_status_for_existing_post_id(self):
        response = SimpleNamespace(
            is_error=False,
            structuredContent={
                "data": {
                    "id": 871,
                    "title": "Approved article",
                    "status": "draft",
                    "link": "https://example.test/?p=871&preview=true",
                }
            },
            structured_content=None,
            content=[],
        )
        session = SimpleNamespace(call_tool=AsyncMock(return_value=response))
        client = WordPressMCPClient()
        client.session = session

        with patch.object(client, "_print_post"):
            post = await client.get_post(871)

        self.assertEqual(post["status"], "draft")
        arguments = session.call_tool.await_args.kwargs["arguments"]
        self.assertEqual(arguments["name"], "wpcom-mcp/posts-get")
        self.assertEqual(arguments["input"]["id"], 871)
        self.assertIn("status", arguments["input"]["include_fields"])


if __name__ == "__main__":
    unittest.main()
