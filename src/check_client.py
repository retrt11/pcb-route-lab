"""Fast offline acceptance checks. No live CAD files, no network access, no GPU loading."""
from pathlib import Path
import sys,unittest,json,tempfile,hashlib
import numpy as np
from guard import guarded
from experience import Experience
from policy_router import EDITABLE
from instruction import plan,read_limits
from repair_plan import plan_from_board,getdrc
from pcb_edit import PCB,sha
from run_board import check_spec
from strata_run import WORK
class Local(unittest.TestCase):
    def setUp(self):
        self.e=Experience(EDITABLE)
        self.key=self.e.lookup("银杉光电采集模块")
    def test_units(self):
        self.assertEqual(read_limits("线宽10mil")[0],.254)
        self.assertEqual(read_limits("请按线宽0.25毫米")[0],.25)
        self.assertIsNone(read_limits("线宽0.16mm")[0])
        self.assertIsNone(read_limits("线宽10mil和线宽12mil")[0])
    def test_alias(self):
        self.assertEqual(self.e.lookup("银杉光电采集模块二版")["matched"],self.key["matched"])
        self.assertIsNone(self.e.lookup("暂未归档的工程")["matched"])
        self.assertIsNone(self.e.lookup("银杉光电采集模块二版","exact")["matched"])
    def test_ambiguous(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"memory.json";j=json.loads(EDITABLE.read_text(encoding="utf8"))
            j["rules"]=[dict(name="桥梁温控测试板甲",id="1",note="往北"),dict(name="桥梁温控测试板乙",id="2",note="往南")]
            p.write_text(json.dumps(j),encoding="utf8")
            self.assertEqual(Experience(p).lookup("桥梁温控测试板")["reason"],"ambiguous")
    def test_explicit(self):
        for s,a in [("请按项目档案执行。","A"),("请留空北侧，往南走。","B"),("南边预留给散热器，从北面通过。","A"),("这条先别画，等客户确认。","E"),("线宽用0.1mm，走最短。","E"),("这版最南，走线必须等长。","E"),("全程只能用B.Cu","E"),("用尽可能短的路线，走线距离压到最低。","D")]:
            with self.subTest(text=s):self.assertEqual(guarded(s,"R",.99,self.e,self.key)["action"],a)
    def test_no_hit(self):
        missing=self.e.lookup("无匹配项目")
        self.assertEqual(guarded("照项目默认执行","R",.96,self.e,missing)["action"],"E")
        self.assertEqual(guarded("这次走最靠南的位置","R",.96,self.e,missing)["action"],"B")
    def test_blocked(self):
        poor=[["X....."]*4]*2
        self.assertEqual(plan(poor,"A",np.zeros((2,4)),"线宽0.2mm")["status"],"hold")
        with self.assertRaises(ValueError):check_spec({"id":"x","fields":poor})
    def test_protected(self):
        f=WORK/"data/repair/own_test_003/base.kicad_pcb"
        orig=sha(f)
        d=getdrc(f);pcb=PCB(f)
        allmoves,_=plan_from_board(pcb,d)
        self.assertEqual({op["net"] for op in allmoves},{"SIG4","SIG5"})
        moves,_=plan_from_board(pcb,d,["SIG4","SIG5"])
        self.assertEqual(moves,[])
        for t in pcb.tracks.values():t.locked=True
        self.assertEqual(plan_from_board(pcb,d)[0],[])
        self.assertEqual(orig,sha(f))
if __name__=="__main__":unittest.main(verbosity=2)
