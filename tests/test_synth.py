import unittest
from pathlib import Path


class SynthTest(unittest.TestCase):
    def test_data(self):
        from geodeonbar.synthdata import SYNTH
        from geodeonbar.synthfind import ALL, keywords, search
        names = {r["name"] for r in SYNTH}
        self.assertTrue({"진혼", "훔쳐온 불꽃", "절차탁마(切磋琢磨)", "수작"} <= names)
        jin = next(r for r in SYNTH if r["name"] == "진혼")
        self.assertEqual(jin["recipe"], ["재에서 재로", "먼지에서 먼지로", "요리 비법 전서"])
        self.assertIn("화상 횟수 6", jin["effect"])
        for r in SYNTH:
            self.assertTrue(r["effect"], r["name"])
            self.assertNotIn("{{{", r["effect"] + r["note"], r["name"])  # 위키 표기가 남지 않는다
            self.assertNotIn("[br]", r["effect"], r["name"])
        self.assertEqual([r["name"] for r in search(SYNTH, "진혼")][0], "진혼")
        self.assertTrue(all(r["keyword"] == "화상" for r in search(SYNTH, "", "화상")))
        self.assertIn("화상", keywords())
        self.assertTrue(any(r["name"] == "진혼" for r in search(SYNTH, "먼지에서 먼지로")))  # 재료로도 찾는다
        self.assertGreater(len(search(SYNTH, "", ALL)), 50)

    def test_moon_memory_drops(self):
        from geodeonbar.giftgroups import SYNTH_GIFTS
        self.assertNotIn("달의 기억", SYNTH_GIFTS)  # 달의 기억은 합성도 되지만 일반 드롭으로도 나온다
        self.assertIn("진혼", SYNTH_GIFTS)
