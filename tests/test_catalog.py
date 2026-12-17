"""在离线环境检查来源分层、日期和检索入口，不请求校方或贴吧。"""
from datetime import date
from pathlib import Path
import re
import unittest

REFS = Path(__file__).resolve().parents[1] / "references"


class SourceIndexTests(unittest.TestCase):
    def rows(self, filename, width):
        lines = (REFS / filename).read_text(encoding="utf-8").splitlines()
        seen = set()
        for line in lines:
            if not line.startswith("| ["):
                continue
            fields = [field.strip() for field in line.strip("|").split("|")]
            self.assertEqual(len(fields), width, line)
            self.assertTrue(all(fields), line)
            link = re.fullmatch(r"\[[^]]+\]\(([^)]+)\)", fields[0])
            self.assertIsNotNone(link, line)
            url = link.group(1)
            self.assertNotIn(url, seen)
            seen.add(url)
            yield url, *fields[1:]
        self.assertTrue(seen, filename)

    def test_official_entries(self):
        for url, _, published, kind, _ in self.rows("official_catalog.md", 5):
            self.assertRegex(url, r"^https://(?:[a-z0-9-]+\.)*gzhu\.edu\.cn/[^\s?#]*$")
            self.assertIn(kind, {"制度", "表格", "指引", "导航", "历史", "限定", "报道"})
            if published != "—":
                self.assertRegex(published, r"^\d{4}-\d{2}(-\d{2})?$")
                date.fromisoformat(published + "-01" if len(published) == 7 else published)

    def test_student_entries(self):
        for url, published, _, limit in self.rows("student_sources.md", 4):
            self.assertRegex(url, r"^https://tieba\.baidu\.com/p/\d+$")
            date.fromisoformat(published)
            self.assertIn("](", limit, "学生经验需附核对入口：" + url)

    def test_local_links(self):
        for name in ("student_sources.md", "official_catalog.md"):
            text = (REFS / name).read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if target.startswith("https://"):
                    continue
                filename, _, anchor = target.partition("#")
                dest = REFS / (filename or name)
                self.assertTrue(dest.is_file(), target)
                if anchor:
                    headings = re.findall(r"^#+ (.+)$", dest.read_text(encoding="utf-8"), re.M)
                    self.assertIn(anchor, [s.lower().replace(" ", "-") for s in headings])
