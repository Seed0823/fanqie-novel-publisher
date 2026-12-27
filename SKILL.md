---
name: fanqie-novel-publisher
description: >
  操作本机的 fanqie-publisher 工具管理番茄小说作者后台的章节，书是《2008，我的电脑里有个GPT》。
  用于：查看平台章节状态/缺章/待发布章节，新建或补发章节（追加到书尾），
  用「修改内容」重提交已有章节正文，检查/修复本地章节文件（命名、首行重复标题）。
  触发词：番茄小说、番茄发章节、番茄改章节、补发章节、章节标题对不上、正文重复标题、
  待发布章节、fanqie-publisher、我的电脑里有个GPT。
---

# 番茄小说发布（fanqie-publisher）

## 固定环境

- 工具目录 `C:\Users\23299\Downloads\fanqie-publisher-main`：主库 `fanqie_upload.py`，GUI `fanqie_gui.py`，配置 `config.json`，登录态 `.auth_state.json`，账号状态 `.gui_state.json`（`current_account` + `last_book_id_<账号>`）。
- 必须用 `C:\Python313\python.exe` 运行（装了 playwright；PowerShell 默认 python 没有）。先 `Set-Location C:\Users\23299\Downloads\fanqie-publisher-main`。
- 书：《2008，我的电脑里有个GPT》，book_id `7723215345497934873`（脚本会从 `.gui_state.json` 自动读，也可 `--book-id` 指定）。2026-12-27 时平台 72 章，章号 1–72 连续，全部「待发布」。
- 本地章节目录：`C:\Users\23299\Desktop\novel\优化版分章`（取 `config.json` 的 `chapters_dir`）。
- 登录态失效（报「登录状态可能已失效」/被跳到登录页）只能让用户在 GUI 里扫码重新登录，脚本做不了。
- 开着 GUI 的话它是旧代码 + 旧缓存：要用 GUI 得先重启；平时直接用下面的无头脚本，别两个同时跑。
- 换机器时用环境变量覆盖：`FANQIE_TOOL_DIR`（工具目录）、`FANQIE_BOOK_ID`（作品 ID）、`FANQIE_CH_DIR`（章节目录）。
- 上游依赖：本 skill 只是 [rockbenben/fanqie-publisher](https://github.com/rockbenben/fanqie-publisher)（MIT）的封装，`fanqie_upload.py` / `fanqie_ext.py` 在工具目录里不在本仓库；别人的安装步骤见 README「别人怎么用（前置依赖）」。

## 本地文件规则

- 文件名：`第N章 标题.txt`（阿拉伯数字，无 `10-` 前缀、无中文数字）。否则上传时「抽查 8 章仅 0 章标题吻合」整批失败。
- 首行：`# 第N章 标题`（`#` + 空格 开头，工具把它当标题头剥掉、不进正文）。若首行是纯文本「第N章 标题」，会被当正文粘进去 → 阅读页正文第一行重复标题。正文从第 2 行起；第 1–10 章这种首行直接是正文的写法也没问题（标题取自文件名）。
- 改完本地文件跑一次 `check-local`。

## 脚本 scripts/fq.py

```powershell
$py = "C:\Python313\python.exe"
$fq = "C:\Users\23299\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\fanqie-novel-publisher\scripts\fq.py"
& $py $fq status              # 平台：章数/章号连续/状态分布/可改数/排期；--list 逐章列
& $py $fq check-local         # 本地文件命名、首行检查；--fix-heading 自动给纯文本标题首行加 "# "
& $py $fq publish 51 72       # 新建发布（run_creation_batch），只能追加到书尾
& $py $fq edit 11 72          # 修改内容（run_edit_batch），按章号覆盖已有章正文，不改章号/标题/排期
```

- 全部支持 `--dry-run` 先预览会动哪些章；`--delay <秒>` 默认取 `config.json`（3）；`use_ai` 默认取配置（当前 true）。
- 每次运行结尾打印 `成功 X 失败 Y` 和失败清单（带章节号，可直接再跑一次失败区间）。退出码非 0 = 有失败。
- 选 publish 还是 edit：中间缺章/改正文 → `edit`；书尾新增 → `publish`（新建只能追加到书尾，位置 3 天后不能挪）。
- 单章约 15–20 秒，60 章 ≈ 17–20 分钟：写日志文件后台跑、隔几分钟看一次；跑之前先回用户一句，过程中给简短进度。

## 故障速查

- 详细根因与已打补丁（`继续编辑` 弹窗 30s 超时等）见 `references/troubleshooting.md`——遇到「抽查…0 章标题吻合」「Locator.click … 继续编辑」「正文重复标题」先读它。
