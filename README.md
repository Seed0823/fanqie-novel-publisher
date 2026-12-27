# fanqie-novel-publisher

让豆包直接管理番茄小说《2008，我的电脑里有个GPT》（book_id `7723215345497934873`）的作者后台：
看章节状态、发新章节、改已有章节正文、检查本地章节文件。

以后直接对豆包说「番茄第 73 章发一下」「番茄第 66 章正文改一下」「看看番茄现在什么状态」即可，
不用再自己开 `fanqie-publisher` 的图形界面（只有登录态过期时才需要在界面里扫码一次）。

## 目录结构

```
fanqie-novel-publisher/
├── SKILL.md                  # 给 AI 的执行说明（触发时自动加载）
├── README.md                 # 本文件：功能说明（给人看）
├── scripts/
│   └── fq.py                 # 命令行工具，四个子命令
└── references/
    └── troubleshooting.md    # 踩坑记录与已打补丁
```

## 四个功能（scripts/fq.py）

统一入口（必须在工具目录下、用装了 playwright 的 Python 跑）：

```powershell
Set-Location C:\Users\23299\Downloads\fanqie-publisher-main
$py = "C:\Python313\python.exe"
$fq = "C:\Users\23299\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\fanqie-novel-publisher\scripts\fq.py"
```

### 1. `status` —— 看平台章节状态（只读）

```powershell
& $py $fq status          # 概况
& $py $fq status --list   # 逐章列出
```

输出内容：
- 平台总章数、章号范围、章号是否连续（不连续会列出缺的章号）
- 状态分布（待发布 / 审核中 / 已发布）和「可改」（有编辑链接）的章数
- 首章、末章标题；排期时间的最早 / 最晚
- 不可编辑的章号列表（审核中的章没有编辑链接）
- `--list` 时逐章打印：章号、标题、状态、时间、可改/不可改

用来确认现状，比如「发了多少章」「有没有漏章」「哪章还在审核」。

### 2. `check-local` —— 检查本地章节文件格式（只读；加参数可修）

```powershell
& $py $fq check-local                # 只检查
& $py $fq check-local --fix-heading  # 自动修「首行是纯文本标题」
```

检查项（目录来自 `config.json` 的 `chapters_dir`，当前是 `C:\Users\23299\Desktop\novel\优化版分章`）：
- 文件名能否提取章号；是否有 `10-` 这种序号前缀（工具只剥一层前缀，会导致标题校验对不上）
- 文件名是否用了中文数字章号（要改成阿拉伯数字 `第N章 标题.txt`）
- 首行是否是纯文本「第N章 标题」——这种会被当成正文粘进去，造成阅读页正文第一行重复标题；
  `--fix-heading` 会自动在首行前加 `# `（变成 `# 第N章 标题`，工具会把它当标题头剥掉）
- 章号是否重复、章号范围

全部正常退出码 0，有未修问题退出码 1 并逐条列出文件名和原因。

### 3. `publish 起 止` —— 新建发布（追加到书尾）

```powershell
& $py $fq publish 73 75 --dry-run   # 先预览会发哪些章
& $py $fq publish 73 75             # 真发
```

流程：取本地第 `起–止` 章（按章号排序）→ 打开新建章节编辑器 → 用工具自带的
`run_creation_batch` 逐章填标题/正文/章节号、过草稿弹窗、发布并逐章确认新章真的落到平台上。
- 中途任一章失败会**中止整批**（新建只能追加到书尾，跳过失败继续发会把缺口留在中间），
  剩余章记入失败清单
- 区间内本地缺章会先提示
- 结束打印 `发布完成（耗时）：成功 X 失败 Y` + 失败清单（带章节号，可直接再跑失败区间）
- 退出码 0 = 全部成功，1 = 有失败

### 4. `edit 起 止` —— 修改内容（覆盖已有章正文）

```powershell
& $py $fq edit 11 72 --dry-run   # 先预览会改哪些章、新正文多少字
& $py $fq edit 11 72             # 真改
```

流程：取本地第 `起–止` 章 → 读平台章节列表 → 按章号匹配 → 用工具自带的 `run_edit_batch`
逐章打开编辑页、清空、填入本地标题+正文、过草稿弹窗、保存。
- **不动**章节号、标题、发布时间、章节顺序；只替换正文
- 修改可逆（改错了再改一次即可），不会新增章节
- 审核中的章没有编辑链接，会跳过并计入跳过的数量
- 单章失败不会中止整批（连续 3 次原因不明失败才熔断）；「重复标题」会留到批末再试一次
- 结束打印 `修改完成（耗时）：成功 X 失败 Y 跳过 Z` + 失败清单；退出码同上

选哪个：**中间缺章 / 改正文 → `edit`；书尾新增 → `publish`**（新建只能追加到书尾，位置 3 天后不能挪）。

## 公共参数与默认值

| 参数 | 默认 | 说明 |
|---|---|---|
| `--book-id` | `.gui_state.json` 里 `last_book_id_<当前账号>` → 兜底 `7723215345497934873` | 作品 ID |
| `--dir` | `config.json` 的 `chapters_dir`（`C:\Users\23299\Desktop\novel\优化版分章`） | 本地章节目录 |
| `--delay` | `config.json` 的 `delay_between_chapters`（3 秒） | 章与章之间的等待 |
| `--dry-run` | 关 | 只预览匹配结果，不提交 |
| `--ai` / `--no-ai` | `config.json` 的 `use_ai`（当前 true） | 发布设置里「是否使用 AI」选项 |
| `max_retries` | `config.json` 的 `max_retries`（2） | 单章重试次数 |

- 运行环境：Windows + `C:\Python313\python.exe`（装了 playwright；PowerShell 默认 python 没有）
- 工具目录：`C:\Users\23299\Downloads\fanqie-publisher-main`（`fanqie_upload.py` / `fanqie_gui.py` / `config.json` / `.auth_state.json`）
- 登录态：`.auth_state.json`（账号 11，备份 `.auth_11.json`）。报「登录状态可能已失效」或被跳到登录页，只能让用户在 GUI 里扫码重登
- 日志只打到标准输出，重定向到文件即可留档：`& $py $fq edit 11 72 *> edit.log`

### 环境变量（换机器 / 复用时用）

| 环境变量 | 覆盖 | 不设时的默认 |
|---|---|---|
| `FANQIE_TOOL_DIR` | fanqie-publisher 工具目录 | `C:\Users\23299\Downloads\fanqie-publisher-main` |
| `FANQIE_BOOK_ID` | 作品 ID | `.gui_state.json` 的 `last_book_id_<账号>` → 兜底 `7723215345497934873` |
| `FANQIE_CH_DIR` | 本地章节目录 | `config.json` 的 `chapters_dir` → 兜底 `C:\Users\23299\Desktop\novel\优化版分章` |

## 别人怎么用（前置依赖）

这个仓库只是 skill 外壳：`scripts/fq.py` 是对上游开源项目
[rockbenben/fanqie-publisher](https://github.com/rockbenben/fanqie-publisher)（MIT）的封装，
真正干活的 `fanqie_upload.py` / `fanqie_ext.py` 不在本仓库里。别人第一次用：

1. 装 Python 3.10+，`pip install playwright`，再 `playwright install chromium`
2. 下载上游工具 [rockbenben/fanqie-publisher](https://github.com/rockbenben/fanqie-publisher)
   （ZIP 解压或 `git clone`），先用它的界面登录一次番茄作者后台（生成 `.auth_state.json`）
3. 把本 skill 放进你的 agent 的 skills 目录，设 3 个环境变量：
   - `FANQIE_TOOL_DIR` = 上游工具目录（如 `...\fanqie-publisher-main`）
   - `FANQIE_BOOK_ID` = 你自己的作品 ID
   - `FANQIE_CH_DIR` = 你的章节目录
4. 跑 `python fq.py status` 验证：能列出章数/状态就通了

注意：`references/troubleshooting.md` 里「继续编辑」弹窗补丁打在本机 `fanqie_upload.py` 上，上游版本没带的话按文档自己打一下。

## 本地文件规则

- 文件名：`第N章 标题.txt`（阿拉伯数字、无前缀）
- 首行：`# 第N章 标题`（`#` + 空格 开头，工具会当作标题头剥掉、不进正文）
- 正文从第 2 行开始；如果首行直接就是正文也可以（标题从文件名取）
- 改完本地文件先跑一次 `check-local`

## 使用示例

```powershell
# 看平台现状
& $py $fq status --list

# 刚写完第 73 章，先查再发
& $py $fq check-local
& $py $fq publish 73 73 --dry-run
& $py $fq publish 73 73

# 改第 66 章正文（比如去掉了重复的标题行）
& $py $fq edit 66 66 --dry-run
& $py $fq edit 66 66
```

## 耗时与注意事项

- 单章约 15–20 秒；60 章 ≈ 17–20 分钟。批量时后台跑、把输出重定向到日志文件，隔几分钟看一次
- 不要同时跑两个批次（同一账号/浏览器会话会冲突）；开着 GUI 窗口时它是旧代码+旧缓存，要么先重启，要么不用它
- 批次跑完后可以再 `status` 核对章数、连续性和状态

## 能做 / 不能做

- 能做：查看状态、新建发布（书尾追加）、修改已有章正文、检查/修复本地文件格式
- 不能做：扫码登录（要用户手动）；在书中间插入新章（新建只能追加到书尾，中间缺章只能覆盖已有章）；
  修改发布时间/排期、删除章节（工具里有这些能力，本 skill 未封装）；换别的书（默认这本书，可用 `--book-id` 指定但有标题校验风险）

## 故障速查

遇到「抽查 8 章仅 0 章标题吻合」「Locator.click … 继续编辑 超时」「正文重复标题」，看
`references/troubleshooting.md`（含根因和已打补丁；工具更新后补丁可能丢，可按文档重打）。
