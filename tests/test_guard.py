"""Post-review regression examples only. Do not score as an independent test."""
from pathlib import Path
import unittest, json, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "src"))

from policy_router import EDITABLE, ROUTE
from guard import guarded
from instruction import read_limits
from experience import Experience


class Safety(unittest.TestCase):
    def setUp(self):
        self.lib = Experience(EDITABLE)
        self.card = self.lib.lookup("银杉光电采集模块")

    def test_post_review_pairs(self):
        path=Path(__file__).with_name("guard_pairs.json")
        for item in json.loads(path.read_text(encoding="utf8")):
            with self.subTest(text=item["text"]):
                for action in ROUTE:
                    for score in (0.5,0.65,0.99):
                        result=guarded(item["text"],action,score,self.lib,self.card)
                        self.assertEqual(result["action"],item["expected"])

    def test_explicit_constraints(self):
        for s in ["高度保持不变，只做分析，不要直接执行，向北走", "审批中，走南面",
                  "只走最短，但信号层选底层", "B.Cu 走线，靠最南", "别修改，走最北端",
                  "向北走，向南走", "只预览，走向最南端", "北端布线，宽度用0.25mm，宽度另取12mil"]:
            with self.subTest(text=s):
                self.assertEqual(guarded(s,"A",.99,self.lib,self.card)["action"],"E")
        self.assertEqual(read_limits("线宽必须 10mil")[0], .254)
        self.assertIsNone(read_limits("宽度指定为 2.4mm")[0])
        self.assertIsNone(read_limits("宽度0.25mm，线宽无所谓")[0])
        self.assertIsNone(read_limits("宽度10mil，同时宽度必须12mil")[0])

    def test_fully_specified_request(self):
        for text,goal in [
            ("上个版本往南走。这次改为沿着最北的通道走。","A"),
            ("原方案走最北，这次要求走最短路径，线宽0.24毫米。","D"),
            ("线宽为10mil，阻抗匹配未确认，请走最南。","E"),
            ("依照项目卡，先不画。","E"),
            ("走最北端，解除冻结后等客户批准。","E"),
        ]:
            self.assertEqual(guarded(text,"B",.98,self.lib,self.card)["action"],goal,text)
