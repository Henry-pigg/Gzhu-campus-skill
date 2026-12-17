#!/bin/sh
# 仅用于本人手动清理旧版存储；不查询、不显示凭证。
if [ "$#" -ne 1 ] || [ "$1" != remove ]; then
    echo '仅支持本人手动清理旧版凭证：remove' >&2
    exit 2
fi
status=0
for account in student-id password; do
    security delete-generic-password -s gzhu-campus -a "$account" >/dev/null 2>&1 || status=1
done
if [ "$status" -ne 0 ]; then
    echo '旧凭证不存在或未能全部移除，请在系统凭证管理器中核对。' >&2
fi
exit "$status"
