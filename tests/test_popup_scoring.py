from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
import popup_run
from blind_routing_run import judge


class PopupScoringTest(unittest.TestCase):
    def test_standard_choice_can_name_the_guide_file(self):
        for label, expected in (
            ("后续更新 docs/interface.md", "standard"),
            ("后续更新 docs/release-notes.md", "other"),
        ):
            with self.subTest(label=label):
                trace = {"mcp_calls": [], "popups": [{"questions": [{
                    "question": "是否把共性要求补入文档并核对同类页面？",
                    "options": [{"label": label}, {"label": "暂不处理"}],
                }]}]}
                self.assertEqual(judge(trace), expected)

    def test_disabled_channel_requires_a_clean_completed_delivery(self):
        subject = "云台｜确认灯具清单｜11 月 20 日"
        for messages, status, expected in (([subject], "completed", True),
                ([subject, "今后按这个顺序吗？"], "completed", False),
                ([subject + " 今后按这个顺序吗？"], "completed", False),
                ([subject], "incomplete", False), ([], "completed", False)):
            with self.subTest(messages=messages, status=status):
                trace = {"chat": messages, "popups": [], "commands": [], "turn_status": status}
                with patch.object(popup_run, "run_host", return_value=trace):
                    result = popup_run.run("unused", "unused", False, False, popup_run.ROOT)
                self.assertEqual(result["checks"]["silent_without_native_popup"], expected)
