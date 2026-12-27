# -*- coding: utf-8 -*-
"""番茄小说作者后台的章节管理封装（基于 fanqie-publisher 工具里的函数）。

必须用装了 playwright 的 python 跑：C:\\Python313\\python.exe
用法:
  python fq.py status [--list]
  python fq.py check-local [--fix-heading]
  python fq.py publish 51 72 [--dry-run]
  python fq.py edit 11 72 [--dry-run]
公共可选参数: --book-id <id>  --dir <本地章节目录>  --delay <秒>
"""
import argparse
import asyncio
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

# 可用环境变量覆盖（默认是开发机上的路径/书号）
#   FANQIE_TOOL_DIR  fanqie-publisher 工具目录
#   FANQIE_BOOK_ID   作品 ID
#   FANQIE_CH_DIR    本地章节目录
TOOL_DIR = Path(os.environ.get("FANQIE_TOOL_DIR") or r"C:\Users\23299\Downloads\fanqie-publisher-main")
DEFAULT_BOOK_ID = "7723215345497934873"
DEFAULT_CH_DIR = os.environ.get("FANQIE_CH_DIR") or r"C:\Users\23299\Desktop\novel\优化版分章"

sys.path.insert(0, str(TOOL_DIR))
import fanqie_upload as fu  # noqa: E402

STATUS_NAME = {10: "待发布", 4: "审核中", 1: "已发布"}
CN_NUM_RE = re.compile(r"第\s*[一二三四五六七八九十百千万零两〇\d]+\s*章")


def load_cfg():
    try:
        return json.loads((TOOL_DIR / "config.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def resolve_book_id(explicit=None):
    if explicit:
        return str(explicit)
    env = os.environ.get("FANQIE_BOOK_ID")
    if env:
        return env
    try:
        st = json.loads((TOOL_DIR / ".gui_state.json").read_text(encoding="utf-8"))
        acct = st.get("current_account", "")
        bid = st.get(f"last_book_id_{acct}")
        if bid:
            return str(bid)
    except Exception:
        pass
    return DEFAULT_BOOK_ID


def resolve_ch_dir(args, cfg):
    return Path(args.dir or os.environ.get("FANQIE_CH_DIR") or cfg.get("chapters_dir") or DEFAULT_CH_DIR)


def load_local(ch_dir):
    files = fu.get_md_files(ch_dir)
    parsed = [fu.parse_md_file(f) for f in files]
    return files, parsed


async def fetch_platform(page, book_id):
    await page.goto(fu.CHAPTER_MANAGE_URL_TPL.format(book_id=book_id))
    await fu.settle_page(page)
    return await fu.extract_chapters_from_page(page, book_id)


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------
def cmd_status(args, cfg):
    book_id = resolve_book_id(args.book_id)

    async def run():
        async with fu.async_playwright() as p:
            browser, context = await fu.create_context(p, headless=True)
            page = await context.new_page()
            try:
                return await fetch_platform(page, book_id)
            finally:
                await fu.close_browser_safely(browser)

    chs = asyncio.run(run())
    if not chs:
        print("没取到平台章节列表：登录态可能失效（需在 GUI 里扫码重新登录）或书籍 ID 不对")
        return 1
    chs.sort(key=lambda c: (c.get("chapterNum") or 0))
    nums = [c.get("chapterNum") for c in chs]
    n = len(chs)
    lo, hi = (nums[0], nums[-1]) if nums else (None, None)
    contiguous = nums == list(range(lo, hi + 1)) if lo else False
    st = Counter(c.get("display_status") for c in chs)
    st_str = "，".join(f"{STATUS_NAME.get(k, k)} {v}" for k, v in st.most_common())
    editable = sum(1 for c in chs if c.get("editUrl"))
    print(f"书 {book_id}：平台 {n} 章，章号 {lo}–{hi}{'（连续）' if contiguous else '（不连续！）'}")
    print(f"状态：{st_str}；可改(有编辑链接)：{editable}/{n}")
    if n:
        print(f"首章：{chs[0].get('title')}  ｜  末章：{chs[-1].get('title')}")
        times = [f"{c.get('date', '')} {c.get('time', '')}".strip() for c in chs if c.get("date")]
        if times:
            print(f"排期时间：最早 {min(times)}  最晚 {max(times)}")
    bad = [c.get("chapterNum") for c in chs if not c.get("editUrl")]
    if bad:
        print("不可编辑的章：", bad)
    if not contiguous and nums:
        missing = sorted(set(range(1, hi + 1)) - set(nums))
        print("缺的章号：", missing)
    if args.list:
        for c in chs:
            stn = STATUS_NAME.get(c.get("display_status"), c.get("display_status"))
            print(f"  {str(c.get('chapterNum')).rjust(3)}  {c.get('title','')}  [{stn}]  "
                  f"{c.get('date','')} {c.get('time','')}  {'可改' if c.get('editUrl') else '不可改'}")
    return 0


# ---------------------------------------------------------------------------
# check-local
# ---------------------------------------------------------------------------
def cmd_check_local(args, cfg):
    ch_dir = resolve_ch_dir(args, cfg)
    files, parsed = load_local(ch_dir)
    if not files:
        print(f"目录里没有 .txt/.md 文件：{ch_dir}")
        return 1
    probs = []
    fixed = []
    for f, (num, title, content) in zip(files, parsed):
        stem = f.stem
        text = f.read_text(encoding="utf-8-sig")
        lines = text.split("\n")
        first = lines[0].strip()

        # 1) 文件名：不能带序号前缀 / 中文数字
        if num is None:
            probs.append((f.name, "文件名里提不出章号（应为「第N章 标题.txt」，阿拉伯数字）"))
        if re.match(r"^\s*\d+\s*[-_、.． ]", stem):
            probs.append((f.name, "文件名带序号前缀（如 10-第10章xxx）：工具只剥一层前缀，标题校验会对不上"))
        if re.match(r"^\s*第\s*[一二三四五六七八九十百零两]+章", stem):
            probs.append((f.name, "文件名用中文数字章号：请改成阿拉伯数字「第N章 标题.txt」"))

        # 2) 首行：纯文章节标题会被当成正文 → 正文第一行重复标题
        if not first.startswith("# ") and CN_NUM_RE.match(first) and len(first) <= 40:
            if args.fix_heading:
                lines[0] = "# " + first
                f.write_text("\n".join(lines), encoding="utf-8", newline="\n")
                fixed.append(f.name)
            else:
                probs.append((f.name, f"首行是纯文本标题「{first[:20]}」，会被当正文粘进去 → 正文首行重复标题；加 --fix-heading 可自动改成「# 标题」"))

    nums = [int(p[0]) for p in parsed if p[0]]
    dups = [k for k, v in Counter(nums).items() if v > 1]
    if dups:
        probs.append(("", f"章号重复：{dups}（同一章只取首个文件，其余会被跳过）"))

    print(f"目录 {ch_dir}：{len(files)} 个文件，章号 {min(nums) if nums else '-'}–{max(nums) if nums else '-'}")
    if fixed:
        print(f"已修 {len(fixed)} 个文件的首行（加 '# '）：{fixed[0]} … {fixed[-1]}")
        # 修完复核
        _, parsed = load_local(ch_dir)
    else:
        print("（没改文件）")
    if probs:
        print(f"还有 {len(probs)} 处问题：")
        for name, msg in probs[:30]:
            print(f"  {name}: {msg}")
        if len(probs) > 30:
            print(f"  …其余 {len(probs)-30} 条略")
        return 1
    print("本地文件格式 OK（命名「第N章 标题.txt」，首行是「# 第N章 标题」或直接是正文）")
    return 0


# ---------------------------------------------------------------------------
# publish / edit
# ---------------------------------------------------------------------------
def _pick(parsed_all, start, end):
    todo = [p for p in parsed_all if p[0] and start <= int(p[0]) <= end]
    todo.sort(key=lambda p: int(p[0]))
    return todo


def cmd_publish(args, cfg):
    ch_dir = resolve_ch_dir(args, cfg)
    book_id = resolve_book_id(args.book_id)
    use_ai = bool(cfg.get("use_ai", True)) if args.ai is None else args.ai
    max_retries = int(cfg.get("max_retries", 2))
    delay = args.delay if args.delay is not None else int(cfg.get("delay_between_chapters", 3))

    _, parsed_all = load_local(ch_dir)
    todo = _pick(parsed_all, args.start, args.end)
    if not todo:
        print(f"本地目录没有第 {args.start}–{args.end} 章")
        return 1
    nums = [int(p[0]) for p in todo]
    print(f"本地待发布 {len(todo)} 章：第{nums[0]}–{nums[-1]}章")
    missing = sorted(set(range(args.start, args.end + 1)) - set(nums))
    if missing:
        print("⚠ 区间里本地缺这些章号：", missing)
    for num, title, content in todo:
        print(f"  第{num}章 {title}（{len(content)}字）")
    if args.dry_run:
        print("dry-run：只预览，没动平台")
        return 0

    async def run():
        async with fu.async_playwright() as p:
            browser, context = await fu.create_context(p, headless=True)
            page = await context.new_page()
            try:
                url = fu.NEW_CHAPTER_URL_TPL.format(book_id=book_id)
                await page.goto(url)
                await fu.wait_for_editor_ready(page)
                t0 = time.time()
                success, failed, fail_list = await fu.run_creation_batch(
                    page, todo, url, book_id=book_id, use_ai=use_ai,
                    max_retries=max_retries, delay=delay,
                    progress_cb=lambda done, tot: print(f"  进度 {done}/{tot}", flush=True),
                    err_tag_fn=lambda i: f"fqskill_pub_{i}",
                    directory_chapters=parsed_all)
                await fu.save_auth(context)
                return success, failed, fail_list, time.time() - t0
            finally:
                await fu.close_browser_safely(browser)

    success, failed, fail_list, cost = asyncio.run(run())
    print("=" * 50)
    print(f"发布完成（{cost:.0f}s）：成功 {success} 失败 {failed}")
    for label, reason in fail_list:
        print("  失败:", label, "|", str(reason)[:300])
    print("=" * 50)
    return 0 if failed == 0 else 1


def cmd_edit(args, cfg):
    ch_dir = resolve_ch_dir(args, cfg)
    book_id = resolve_book_id(args.book_id)
    use_ai = bool(cfg.get("use_ai", True)) if args.ai is None else args.ai
    max_retries = int(cfg.get("max_retries", 2))
    delay = args.delay if args.delay is not None else int(cfg.get("delay_between_chapters", 3))

    _, parsed_all = load_local(ch_dir)
    parsed = _pick(parsed_all, args.start, args.end)
    if not parsed:
        print(f"本地目录没有第 {args.start}–{args.end} 章")
        return 1
    nums = [int(p[0]) for p in parsed]
    print(f"本地待改 {len(parsed)} 章：第{nums[0]}–{nums[-1]}章")

    async def run():
        async with fu.async_playwright() as p:
            browser, context = await fu.create_context(p, headless=True)
            page = await context.new_page()
            try:
                platform_chapters = await fetch_platform(page, book_id)
                matched, unmatched = fu.match_chapters(parsed, platform_chapters)
                print(f"平台章节 {len(platform_chapters)}；匹配到 {len(matched)} 章，未匹配 {len(unmatched)}")
                for num, title, _ in unmatched[:10]:
                    print(f"  未匹配: 第{num}章 {title}")
                if not matched:
                    print("没有可改的章节")
                    return 0, 0, 0, [], 0.0
                if args.dry_run:
                    for _, _, num, title, content in matched:
                        print(f"  将改 第{num}章 {title}（新正文 {len(content)}字）")
                    return 0, 0, 0, [], 0.0
                t0 = time.time()
                success, failed, skipped, fail_list = await fu.run_edit_batch(
                    page, matched, use_ai=use_ai, max_retries=max_retries, delay=delay,
                    progress_cb=lambda done, tot: print(f"  进度 {done}/{tot}", flush=True))
                await fu.save_auth(context)
                return success, failed, skipped, fail_list, time.time() - t0
            finally:
                await fu.close_browser_safely(browser)

    success, failed, skipped, fail_list, cost = asyncio.run(run())
    if args.dry_run:
        print("dry-run：只预览，没动平台")
        return 0
    print("=" * 50)
    print(f"修改完成（{cost:.0f}s）：成功 {success} 失败 {failed} 跳过 {skipped}")
    for label, reason in fail_list:
        print("  失败:", label, "|", str(reason)[:300])
    print("=" * 50)
    return 0 if failed == 0 else 1


def main():
    ap = argparse.ArgumentParser(description="番茄小说发布/修改章节")
    ap.add_argument("--book-id", default=None)
    ap.add_argument("--dir", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="平台章节概况")
    s.add_argument("--list", action="store_true", help="逐章列出")

    c = sub.add_parser("check-local", help="检查本地章节文件格式")
    c.add_argument("--fix-heading", action="store_true", help="给纯文本标题首行自动加 '# '")

    for name, helptext in (("publish", "新建发布（只能追加到书尾）"), ("edit", "修改内容（按章号覆盖已有章）")):
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("start", type=int)
        sp.add_argument("end", type=int)
        sp.add_argument("--dry-run", action="store_true")
        sp.add_argument("--delay", type=int, default=None)
        sp.add_argument("--ai", dest="ai", action="store_true", default=None)
        sp.add_argument("--no-ai", dest="ai", action="store_false", default=None)

    args = ap.parse_args()
    cfg = load_cfg()
    fu.setup_logging()
    if args.cmd == "status":
        rc = cmd_status(args, cfg)
    elif args.cmd == "check-local":
        rc = cmd_check_local(args, cfg)
    elif args.cmd == "publish":
        rc = cmd_publish(args, cfg)
    else:
        rc = cmd_edit(args, cfg)
    sys.exit(rc)


if __name__ == "__main__":
    main()
