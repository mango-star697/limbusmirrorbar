import tempfile
import unittest
from pathlib import Path

from geodeonbar import formationcode as F
from geodeonbar.decks import DeckError, DeckStore

C1 = "H4sIAAAAAAAACg3KMQ6AIAxA0Ss5uDL8VgnFGNI4cYJiHBy5vr75bXNjWNDQIjpZxX2vKMT0hwPNcgeB9cvQYMzoVK6SxVmw8zDk3/HCH3YdwYP3VoGUPvowlaNgAAAA"
C2 = "H4sIAAAAAAAACg3KsQqAMAwA0S9zuKaNpuJQRMRROqTg4Fg/3974uKR49wMpsmhwrNs1Z8Ip/lGJVTS0zo3V2Yj7uMuFIklD4cG21RBwRmuSFJuzUV7LA6bpB584Un1gAAAA"
C3 = "H4sIAAAAAAAACg2MsQmAAAzAnnJwcUhrlQqCxckLWnBw1PNtxhCiQTYc6CyS7HgAmloZNyu6WL0MEn461vUbF4GaVDCK79Ya6vNkaz1XihGPL72Zph9/FLNSYAAAAA=="


class FormationTest(unittest.TestCase):
    def test_roundtrip_exact(self):
        for c in (C1, C3):
            self.assertEqual(F.encode(F.decode(c)), c)

    def test_sample2(self):
        self.assertEqual(F.encode(F.decode(C2)), C2)
        self.assertEqual(F.names(F.decode(C2))[0], "LCE E.G.O:: 차원찢개")

    def test_names(self):
        n = F.names(F.decode(C1))
        self.assertEqual(n[0], "거미집 검지 아비")
        self.assertEqual(n[11], "에드가 가문 승계자")
        n3 = F.names(F.decode(C3))
        self.assertEqual(n3[7], "오트쿠튀르:: 르루주 부티크")
        self.assertEqual(n3[11], "오트쿠튀르:: 르루주 B2F 타래동지")

    def test_ids_and_egos(self):
        f = F.decode(C1)
        self.assertEqual(F.identity_id(0, f.slots[0].identity), 10115)
        self.assertEqual(f.slots[0].egos, [6, 2, 9, 8, 0])

    def test_bad(self):
        for bad in ("", "hello", C1[:60], C1 + "x"):
            with self.assertRaises(F.FormationError):
                F.decode(bad)

    def test_from_names(self):
        f = F.from_names(F.names(F.decode(C3)))
        self.assertEqual([s.identity for s in f.slots], [s.identity for s in F.decode(C3).slots])
        self.assertIsNone(F.from_names(["x"] * 12))

    def test_store(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "decks.json"
            s = DeckStore(p)
            s.add("a")
            s.set_formation(0, " " + C3[:50] + "\n" + C3[50:] + " ")
            self.assertEqual(s.decks[0].formation, C3)
            s.duplicate(0)
            self.assertEqual(DeckStore(p).decks[1].formation, C3)
            with self.assertRaises(DeckError):
                s.set_formation(0, "엉뚱한 글자")
            s.clear_formation(0)
            self.assertEqual(DeckStore(p).decks[0].formation, "")


if __name__ == "__main__":
    unittest.main()


C4 = "H4sIAAAAAAAACg3MMQqEMBBA0SvJgmWK7ySaEVJMYZETTGRht7CI3t78+vHjDx9RDsmLdD5dbcvIjHf7YkXWdDqTad2UeNG6V0qVHIe+0ZKUdOJNx+QvSZrzYNV2IIQXjjRqkmAAAAA="


class Sample4Test(unittest.TestCase):
    def test_black_cloud(self):
        f = F.decode(C4)
        self.assertEqual(F.encode(f), C4)
        n = F.names(f)
        self.assertEqual(n[4], "흑수 - 사 필두")
        self.assertEqual(n[9], "취수야객")
        self.assertFalse(any(x.startswith("인격 #") for x in n))
        self.assertEqual(sorted(s.kind for s in f.slots), list(range(1, 13)))  # 칸 종류 = 출전 순서


C5 = "H4sIAAAAAAAACg3JIRKDQBAF0QPFxkQgeofZqomBDwqbiFkKgYTjsy1f24+8I5nDarGLT8bmXzxojYPp33lP3ou0BiZ2aUOHeWkqdYkT8JHsMcncWvJKnVH7GIYHtuqT1mAAAAA="


class Sample5Test(unittest.TestCase):
    def test_renoir(self):
        f = F.decode(C5)
        self.assertEqual(F.encode(f), C5)
        n = F.names(f)
        self.assertEqual(n[2], "오트쿠튀르:: 르누아르 브랜드 매니저")
        self.assertEqual(n[3], "오트쿠튀르:: 르누아르 신발관")
        self.assertEqual(n[8], "오트쿠튀르:: 수선실")
        self.assertFalse(any(x.startswith("인격 #") for x in n))
        self.assertEqual(F.from_names(n).slots[8].identity, 17)


C6 = "H4sIAAAAAAAACnMNdEx3BAJvR2c3J6d0RwtHTxDX1REi7AYUdnZ2dHKFCDtCVXs4Onu4OQWChPP9PeHCgY7OYFWhUNWOtrYA9efzB2AAAAA="


class Sample6Test(unittest.TestCase):
    def test_renoir_more(self):
        f = F.decode(C6)
        self.assertEqual(F.encode(f), C6)
        n = F.names(f)
        self.assertEqual(n[0], "오트쿠튀르:: 르누아르 B3F 건조장")
        self.assertEqual(n[5], "오트쿠튀르:: 르누아르 3F 방송실")
        self.assertEqual(n[10], "쐐기 사무소 대표")
        self.assertEqual(n[6], "LCB 수감자")
        self.assertFalse(any(x.startswith("인격 #") for x in n))
