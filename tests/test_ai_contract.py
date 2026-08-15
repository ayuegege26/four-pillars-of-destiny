from __future__ import annotations

import unittest
import os
from unittest.mock import patch

from api.ai import (
    DEEPSEEK_MODEL,
    GUEST_MAX_TOKENS,
    REGISTERED_MAX_TOKENS,
    build_analysis_request,
    parse_analysis_json,
    tier_limit,
    stream_deepseek,
)


class AIContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.chart = {"pillars": [{"name": "年柱", "value": "甲戌"}], "day_master": {"stem": "甲"}}
        self.schools = [
            {"id": "zi_ping", "name": "子平", "description": "日主与月令", "focus": [], "cautions": [], "domain": "bazi", "status": "curated", "default_weight": 0.7},
            {"id": "diao_hou", "name": "调候", "description": "节气与季节", "focus": [], "cautions": [], "domain": "bazi", "status": "curated", "default_weight": 0.3},
            {"id": "feng_shui_placeholder", "name": "风水", "description": "空间资料", "focus": [], "cautions": [], "domain": "fengshui", "status": "planned", "default_weight": 0.0},
        ]

    def test_account_tiers_have_requested_limits(self) -> None:
        self.assertEqual(GUEST_MAX_TOKENS, tier_limit(False))
        self.assertEqual(REGISTERED_MAX_TOKENS, tier_limit(True))
        self.assertEqual(2000, GUEST_MAX_TOKENS)
        self.assertEqual(120000, REGISTERED_MAX_TOKENS)

    def test_request_is_direct_chart_analysis_with_json_contract(self) -> None:
        request, contract = build_analysis_request(
            chart=self.chart, question="说明结构", max_tokens=GUEST_MAX_TOKENS, account_tier="guest",
        )
        self.assertEqual(DEEPSEEK_MODEL, request["model"])
        self.assertEqual({"type": "json_object"}, request["response_format"])
        self.assertEqual(2000, request["max_tokens"])
        self.assertEqual(self.chart, __import__("json").loads(request["messages"][1]["content"])["deterministic_chart"])
        context = __import__("json").loads(request["messages"][1]["content"])
        self.assertEqual("not queried", contract["classical_reference_library"])
        self.assertNotIn("research_materials", context)
        self.assertEqual("not queried; use the separate reference panel when the user asks to inspect sources", context["classical_reference_library"])
        self.assertNotIn("requested_school_weights", context)
        self.assertNotIn("school_weights", context)
        self.assertEqual({"type": "disabled"}, request["thinking"])
        self.assertEqual(0.5, request["temperature"])

    def test_registered_analysis_uses_model_thinking_budget(self) -> None:
        request, _ = build_analysis_request(
            chart=self.chart, question="研究", max_tokens=REGISTERED_MAX_TOKENS, account_tier="registered",
        )
        self.assertEqual({"type": "enabled"}, request["thinking"])
        self.assertEqual("high", request["reasoning_effort"])
        self.assertNotIn("temperature", request)

    def test_follow_up_analysis_keeps_previous_answer_as_explicit_context(self) -> None:
        previous = {"overview": "上一轮摘要", "sections": [{"title": "结构", "conclusion": "上一轮结论"}]}
        request, contract = build_analysis_request(
            chart=self.chart, question="请继续解释", max_tokens=GUEST_MAX_TOKENS,
            account_tier="guest", prior_analysis=previous,
        )
        context = __import__("json").loads(request["messages"][1]["content"])
        self.assertEqual(previous, context["previous_analysis"])
        self.assertTrue(contract["follow_up_context"])

    def test_streaming_response_forwards_only_answer_fragments(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def __iter__(self):
                chunks = [
                    {"choices": [{"delta": {"reasoning_content": "internal"}}]},
                    {"choices": [{"delta": {"content": '{"overview":"独立'}}]},
                    {"choices": [{"delta": {"content": '分析"}'}}], "usage": {"total_tokens": 7}},
                ]
                for chunk in chunks:
                    yield f"data: {__import__('json').dumps(chunk, ensure_ascii=False)}\n\n".encode()
                yield b"data: [DONE]\n\n"

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-key"}), patch("api.ai.urlopen", return_value=FakeResponse()) as mocked:
            events = list(stream_deepseek({"model": "test", "messages": [], "response_format": {"type": "json_object"}}))
        self.assertEqual([{"type": "delta", "text": '{"overview":"独立'}, {"type": "delta", "text": '分析"}'}, {"type": "done", "usage": {"total_tokens": 7}}], events)
        request_body = __import__('json').loads(mocked.call_args.args[0].data.decode())
        self.assertTrue(request_body["stream"])

    def test_analysis_json_parser_accepts_provider_markdown_fence(self) -> None:
        self.assertEqual(
            {"overview": "独立分析"},
            parse_analysis_json("```json\n{\"overview\":\"独立分析\"}\n```"),
        )
        self.assertEqual(
            {"overview": "独立分析"},
            parse_analysis_json("以下为结果：\n{\"overview\":\"独立分析\"}"),
        )


if __name__ == "__main__":
    unittest.main()
