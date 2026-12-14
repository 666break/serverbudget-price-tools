#!/usr/bin/env bash
# couponbun 每日码价刷新：一条命令跑完当天。
# 用法: bash reads/couponbun_daily_refresh_run.sh 2026-12-11
set -e
DATE="$1"
ROOT="C:/Users/Administrator/serverbudget-site"
VB="$ROOT/.verify/couponbun-daily-refresh/${DATE//-/}"
mkdir -p "$VB"
# 0) 确保 Chrome CDP 9222 在跑
if ! curl -s -m 3 http://127.0.0.1:9222/json/version >/dev/null 2>&1; then
  "/c/Program Files/Google/Chrome/Application/chrome.exe" \
    --user-data-dir=C:/Users/Administrator/cf-cdp-profile \
    --remote-debugging-port=9222 --remote-allow-origins=* \
    --no-first-run --no-default-browser-check \
    --disable-search-engine-choice-screen --new-window about:blank >/dev/null 2>&1 &
  for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 2
    curl -s -m 3 http://127.0.0.1:9222/json/version >/dev/null 2>&1 && break
  done
fi
curl -s -m 5 http://127.0.0.1:9222/json/version >/dev/null || { echo "CDP_9222_UNAVAILABLE"; exit 3; }
# 1) 抓官方页两遍
node "$ROOT/reads/couponbun_refresh_fetch.js" "$ROOT/reads/couponbun_refresh_config.json" \
  > "$VB/fetch.json" 2> "$VB/fetch.err"
# 2) 比对并出报告/日志（有变处需按 R5 备份后再改源，再按 R22 部署）
python "$ROOT/reads/couponbun_daily_refresh.py" --date "$DATE"
