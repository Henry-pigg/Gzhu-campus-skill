# GZHU Campus｜广州大学校园助手

查课程、读校规、找办事入口。公开资料按需读取，不用部署服务，也不用提供学号或密码。

- **学业**：[培养方案](references/academics.md)、[选课操作](references/course_selection.md)、[学生评价](references/course_eval.md)、[校历](references/calendar.md)和 GPA 计算。
- **校园生活**：[食宿、交通、网络与办事入口](references/campus_knowledge.md)，以大学城校区为主，其他校区按条目注明的范围查询。
- **办事与核实**：[学校文件、表格和办事入口](references/official_catalog.md)，[广州大学吧经验与官方对照](references/student_sources.md)。
- **制度与流程**：[学生手册](references/rules.md)、[官方文件](references/official-docs/)、[请假与离校](references/leave.md)。

## 在 AI 编码工具中安装

本 Skill 遵循 [Agent Skills](https://agentskills.io) 开放标准，可用于 OpenCode、Claude Code、Codex、Cursor 等支持该规范的工具。安装时目标文件夹名请使用 `gzhu-campus`（与 `SKILL.md` 中的 `name` 保持一致）。

### 方式一：使用安装工具

需要 Node.js。按提示选择要安装到的客户端：

```bash
npx skills add https://github.com/Henry-pigg/Gzhu-campus-skill
```

### 方式二：手动安装到单个工具

**OpenCode**（全局，所有项目可用）

```bash
git clone https://github.com/Henry-pigg/Gzhu-campus-skill ~/.config/opencode/skills/gzhu-campus
```

项目级：`.opencode/skills/gzhu-campus`。OpenCode 也兼容读取 `.claude/skills` 目录。

**Claude Code**（个人级，所有项目可用）

```bash
git clone https://github.com/Henry-pigg/Gzhu-campus-skill ~/.claude/skills/gzhu-campus
```

项目级：`.claude/skills/gzhu-campus`，提交到仓库即可团队共享。

**Codex**（用户级）

```bash
git clone https://github.com/Henry-pigg/Gzhu-campus-skill ~/.codex/skills/gzhu-campus
```

装完后重启 Codex 生效（也可以在 Codex 中用内置的 `$skill-installer` 从该仓库安装）。

安装后直接在工具中提问广州大学相关问题即可自动触发；Claude Code 中也可用 `/gzhu-campus` 手动调用。

## 怎么问

- “2026 级智能制造工程，大一下必须选普通化学吗？” 先核对专业和课程性质，再区分建议修读学期与毕业学分要求。
- “这轮通识选修要抢吗？” 核对本学期通知。没有当期依据，就标明无法确认，不套用往年规则。
- “这门课考勤严吗？” 分开列出学生反馈、适用时间和相反说法，不把求助帖当作推荐。

[SKILL.md](SKILL.md) 负责分流，[检索规则](references/retrieval.md)说明如何比较来源、适用范围与时效。基础问答只需 Markdown。要核对公开网页，可按需配置 [MCP](MCP-SETUP.md)。

**个人课表和成绩**由本人在[教务系统](https://jwxt.gzhu.edu.cn/)登录查询。助手不读取凭证、不接管登录会话，也不代选或退课。更新不会删除旧版保存在本机的凭证；需要时可[手动清理](references/portal-login.md)。

## 本地工具

在仓库根目录用 Python 3 运行，例如：

```bash
python scripts/courses.py --cohort 2026 --major 智能制造工程 --course 普通化学
python scripts/search.py references/rules.md 转专业
python scripts/search.py references/official_catalog.md 调宿 --context 0
```

课程查询从培养方案原文提取机电学院 2026 级 5 个专业的 488 条有课号记录，返回 JSON 和原文位置。省略 `--course` 可列出该专业的记录；也可用 `--year 1 --semester 2` 筛选建议大一下修读的课程。索引不代替教务系统的实际开课清单。

| 脚本 | 用途 |
|---|---|
| `scripts/gpa.py` | 根据脱敏的课程、学分和成绩计算 GPA 与加权成绩 |
| `scripts/portal.py` | 离线显示官方查询入口和操作提示 |
| `scripts/contribute.py` | 本地预览贡献，确认公开后才发起 PR |
| `scripts/check.py` | 检查资料中的隐私风险、缺项和格式 |
| `scripts/log_update.py` | 在下方日志顶部插入一条更新 |

## 贡献资料

准备主题、内容和来源（附日期），先移除个人信息。默认只在本地预览：

```bash
python scripts/contribute.py
```

核对条目和目标小节，确认愿意公开后，再使用 `--publish` 并在终端确认。发布需要 GitHub 授权，可能创建公开 fork 和分支；工具发起 PR，不直接改主分支。详细要求见[贡献准入规则](references/retrieval.md#贡献准入规则)。

## 数据库更新日志

- **2026-12-17**：新增分专业查课、官方办事索引和贴吧对照，修正学籍与校园服务说明；本人登录、投稿先预览。
- **2026-12-16**：合并两张选课评价表，补齐 518 条求助记录，新增教师索引。
- **2026-10-17**：上线投稿与隐私检查，修复 Windows 检索路径，补充开源署名。
- **2026-10-09**：新增检索、隐私检查、GPA 计算、日志和门户工具。
- **2026-10-07**：收录选课评价与操作手册，补充 MCP 配置指南。
- **2026-10-06**：新增检索规范、13 篇官方文件和 26 个学院的专业索引。
- **2026-10-05**：补充校园生活实测和学生经验。
- **2026-10-02**：发布首版 Skill、5 份参考资料和安装说明。

本项目由个人整理，非校方服务。许可与上游署名见 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。
