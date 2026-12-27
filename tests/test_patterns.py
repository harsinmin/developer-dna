import tempfile
import unittest
from pathlib import Path

from developer_dna.collector import author_id, collect, repository
from developer_dna.patterns import compare, compare_scopes, summarize
from developer_dna.store import Store
from test_dna import ALICE, make_repo, git


def rows(prefix, outcomes):
    return [dict(commit=prefix+str(i), time=i, result=r) for i, r in enumerate(outcomes)]


class PatternTests(unittest.TestCase):
    def test_temporal_and_mixed(self):
        sample = rows("a", ["support"]*5 + ["nonmatch"]*5 + ["mixed"])
        result = summarize(sample)
        self.assertEqual(result["eligible"], 10)
        self.assertEqual(result["trend"]["change"], -1)
        self.assertAlmostEqual(result["wilson95"][0], .2366, places=3)
        self.assertIsNone(summarize([dict(r, time=1) for r in sample])["trend"])

    def test_fork(self):
        a = rows("a", ["support"]*6)
        result = compare_scopes({"a": a, "fork": a}, True)
        self.assertEqual(result["aggregate"]["eligible"], 6)
        self.assertEqual(result["scope"], "insufficient")

    def test_conflict_despite_high_aggregate(self):
        groups = {"a": rows("a", ["support"]*20), "b": rows("b", ["nonmatch"]*5)}
        result = compare_scopes(groups, True)
        self.assertEqual(result["aggregate"]["rate"], .8)
        self.assertEqual(result["scope"], "varies_by_repo")

    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp, Store(Path(tmp)/"memory") as store:
            store.init({author_id(ALICE)})
            paths = []
            for name in ("one", "two"):
                path = make_repo(Path(tmp)/name)
                paths.append(path)
                for i in range(7):
                    with (path/"private.py").open("a") as f:
                        f.write(f"def check{i}(x):\n    if x: raise ValueError()\n" if i < 6 else "def (")
                    git(path, "add", ".")
                    git(path, "commit", "-m", f"fix: {name} {i}")
                _, repo = repository(path)
                store.add(repo, collect(path, repo, store.authors(), "HEAD", set()))
            self.assertEqual(compare(store, paths, True)["patterns"]["validation"]["scope"], "insufficient")
            for obs in store.observations():
                store.annotate(obs.commit, "human_corrected")
            result = compare(store, paths, True)
            self.assertNotIn("private.py", str(result))
            self.assertEqual(result["patterns"]["validation"]["scope"], "personal_candidate")
            self.assertEqual(result["patterns"]["validation"]["aggregate"]["support"], 10)
            self.assertEqual(result["coverage"][repo.id]["incomplete_python"], 1)
            self.assertEqual(compare(store, paths)["patterns"]["validation"]["scope"], "cross_repo_observation")
