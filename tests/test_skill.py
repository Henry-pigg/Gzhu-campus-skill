"""离线回归：python -B -m unittest discover -s tests -v"""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import contribute
import courses
import search


def cli(script, *args):
    return subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / script), *args],
                          capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=10)


class PlanTests(unittest.TestCase):
    def query(self, major, *args, cohort="2026", status=0):
        result = cli("courses.py", "--major", major, "--cohort", cohort, *args)
        self.assertEqual(result.returncode, status, result.stderr)
        return json.loads(result.stdout)

    def test_same_code_different_requirements(self):
        smart = self.query("智能制造工程", "--course", "普通化学", "--year", "1", "--semester", "2")
        row, = smart["courses"]
        self.assertEqual((row["code"], row["credits"], row["category"], row["group"]),
                         ("210500702", 2, "专业选修", "基础综合类"))
        self.assertTrue(row["evidence"].endswith("#L6290-L6298"))
        self.assertEqual(smart["elective_min_credits"], 20)
        mech = self.query("机械设计制造及其自动化", "--course", row["code"])
        other, = mech["courses"]
        self.assertEqual((other["category"], other["suggested_year"], other["suggested_semester"]),
                         ("学科基础", 1, 1))
        self.assertTrue(other["evidence"].endswith("#L600-L608"))

    def test_gaps_are_not_negative_answers(self):
        self.assertEqual(self.query("智能制造工程", cohort="2025", status=2)["status"], "not_indexed")
        self.assertEqual(self.query("其他专业", status=2)["status"], "not_indexed")
        self.assertEqual(self.query("机器人工程", "--course", "普通化学", status=1)["status"], "no_hit")
        self.assertNotEqual(cli("courses.py", "--cohort", "2026", "--course", "普通化学").returncode, 0)

    def test_complete_index_and_source_anchors(self):
        src = (ROOT / courses.SOURCE).read_text(encoding="utf-8")
        lines = [""] + src.splitlines()
        total = 0
        for major, count in courses.COUNTS.items():
            meta, rows = courses.parse_plan(src, major)
            self.assertEqual(len(rows), count)
            self.assertEqual(meta["major"], major)
            for row in rows:
                a, b = map(int, row["evidence"].split("#L")[1].split("-L"))
                self.assertTrue(lines[a].startswith(row["code"]))
                self.assertEqual(lines[b], row["assessment"])
                self.assertEqual(int(lines[b - 1]), row["suggested_semester"])
                self.assertEqual(int(lines[b - 2]), row["suggested_year"])
            total += count
        self.assertEqual(total, 488)

    def test_missing_label_and_wrapped_title(self):
        plan = self.query("电气工程及其自动化")
        rows = {r["name"]: r for r in plan["courses"]}
        self.assertIsNone(rows["DSP原理与应用"]["group"])
        self.assertEqual(rows["单片微机原理与接口技术"]["credits"], 3.5)

    def test_changed_table_fails_closed(self):
        src = (ROOT / courses.SOURCE).read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            courses.parse_plan(src.replace("210500702", ""), "智能制造工程")


class ToolsTests(unittest.TestCase):
    def test_navigation_only(self):
        for page in ("home", "score", "timetable"):
            result = cli("portal.py", "--page", page)
            self.assertEqual(result.returncode, 0)
            self.assertIn("自行登录", result.stdout)
        result = cli("portal.py", "--page", "invalid-private-value")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("invalid-private-value", result.stdout + result.stderr)

    def test_search_cap_and_partial_failure(self):
        buf = io.StringIO()
        with patch.object(sys, "argv", ["search", ".", "样例", "--max", "1"]), \
                patch.object(search, "collect_files", return_value=["a.md", "b.md", "c.md"]), \
                patch.object(search, "read_lines", side_effect=[["样例"], ["样例"], OSError()]), \
                contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            self.assertEqual(search.main(), 2)
        self.assertIn("共 2 处命中 / 2 个文件", buf.getvalue())
        self.assertIn("结果不完整", buf.getvalue())


class ContributionTests(unittest.TestCase):
    field = {"topic": "食堂", "content": "示例", "source": "个人体验"}
    table = {"topic": "示例评价", "course": "课程甲", "attendance": "示例", "source": "个人体验"}

    def test_preview_cli(self):
        for data, marker in [(self.field, "经验内容"), (self.table, contribute.COURSE_SECTION)]:
            result = cli("contribute.py", "--json", json.dumps(data, ensure_ascii=True))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(marker, result.stdout)
            self.assertIn("[dry-run]", result.stdout)

    def test_domain_and_candidate(self):
        for source in ["https://gzhu.edu.cn/", "HTTPS://JWXT.GZHU.EDU.CN.:443/"]:
            self.assertTrue(contribute.is_official_source(source))
        for source in ["学生反馈", "https://example.org/"]:
            self.assertFalse(contribute.is_official_source(source))
        data = {**self.field, "source": "https://www.gzhu.edu.cn/"}
        self.assertEqual(contribute.resolve_layer(contribute.validate(data))["_layer"], "B")
        result = cli("contribute.py", "--json", json.dumps(dict(data, layer="A")))
        self.assertIn("官方来源候选", result.stdout)
        self.assertNotIn("官方已查证", result.stdout)

    def run_mock(self, data, *flags, answer="n", drift=False, body=None):
        out = io.StringIO()
        fake = "## 1. 食堂推荐\n\n公开样例\n"
        content = {"type": "file", "encoding": "base64",
                   "content": base64.b64encode(fake.encode()).decode()}
        sha = "a" * 40
        responses = [{"object": {"sha": sha}}, content, {"object": {"sha": "b" * 40 if drift else sha}},
                     {"login": "sample"}, {"permissions": {"push": True}},
                     {"tree": {"sha": "tree"}}, {"sha": "blob"}, {"sha": "tree2"},
                     {"sha": "commit"}, {}, {"html_url": "mock"}]
        argv = ["contribute", "--json", json.dumps(data), *flags]
        rc = 0
        with patch.object(sys, "argv", argv), patch("builtins.input", return_value=answer), \
                patch.object(contribute, "api", side_effect=responses) as api, \
                patch.object(contribute, "gh_token", return_value="test") as token, \
                patch.object(contribute, "build_pr_body", return_value=body) if body else contextlib.nullcontext(), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                contribute.main()
            except SystemExit as exc:
                rc = exc.code
        return rc, out.getvalue(), token.call_count, api.call_args_list

    def test_default_never_authenticates(self):
        rc, _, auth, calls = self.run_mock(self.field, answer="y")
        self.assertEqual((rc, auth, calls), (0, 0, []))

    def test_sensitive_fields_blocked_before_auth(self):
        address = "test@example.org"
        for data in [dict(self.field, content=address), dict(self.table, topic=address),
                     dict(self.table, source="https://example.org/" + address.replace("@", "%40")),
                     dict(self.table, teacher=address), dict(self.field, author=address)]:
            rc, out, auth, calls = self.run_mock(data, "--publish", answer="y")
            self.assertEqual((rc, auth, calls), (3, 0, []))
            self.assertNotIn(address, out)
        rc, out, auth, calls = self.run_mock(self.field, "--publish", body=address)
        self.assertEqual((rc, auth, calls), (3, 0, []))
        self.assertNotIn(address, out)

    def test_cancel_or_drift_never_writes(self):
        for answer, drift, expected in [("n", False, 0), ("y", True, 4)]:
            rc, _, _, calls = self.run_mock(self.field, "--publish", answer=answer, drift=drift)
            self.assertEqual(rc, expected)
            self.assertTrue(calls)
            self.assertTrue(all(call[0][1] == "GET" for call in calls))

    def test_mock_pr_uses_preview_base(self):
        rc, out, _, calls = self.run_mock(self.field, "--publish", answer="y")
        self.assertEqual(rc, 0, out)
        self.assertTrue(calls[1][0][2].endswith("?ref=" + "a" * 40))
        self.assertEqual(calls[8][0][3]["parents"], ["a" * 40])
        self.assertIn("公开样例", calls[6][0][3]["content"])
        self.assertIn("经验内容", calls[6][0][3]["content"])
        self.assertTrue(calls[9][0][3]["ref"].startswith("refs/heads/contribute/"))
        self.assertTrue(calls[-1][0][2].endswith("/pulls"))


if __name__ == "__main__":
    unittest.main()
