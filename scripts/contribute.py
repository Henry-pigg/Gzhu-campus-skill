#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校园贡献：默认离线预览；仅 --publish + 人工确认后创建 PR，不推 main。

python scripts/contribute.py --json @entry.json
python scripts/contribute.py --publish --json @entry.json
退出码：0 预览/取消/成功，2 参数或定位失败，3 隐私拦截，4 GitHub 操作失败。
"""


import argparse
import base64
import datetime
import html
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from check import check_privacy  # noqa: E402  复用发布前隐私扫描（与 check.py 同一套正则）

DEFAULT_REPO = "Henry-pigg/Gzhu-campus-skill"
DEFAULT_BRANCH = "main"
OFFICIAL_HOST = "gzhu.edu.cn"
TODAY = datetime.date.today().isoformat()

EXIT_OK, EXIT_USAGE, EXIT_PRIVACY, EXIT_API = 0, 2, 3, 4


def die(code, msg):
    print(f"[错误] {msg}", file=sys.stderr)
    sys.exit(code)


def bye(msg="已取消，未做任何更改。"):
    print(msg)
    sys.exit(EXIT_OK)


def warn(msg):
    print(f"[提示] {msg}")


def info(msg):
    print(f"[信息] {msg}")


def run(cmd, timeout=60):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


# ---------------------------------------------------------------- GitHub API

class ApiError(Exception):
    pass


def gh_token():
    """仅显式发布时使用，优先取环境变量，再取 gh 登录态。"""
    env = os.environ.get("GITHUB_TOKEN", "").strip()
    if env:
        return env
    try:
        out = run(["gh", "auth", "token"])
    except FileNotFoundError:
        die(EXIT_API, "未找到 gh CLI（https://cli.github.com），也未设置 GITHUB_TOKEN。"
                      "请先安装 gh 并执行 gh auth login。")
    except Exception as e:
        die(EXIT_API, f"调用 gh 失败：{e}")
    if out.returncode != 0 or not out.stdout.strip():
        die(EXIT_API, "gh 未登录或无 token。请先执行 gh auth login，或设置 GITHUB_TOKEN。")
    return out.stdout.strip()


def api(token, method, path, payload=None):
    url = "https://api.github.com" + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8")).get("message", "")
        except Exception:
            pass
        raise ApiError(f"{method} {url.split('api.github.com')[-1]} -> HTTP {e.code} {detail}".strip())
    except urllib.error.URLError as e:
        raise ApiError(f"{method} {url.split('api.github.com')[-1]} 网络错误：{e}")


def get_remote_file(token, full_repo, path, ref):
    data = api(token, "GET", f"/repos/{full_repo}/contents/{path}?ref={ref}")
    if data.get("type") != "file" or data.get("encoding") != "base64" or not data.get("content"):
        raise ApiError("未取得完整基线正文")
    return base64.b64decode("".join(data["content"].split()), validate=True).decode("utf-8")


# ---------------------------------------------------------------- 条目构建

def multiline_field(text, label):
    """把可能多行的文本挂到 '- **label**：' 下，续行缩进 2 空格保持列表结构。"""
    lines = str(text).strip().split("\n")
    out = [f"- **{label}**：" + lines[0]]
    out += ["  " + l if l.strip() else "" for l in lines[1:]]
    return "\n".join(out)


def table_cell(text):
    return str(text or "—").replace("\n", " ").replace("|", "/").strip() or "—"


def build_field_entry(d, layer, experience_style):
    topic = d["topic"].strip()
    source = d["source"].strip()
    author = "匿名"
    lines = [f"#### {'主题：' if experience_style else ''}{topic}"]
    if experience_style:
        lines.append(multiline_field(d["content"], "经验内容"))
        lines.append(multiline_field(source, "来源"))
        lines.append(f"- **发布者身份**：{author}（用户补充）")
        lines.append("- **性质**：学生经验（一方说法，需交叉验证）")
    else:
        lines.append(multiline_field(d["content"], "内容"))
        lines.append(multiline_field(source, "来源"))
        lines.append(f"- **更新时间**：{TODAY}")
        if layer == "A":
            lines.append("- **性质**：官方来源候选（用户补充，待维护者核对原文、范围和时效）")
        else:
            lines.append("- **性质**：学生经验（一方说法，需交叉验证）")
    lines.append(f"- **贡献记录**：{TODAY} 用户补充，经 contribute.py 提交 PR 待复核")
    return "\n".join(lines)


def build_table_row(d):
    cells = [
        table_cell(d.get("course") or d["topic"]),
        table_cell(d.get("teacher")),
        table_cell(d.get("attendance")),
        table_cell(d.get("assessment")),
        table_cell(d.get("reputation")),
        table_cell(d["source"]),
    ]
    return "| " + " | ".join(cells) + " |"


# ---------------------------------------------------------------- 小节路由

COURSE_SECTION = "## 八、用户补充（学生经验，待复核）"
COURSE_HEADER = "| 课程 | 教师 | 考勤 | 考核/作业 | 给分口碑 | 来源 |"


OFFICIAL_SECTIONS = [
    (("食堂", "饭堂", "美食"), "## 1. 食堂"),
    (("图书馆", "自习", "借阅", "占座"), "## 2. 图书馆"),
    (("宿舍", "热水", "门禁", "报修", "水电"), "## 3. 宿舍"),
    (("校医院", "门诊", "医保", "看病", "急诊"), "## 4. 校医院（门诊部）"),
    (("校园网", "一卡通", "校园卡", "网费"), "## 5. 校园网与一卡通"),
    (("快递", "驿站", "取件"), "## 6. 快递点"),
    (("体育馆", "运动", "球场", "游泳", "健身房"), "## 7. 体育馆 / 运动场"),
    (("校园跑", "乐跑", "跑步打卡"), "## 8. 校园跑"),
    (("校车", "班车", "校巴", "接驳"), "## 4. 校车 / 班车（校区间与地铁接驳）"),
    (("地铁", "城际"), "## 2. 地铁（大学城北站 / 大学城南站 / 城际广州大学城站）"),
    (("地图",), "## 1. 大学城校区校园地图与主要建筑分布"),
    (("公交",), "## 3. 公交（经停校区的线路与站点）"),
    (("数字广大", "企业微信", "教务系统", "缴费", "门户", "选课系统"), "# 三、服务入口（数字广大/企业微信）"),
]

EXPERIENCE_SECTIONS = [
    (("食堂", "饭堂", "吃", "外卖"), "## 1. 食堂推荐"),
    (("选课", "老师", "课"), "## 2. 选课技巧"),
    (("宿舍", "热水", "门禁"), "## 3. 宿舍情况（梅/兰/菊/竹苑）"),
    (("军训",), "## 4. 军训经验"),
    (("考试", "绩点", "转专业", "考证", "竞赛", "学习"), "## 7. 学习与考试（考试周 / 绩点 / 转专业 / 考证 / 竞赛）"),
    (("奖学金", "助学金", "勤工助学", "重修", "学生会", "社团", "办事"), "## 8. 办事体验（奖助学金 / 勤工助学 / 重修 / 学生会社团）"),
    (("水电", "床帘", "收纳", "洗衣机", "校园网", "校园跑"), "## 9. 宿舍生活细节（水电热水 / 床帘收纳 / 洗衣机 / 校园网 / 校园跑体验）"),
]
EXPERIENCE_DEFAULT = "## 5. 校园生活实战"


def match_keywords(text, table):
    for keywords, heading in table:
        if any(k in text for k in keywords):
            return heading
    return None


def is_official_source(source):
    """只接受单一学校网页 URL；域名符合条件也不代表内容已核实。"""
    if not source.isprintable() or re.search(r'[\s\\<>"`]', source) or source.count("://") != 1:
        return False
    try:
        url = urlsplit(source)
        port = {"https": 443, "http": 80}.get(url.scheme)
        if not port or not url.hostname or url.username is not None or url.port not in (None, port):
            return False
        if not url.netloc.isascii() or url.netloc.endswith(":"):
            return False
        host = url.hostname.lower()
        if host.endswith("."):
            host = host[:-1]
    except ValueError:
        return False
    labels = host.split(".")
    if len(host) > 253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                  for label in labels):
        return False
    return host == OFFICIAL_HOST or host.endswith("." + OFFICIAL_HOST)


def find_heading(lines, heading):
    """不模糊匹配：同名或不存在时交由维护者处理。"""
    indexes = [i for i, line in enumerate(lines) if line.strip() == heading]
    return indexes[0] if len(indexes) == 1 else None


def section_end(lines, start):
    """返回小节结束位置（下一个同级或更高级标题的下标，或 EOF）。"""
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    for j in range(start + 1, len(lines)):
        s = lines[j]
        if s.startswith("#") and (len(s) - len(s.lstrip("#"))) <= level:
            return j
    return len(lines)


def insert_field_entry(content, heading, entry, experience_style):
    lines = content.split("\n")
    idx = find_heading(lines, heading)
    if idx is None:
        die(EXIT_USAGE, f"找不到小节 {heading!r}（请检查 section 字段；"
                        f"可用 `grep -n '^#' references/<文件>` 查看实际标题）")
    end = section_end(lines, idx)
    while end > idx + 1 and lines[end - 1].strip() == "":
        end -= 1
    block = entry.rstrip("\n")
    if not experience_style:
        block += "\n\n---"
    new = lines[:end] + [""] + block.split("\n") + [""] + lines[end:]
    return "\n".join(new)


def insert_table_row(content, row):
    """新意见不混入历史快照，首次追加时连同表头一起预览。"""
    lines = content.split("\n")
    if COURSE_SECTION not in [line.strip() for line in lines]:
        addition = "\n".join([COURSE_SECTION, "", COURSE_HEADER, "|---|---|---|---|---|---|", row])
        return content + "\n\n" + addition + "\n", addition
    idx = find_heading(lines, COURSE_SECTION)
    if idx is None or lines[idx + 2:idx + 4] != [COURSE_HEADER, "|---|---|---|---|---|---|"]:
        die(EXIT_USAGE, "补充表结构已变化，请维护者核对。")
    pos = idx + 4
    while pos < len(lines) and lines[pos].startswith("|"):
        pos += 1
    return "\n".join(lines[:pos] + [row] + lines[pos:]), row


def privacy_gate(*fields):
    """扫描所有新增内容（含链接和 PR 元数据）；不把可疑值回显到终端。"""
    for text in fields:
        for _ in range(4):
            text = unicodedata.normalize("NFKC", text)
            if any(unicodedata.category(ch) in ("Cf", "Cs", "Cc") and ch != "\n" for ch in text):
                die(EXIT_PRIVACY, "存在隐藏或控制字符，请删除后重试。")
            errors, warnings = check_privacy("<contribute>", text.splitlines(), include_urls=True)
            if errors or warnings:
                die(EXIT_PRIVACY, f"疑似隐私信息：{(errors or warnings)[0][1]}，请脱敏后重试。")
            if re.search(r"(?i)(?:密码|验证码|学号|手机号|cookie|authorization|session(?:id)?|token|password|secret|api[_-]?key|pwd)\s*[:=]\s*\S+", text):
                die(EXIT_PRIVACY, "发现疑似凭证字段，请移除后重试。")
            for link in re.findall(r"(?i)https?://[^\s<>]+", text):
                try:
                    if urlsplit(link).username is not None:
                        die(EXIT_PRIVACY, "链接包含身份信息，请使用公开链接。")
                except ValueError:
                    die(EXIT_PRIVACY, "链接格式不明确，请核对。")
            decoded = html.unescape(unquote(text))
            if text == decoded:
                break
            text = decoded
        else:
            die(EXIT_PRIVACY, "多层编码无法确认安全，请提供可读文本。")


def ensure_write_access(token, owner, repo):
    """返回 (full_repo, head_prefix)。无推送权限时自动 fork。"""
    me = api(token, "GET", "/user")["login"]
    try:
        info_ = api(token, "GET", f"/repos/{owner}/{repo}")
        if (info_.get("permissions") or {}).get("push"):
            return f"{owner}/{repo}", ""
    except ApiError as e:
        die(EXIT_API, f"读取仓库信息失败：{e}")
    warn(f"当前账号 {me} 对 {owner}/{repo} 无推送权限，自动创建 fork 并从 fork 发 PR。")
    try:
        api(token, "POST", f"/repos/{owner}/{repo}/forks", {"default_branch_only": True})
    except ApiError as e:
        if "already exists" not in str(e):
            die(EXIT_API, f"创建 fork 失败：{e}")
    fork = f"{me}/{repo}"
    for _ in range(30):
        try:
            candidate = api(token, "GET", f"/repos/{fork}")
            if candidate.get("parent", {}).get("full_name", "").lower() != f"{owner}/{repo}".lower():
                die(EXIT_API, "同名仓库不是目标仓库的直接 fork，已停止。")
            return fork, f"{me}:"
        except ApiError:
            time.sleep(2)
    die(EXIT_API, "fork 创建超时，请稍后重试。")


def create_branch_commit(token, full_repo, path, new_content, base_sha, new_branch, message):
    base_tree = api(token, "GET", f"/repos/{full_repo}/git/commits/{base_sha}")["tree"]["sha"]
    blob = api(token, "POST", f"/repos/{full_repo}/git/blobs",
               {"content": new_content, "encoding": "utf-8"})
    tree = api(token, "POST", f"/repos/{full_repo}/git/trees",
               {"base_tree": base_tree,
                "tree": [{"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]}]})
    commit = api(token, "POST", f"/repos/{full_repo}/git/commits",
                 {"message": message, "tree": tree["sha"], "parents": [base_sha]})
    api(token, "POST", f"/repos/{full_repo}/git/refs",
        {"ref": f"refs/heads/{new_branch}", "sha": commit["sha"]})
    return new_branch


def create_pr(token, owner, repo, head, title, body):
    return api(token, "POST", f"/repos/{owner}/{repo}/pulls",
               {"title": title, "head": head, "base": DEFAULT_BRANCH, "body": body})


# ---------------------------------------------------------------- 输入与校验

def load_json_arg(text):
    if text == "-":
        raw = sys.stdin.read()
    elif text.startswith("@"):
        p = text[1:]
        if not os.path.isfile(p):
            die(EXIT_USAGE, "输入文件不存在。")
        with open(p, encoding="utf-8") as f:
            raw = f.read()
    else:
        raw = text
    try:
        d = json.loads(raw)
    except ValueError:
        die(EXIT_USAGE, "JSON 解析失败。")
    if not isinstance(d, dict):
        die(EXIT_USAGE, "JSON 顶层必须是对象")
    return d


def ask(prompt, default="", required=False):
    suffix = f" [{default}]" if default else ""
    while True:
        try:
            v = input(f"{prompt}{suffix}: ").strip()
        except EOFError:
            print()
            bye()
        if not v:
            if default:
                return default
            if required:
                print("  （必填项）")
                continue
        return v


def ask_multiline(prompt):
    print(f"{prompt}")
    print("  （可多行输入，单独一行输入 . 结束）")
    buf = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == ".":
            break
        buf.append(line)
    return "\n".join(buf).strip()


def interactive():
    print("=" * 56)
    print(" 广州大学校园知识库 · 贡献提交（contribute.py）")
    print(" 默认仅本地预览；公开内容请先自行脱敏。")
    print("=" * 56)
    d = {}
    d["topic"] = ask("条目标题", required=True)
    d["content"] = ask_multiline("条目内容")
    d["source"] = ask("来源（平台+标题/URL+年份；亲身经历写“用户自述”）", required=True)
    layer = ask("来源（A=官方来源候选 / B=个人经验）", "B").upper()
    d["layer"] = layer if layer in ("A", "B") else "B"
    return d


def validate(d):
    if not all(isinstance(v, str) for v in d.values()):
        die(EXIT_USAGE, "所有字段都应为字符串。")
    privacy_gate(*d.values())
    fields = {"topic", "content", "source", "layer", "section", "target_file", "author",
              "course", "teacher", "attendance", "assessment", "reputation"}
    if set(d) - fields:
        die(EXIT_USAGE, "存在不支持的字段。")
    d = {k: v.strip() for k, v in d.items()}
    if not d.get("topic") or len(d["topic"]) > 80 or not d.get("source"):
        die(EXIT_USAGE, "需提供 topic（1–80 字）与 source。")
    if any("\n" in v for k, v in d.items() if k != "content"):
        die(EXIT_USAGE, "只有 content 可以换行。")
    if d.get("author") not in (None, "", "匿名", "<某同学>"):
        die(EXIT_PRIVACY, "条目只接受匿名贡献，请移除署名。")
    table = any(d.get(k) for k in ("course", "teacher", "attendance", "assessment", "reputation"))
    if table:
        if d.get("content") or not d.get("course") or not any(d.get(k) for k in ("attendance", "assessment", "reputation")):
            die(EXIT_USAGE, "课程评价请提供 course 及至少一项 attendance、assessment、reputation，不填 content。")
    elif not d.get("content"):
        die(EXIT_USAGE, "缺少 content。")
    d["_style"] = "table" if table else "field"
    return d


def resolve_layer(d):
    requested = d.get("layer", "B").upper()
    if requested not in ("A", "B"):
        die(EXIT_USAGE, "layer 仅支持 A 或 B。")
    if requested == "A" and (d["_style"] == "table" or not is_official_source(d["source"])):
        warn("非单一学校网址或属于课程评价，按 B 层处理。")
        requested = "B"
    d["_layer"] = requested
    return d


def route(d):
    table = d["_style"] == "table"
    target = "course_eval.md" if table else "campus_knowledge.md"
    path = "references/" + target
    if d.get("target_file") not in (None, "", target, path):
        die(EXIT_USAGE, "目标文件与条目类型不一致。")
    if table:
        options, default = [], COURSE_SECTION
    elif d["_layer"] == "A":
        options, default = OFFICIAL_SECTIONS, None
    else:
        options, default = EXPERIENCE_SECTIONS, EXPERIENCE_DEFAULT
    section = d.get("section") or match_keywords(d["topic"] + " " + d.get("content", ""), options) or default
    if not section or section not in [h for _, h in options] + [default]:
        die(EXIT_USAGE, "无法定位对应分区，请按条目类型指定准确的小节标题。")
    return path, section


def main():
    ap = argparse.ArgumentParser(description="默认仅在本地预览；显式发布且人工确认后才发 PR。", allow_abbrev=False)
    ap.add_argument("--json", dest="json_arg", help="JSON / @文件 / - 表示 stdin")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="离线预览（默认）")
    mode.add_argument("--publish", action="store_true", help="从 GitHub 取基线，确认后公开发 PR")
    ap.add_argument("--local-file", help="仅预览：指定同名本地参考文件")
    args = ap.parse_args()
    if args.publish and (args.local_file is not None or args.json_arg == "-"):
        die(EXIT_USAGE, "发布需要交互确认，不支持 --local-file 或 --json -。")
    try:
        d = resolve_layer(validate(load_json_arg(args.json_arg) if args.json_arg else interactive()))
    except (OSError, UnicodeError):
        die(EXIT_USAGE, "无法读取 JSON，请检查文件及编码。")
    path, section = route(d)
    owner, repo = DEFAULT_REPO.split("/")
    stem = Path(path).stem.replace("_", "-")
    branch = f"contribute/{stem}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    message = f"contribute({stem}): {d['topic'][:40]}"
    title = f"contribute: {d['topic'][:50]}"
    body = build_pr_body(d, path, section)
    table = d["_style"] == "table"
    experience = d["_layer"] == "B"
    entry = build_table_row(d) if table else build_field_entry(d, d["_layer"], experience)
    privacy_gate(path, section, branch, message, title, body, entry)

    if args.publish:
        token = gh_token()
        try:
            ref = api(token, "GET", f"/repos/{DEFAULT_REPO}/git/ref/heads/{DEFAULT_BRANCH}")
            base = ref["object"]["sha"]
            content = get_remote_file(token, DEFAULT_REPO, path, base)
        except (ApiError, KeyError, ValueError):
            die(EXIT_API, "无法获取 GitHub 基线，未提交。")
    else:
        local = Path(args.local_file) if args.local_file else Path(HERE).parent / path
        if local.name != Path(path).name or not local.is_file():
            die(EXIT_USAGE, "本地参考文件名应与目标文件一致。")
        try:
            content = local.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            die(EXIT_USAGE, "无法读取本地参考文件，请检查安装。")

    if table:
        new_content, addition = insert_table_row(content, entry)
    else:
        new_content = insert_field_entry(content, section, entry, experience)
        addition = entry if experience else entry + "\n\n---"
    # 只追加审核过的内容，不重新提交本地资料或替换既有远端文本。
    privacy_gate(addition)
    print(f"目标：{DEFAULT_REPO}:{DEFAULT_BRANCH}  分支：{branch}")
    print(f"提交：{message}\n标题：{title}\n{body}\n新增内容：\n{addition}")
    if not args.publish:
        print("[dry-run] 仅本地预览，未联网或提交。")
        return
    print(f"基线：{base}。GitHub 账号及上述内容将公开；无写权限时会先创建 fork。")
    if ask("确认创建分支、提交并发起公开 PR？[y/N]").lower() not in ("y", "yes"):
        bye()
    try:
        current = api(token, "GET", f"/repos/{DEFAULT_REPO}/git/ref/heads/{DEFAULT_BRANCH}")
        if current["object"]["sha"] != base:
            die(EXIT_API, "远端已更新，请重新核对预览。")
        full_repo, prefix = ensure_write_access(token, owner, repo)
        branch = create_branch_commit(token, full_repo, path, new_content, base, branch, message)
        pr = create_pr(token, owner, repo, prefix + branch, title, body)
    except (ApiError, KeyError, ValueError):
        die(EXIT_API, "GitHub 操作失败，请先核对远端分支及 PR 状态再重试。")
    info(f"已创建 PR：{pr.get('html_url')}，待维护者复核。")


def build_pr_body(d, path, section):
    layer_desc = "A 候选（待核对原文、范围、时效）" if d["_layer"] == "A" else "B（学生经验，一方说法，需交叉验证）"
    return f"""## 贡献条目

- **主题**：{d['topic']}
- **目标文件**：`{path}` → `{section}`
- **来源**：{d['source']}
- **证据层**：{layer_desc}
- **贡献者**：匿名（GitHub 账号仍可见）

## 维护者复核清单

- [ ] 来源可访问，且与条目内容一致
- [ ] 与既有条目无重复；按适用范围和生效时间核对冲突，未核实前不得作为官方结论
- [ ] 无隐私信息（手机号 / 学号 / 身份证 / 邮箱 / 真实姓名）
- [ ] 时效标注合理（年份、文号已带上）
- [ ] 合并后运行 `python scripts/check.py --dir references` 复查

> 本 PR 由 `scripts/contribute.py` 自动生成：用户补充数据 → 规范条目 → 新分支 → PR（不直接推 main）。
"""


if __name__ == "__main__":
    main()
