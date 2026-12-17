# 个人查询与旧版凭证清理

## 由本人登录

- **课表、成绩、选课结果**：在[广州大学教务系统](https://jwxt.gzhu.edu.cn/)自行登录。课表看“学生课表查询”，选课结果看“学生选课情况查询”，成绩按当前系统的成绩查询菜单查看。
- **其他办事进度**：从[数字广大](https://my.gzhu.edu.cn/)进入对应服务。
- **离线指引**：运行 `python scripts/portal.py --page timetable` 查看课表路径，也可指定 `score` 或 `home`。脚本只输出指引，不访问网站，也不会获取个人数据。

如需解读，只提供与问题有关的脱敏字段。计算 GPA 时仅保留课程、学分和成绩。不要发送账号、密码、验证码、Cookie、带登录票据的链接或完整成绩单。助手不读取凭证、不接管浏览器会话，也不代为提交任何校务操作。

## 从旧版本升级

升级不会读取、迁移或删除旧版本机凭证。现有清理脚本只用于删除旧记录，不再支持保存和取回。**仅当你确定要删除时，自己在原设备和原系统账号下执行对应命令。** 在仓库根目录运行，不要把输出转交给助手。

| 系统 | 本机存储 | 手动清理命令 |
|---|---|---|
| Windows | 当前用户的 DPAPI 加密文件 | `powershell -NoProfile -File .\scripts\gzhu-credential.ps1 remove` |
| macOS | 钥匙串 | `bash scripts/gzhu-credential-mac.sh remove` |
| Linux | Secret Service（需要 secret-tool） | `bash scripts/gzhu-credential-linux.sh remove` |

清理本机记录不会修改学校账号的密码。
