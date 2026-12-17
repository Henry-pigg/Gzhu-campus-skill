#!/usr/bin/env python3
"""仅提供离线导航。登录和查看私密信息由用户在学校官网自行完成。"""
import argparse

PAGES = {"home": "教务首页", "timetable": "课表查询", "score": "成绩查询"}


class GuideParser(argparse.ArgumentParser):
    def error(self, message):
        # 不回显旧版参数中的账号或密码。
        self.exit(2, "仅支持 --page home/timetable/score，不接受凭证或自定义网址。\n")


def main():
    parser = GuideParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", choices=PAGES, default="home")
    args = parser.parse_args()
    print("请本人在浏览器打开 https://jwxt.gzhu.edu.cn/ ，确认学校域名后自行登录。")
    print(f"在教务系统查找「{PAGES[args.page]}」，具体菜单以官网为准。")
    print("本工具未联网或读取个人数据。不要向助手发送账号、密码、验证码或会话信息。")


if __name__ == "__main__":
    main()
