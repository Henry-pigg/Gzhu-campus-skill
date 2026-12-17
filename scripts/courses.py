#!/usr/bin/env python3
"""从机械与电气工程学院 2026 级培养方案附表四按专业提取课程，原文是唯一数据源。"""
import argparse
import json
import re
import sys
from pathlib import Path

SOURCE = "references/academics.md"
COHORT = 2026
# 本版附表的记录数；换版需人工核对，不接受静默丢行。
COUNTS = {
    "机械设计制造及其自动化": 97,
    "电气工程及其自动化": 107,
    "机器人工程": 92,
    "智能制造工程": 101,
    "低空技术与工程": 91,
}
CATEGORIES = {
    "公共必修": "公共必修", "学科基础": "学科基础", "专业必修": "专业必修",
    "专业选修": "专业选修", "集中性实": "集中性实践教学环节",
}
EXAMS = {"考试", "考查"}


def cite(start, end):
    return f"{SOURCE}#L{start}-L{end}"


def parse_plan(text, major):
    lines = [""] + [line.strip() for line in text.splitlines()]  # 行号从 1 开始
    lines.index(f"{COHORT}级本科专业人才培养方案")
    start = lines.index(major + "专业")
    guide = lines.index("六、修业指导", start)
    guide_end = lines.index("七、毕业总学分、总学时及课程结构比例（见附表一）", guide)
    table = lines.index("附表四", guide_end)
    end = lines.index("总学分/总学时", table)
    if any(m + "专业" in lines[start + 1:end] for m in COUNTS):
        raise ValueError("专业边界不明确")
    minimum = lines.index("至少选修学分/学时", lines.index("专业选修", table, end), end)
    meta = {
        "cohort": COHORT, "major": major, "source": SOURCE,
        "scope": cite(start, start), "guide": cite(guide, guide_end - 1),
        "elective_min_credits": float(lines[minimum + 1]),
        "elective_min_source": cite(minimum, minimum + 1),
        "note": "本地培养方案转录，学年学期为建议修读时间。选修学分为专业选修合计要求，具体限制见修业指导；不能据此判断实时开课或个人选课状态。",
    }
    if list(dict.fromkeys(line for line in lines[table:end] if line in CATEGORIES)) != list(CATEGORIES):
        raise ValueError("附表分类不完整")
    rows, codes = [], set()
    category = group = None
    category_line = group_line = None
    i = table
    while i < end:
        token = lines[i]
        if token in CATEGORIES:
            # 跨页重复出现分类时不沿用上一页的选修模块，避免补写原文未标出的信息。
            group = group_line = None
            category, category_line = CATEGORIES[token], i
        elif category == "专业选修" and token.endswith(("类", "模块")):
            group, group_line = token, i
        match = re.fullmatch(r"(\d{9})(?:\s+(.+))?", token)
        if not match:
            i += 1
            continue
        code, first = match.groups()
        # 课程名可与编码同一行，也可折行；扁平文本会丢失空学时列，只读取可靠的首尾字段。
        j = i + 1
        title = first or ""
        while j < end and not re.fullmatch(r"\d+(?:\.\d+)?", lines[j]):
            title += lines[j]
            j += 1
        k = next((k for k in range(j + 3, min(i + 18, end)) if lines[k] in EXAMS), None)
        if (not category or not title or code in codes or k is None or j > i + 3
                or lines[k - 2] not in {"1", "2", "3", "4"} or lines[k - 1] not in {"1", "2"}):
            raise ValueError(f"请核对第 {i} 行")
        codes.add(code)
        rows.append({
            "code": code, "name": title, "credits": float(lines[j]),
            "category": category, "group": group,
            "suggested_year": int(lines[k - 2]), "suggested_semester": int(lines[k - 1]),
            "assessment": lines[k], "evidence": cite(i, k),
            "category_source": cite(category_line, category_line + (2 if category == "集中性实践教学环节" else 1)),
            "group_source": cite(group_line, group_line) if group_line else None,
        })
        i = k + 1
    if len(rows) != COUNTS[major] or len(rows) != sum(t in EXAMS for t in lines[table:end]):
        raise ValueError("附表记录数量异常")
    return meta, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cohort", required=True, type=int, help="入学年份")
    ap.add_argument("--major", required=True, help="专业全名：" + "、".join(COUNTS))
    ap.add_argument("--course", help="课程全名或编码；省略时列出本专业附表四全部课程")
    ap.add_argument("--year", type=int, choices=range(1, 5), help="建议修读学年")
    ap.add_argument("--semester", type=int, choices=(1, 2), help="建议修读学期")
    args = ap.parse_args()
    if args.cohort != COHORT or args.major not in COUNTS:
        print(json.dumps({"status": "not_indexed", "cohort": COHORT, "majors": list(COUNTS)}, ensure_ascii=False))
        return 2
    try:
        meta, rows = parse_plan((Path(__file__).resolve().parents[1] / SOURCE).read_text(encoding="utf-8"), args.major)
    except (OSError, ValueError, IndexError):
        print(json.dumps({"status": "source_error", "source": SOURCE}))
        return 2
    matches = [row for row in rows
               if (args.course is None or args.course in (row["name"], row["code"]))
               and (args.year is None or args.year == row["suggested_year"])
               and (args.semester is None or args.semester == row["suggested_semester"])]
    print(json.dumps({**meta, "status": "ok" if matches else "no_hit", "courses": matches}, ensure_ascii=False, indent=2))
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())
