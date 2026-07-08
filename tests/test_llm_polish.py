import os
import unittest
from unittest import mock

import requests

from scripts.llm_polish import call_openai_compatible


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class LlmPolishClientTest(unittest.TestCase):
    def base_config(self):
        return {
            "base_url_env": "NEWAPI_BASE_URL",
            "api_key_env": "NEWAPI_API_KEY",
            "model_env": "RADAR_LLM_MODEL",
            "model": "aly-qwen3.7-max",
            "timeout_seconds": 10,
        }

    def test_missing_api_key_returns_error_without_call(self):
        with mock.patch.dict(os.environ, {"NEWAPI_BASE_URL": "https://newapi.example/v1"}, clear=True):
            with mock.patch("scripts.llm_polish.requests.post") as post:
                result = call_openai_compatible([{"role": "user", "content": "hello"}], self.base_config())

        self.assertEqual(result, {"content": None, "error": "missing_api_key"})
        post.assert_not_called()

    def test_base_url_trailing_slash_is_handled(self):
        env = {
            "NEWAPI_BASE_URL": "https://newapi.example/v1/",
            "NEWAPI_API_KEY": "test-token",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch(
                "scripts.llm_polish.requests.post",
                return_value=FakeResponse({"choices": [{"message": {"content": "polished"}}]}),
            ) as post:
                result = call_openai_compatible([{"role": "user", "content": "hello"}], self.base_config())

        self.assertEqual(result, {"content": "polished", "error": None})
        self.assertEqual(post.call_args.args[0], "https://newapi.example/v1/chat/completions")

    def test_model_env_overrides_config_model(self):
        env = {
            "NEWAPI_BASE_URL": "https://newapi.example/v1",
            "NEWAPI_API_KEY": "test-token",
            "RADAR_LLM_MODEL": "deepseek-v4-pro",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch(
                "scripts.llm_polish.requests.post",
                return_value=FakeResponse({"choices": [{"message": {"content": "polished"}}]}),
            ) as post:
                call_openai_compatible([{"role": "user", "content": "hello"}], self.base_config())

        self.assertEqual(post.call_args.kwargs["json"]["model"], "deepseek-v4-pro")

    def test_timeout_and_invalid_response_return_errors(self):
        env = {
            "NEWAPI_BASE_URL": "https://newapi.example/v1",
            "NEWAPI_API_KEY": "test-token",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("scripts.llm_polish.requests.post", side_effect=requests.exceptions.Timeout):
                timeout_result = call_openai_compatible([{"role": "user", "content": "hello"}], self.base_config())
            with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse({"bad": []})):
                invalid_result = call_openai_compatible([{"role": "user", "content": "hello"}], self.base_config())

        self.assertEqual(timeout_result["error"], "timeout")
        self.assertEqual(invalid_result["error"], "invalid_response")

    def test_http_error_does_not_include_response_body(self):
        env = {
            "NEWAPI_BASE_URL": "https://newapi.example/v1",
            "NEWAPI_API_KEY": "test-token",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("scripts.llm_polish.requests.post", return_value=FakeResponse({"secret": "body"}, status_code=401)):
                result = call_openai_compatible([{"role": "user", "content": "hello"}], self.base_config())

        self.assertEqual(result, {"content": None, "error": "http_401"})


if __name__ == "__main__":
    unittest.main()
