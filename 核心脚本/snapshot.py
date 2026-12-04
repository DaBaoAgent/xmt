"""每日编排 v2（cron 入口）：采集 → 分析 → 洞察 → 看板。

阶段：
  1. 自有账号采集（抖音免登录 / 小红书+视频号走 RedFox API）
  2. 对标账号主页采集（config/rivals.json 里填了 url / xhs_id 的号）
  3. 关键词搜索（监控词 → search_hits，找对标 + 找选题素材）
  4. 平台热搜（抖音 / 微博 / 百度）
  5. 分析层（analytics：增长 / 爆款 / 对标差距）+ 周报
  6. 洞察层（insight：选题池 + 下一步拍摄方向）
  7. 看板 HTML

用法：
    python snapshot.py                 # 全量
    python snapshot.py --quick         # 跳过对标采集与洞察生成（只更新自有账号数据与看板）
    python snapshot.py --no-insight    # 采集全做，不做 LLM 生成
环境变量：
    XMT_TARGET=30     每账号抓取作品条数
    XMT_TOPICS=10     每次生成选题数
"""
import os
import sys
import time
import argparse
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# 核心脚本/ 与仓库根同时进 sys.path：`import db` 与 `from analytics import ...` 都能解析
for _path in (HERE, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import db  # noqa: E402

TARGET = int(os.environ.get("XMT_TARGET", "30"))
TOPICS = int(os.environ.get("XMT_TOPICS", "10"))


def _step(name, fn, results):
    t0 = time.time()
    try:
        out = fn()
        results[name] = f"{out}"
        print(f"  [ok] {name}: {out}  ({time.time()-t0:.0f}s)")
    except Exception as e:
        results[name] = f"error: {type(e).__name__}: {e}"
        print(f"  [fail] {name}: {type(e).__name__}: {e}")
        traceback.print_exc()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="跳过对标采集与洞察生成")
    ap.add_argument("--no-insight", action="store_true", help="跳过 LLM 生成")
    ap.add_argument("--headed", action="store_true", help="显示浏览器窗口（排错用）")
    args = ap.parse_args()

    t0 = time.time()
    n = db.init()
    results = {"db_accounts": n}
    print(f"db init 完成，accounts={n}")

    # 1. 自有账号
    def own():
        import collect_douyin
        import collect_xhs
        import collect_redfox
        a = collect_douyin.run(target=TARGET, headed=args.headed)
        # 小红书 / 视频号：RedFox API 通道（cookie + Playwright 方案已于 2026-10-19 停用）
        if collect_redfox.available():
            rx = collect_redfox.run(platform="xiaohongshu", target=TARGET)
            rs = collect_redfox.run(platform="channels", target=TARGET)
        else:
            rx = rs = (0, 0)
        # 兜底：若日后恢复 cookie 采集，仍然执行
        if collect_xhs.available():
            collect_xhs.run(target=TARGET, headed=args.headed)
        return (f"抖音 {a[0]}/{a[1]}，小红书 {rx[0]}/{rx[1]}（RedFox），"
                f"视频号 {rs[0]}/{rs[1]}（RedFox）")
    _step("自有账号采集", own, results)

    # 2-4. 对标 / 关键词 / 热搜（耗时，quick 模式跳过）
    if not args.quick:
        def rivals():
            from collectors import rival
            ok, total = rival.run_rivals(target=TARGET, headed=args.headed)
            return f"{ok}/{total}"
        _step("对标账号采集", rivals, results)

        def search():
            from collectors import rival
            s = rival.run_search(limit=TARGET, headed=args.headed)
            return f"{len(s)} 个关键词"
        _step("关键词搜索", search, results)

        def hot():
            from collectors import hot
            return hot.run(headed=args.headed)
        _step("平台热搜", hot, results)

    # 5. 分析层
    def analyze():
        try:
            from analytics import growth
        except ImportError as e:
            return f"analytics 未就绪（{e}）"
        ranking = growth.growth_ranking(days=7)
        return f"涨粉排行 {len(ranking)} 个号"
    _step("增长分析", analyze, results)

    def weekly():
        try:
            import report as rep
        except ImportError as e:
            return f"report 未就绪（{e}）"
        return rep.build_weekly_report(days=7)
    _step("周报生成", weekly, results)

    def discover():
        try:
            from analytics import discover as D
        except ImportError as e:
            return f"discover 未就绪（{e}）"
        cands = D.discover(top=10, days=30)
        gap = D.content_gap(days=30)
        return (f"对标候选 {len(cands)} 个；题材差距：外部样本 {gap['rival_count']} / "
                f"自有样本 {gap['own_count']}")
    _step("对标候选与题材差距", discover, results)

    # 6. 洞察层
    if not args.quick and not args.no_insight:
        def topics():
            from insight import topics as T
            rows = T.generate_topics(n=TOPICS)
            return f"{len(rows)} 条选题"
        _step("选题池", topics, results)

        def direction():
            from insight import direction as D
            out = D.next_direction(days=7)
            return (out or "")[:80]
        _step("拍摄方向", direction, results)
    else:
        results["选题池"] = "skipped"
        results["拍摄方向"] = "skipped"

    # 7. 看板（最后生成，包含以上所有数据；销售区由 dashboard 直接读 xlsx，只读不写）
    def dash():
        import dashboard
        return dashboard.build()
    _step("看板生成", dash, results)

    print("=" * 60)
    print("快照完成，用时 %.1fs" % (time.time() - t0))
    print("提示：董事长汇报材料不随每日流程生成 —— 按需手动触发：")
    print("      .venv/Scripts/python.exe -m sales.speech --month 9 --docx")
    for k, v in results.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
