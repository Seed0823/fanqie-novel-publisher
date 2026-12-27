# 番茄发布踩坑记录（2026-12-27 整理）

这本《2008，我的电脑里有个GPT》（book_id 7723215345497934873）发布过程中实际遇到并已解决的问题。
工具更新后如果又冒出来，对照这里处理。

## 1. 上传整批失败：「抽查 8 章仅 0 章标题吻合，本地目录疑似不属于这本书」

原因：本地文件名是 `10-第十章 不给答案.txt` 这种「序号前缀 + 中文数字」，工具只剥一层前缀，
剥完标题还带「第十章 不给答案」，和平台上的「不给答案」对不上；只去前缀不改中文数字也一样失败。

修法：文件名一律 `第N章 标题.txt`（阿拉伯数字、无前缀），正文首行同步改成 `第N章 标题`。
改完可用 `fq.py check-local` 复核（它会报文件名前缀/中文数字问题）。

## 2. 正文第一行重复章节标题（阅读页标题下面又出现「第66章 发布日」）

原因：`parse_md_file` 只把首行以 `# ` 开头的当作标题头（剥掉不进正文）。首行是纯文本
「第66章 发布日」时，它被当正文粘进编辑器 → 阅读页顶部有标题，正文第一行又重复一遍。

修法：本地文件首行写成 `# 第N章 标题`（`ascii # + 空格`）。`fq.py check-local --fix-heading`
可批量自动加；改完再 `fq.py edit <起> <止>` 重新提交正文（用「修改内容」模式，章节号/标题/排期都不动）。

## 3. 「继续编辑」草稿弹窗点击超时：`Locator.click: Timeout 30000ms exceeded ... byte-btn-loading`

原因：`_navigate_to_publish_settings` 分支 2 点完弹窗里的「继续编辑」只等 500ms 就进下一轮，
弹窗要 1–3 秒拉草稿回填（按钮一直转圈 `byte-btn-loading`、DOM 被换掉 → "element was detached from the DOM"），
下一轮又去点它 → Playwright 等元素稳定等到 30 秒超时，整章失败（新建/修改都一样）。

修法（已打在 `fanqie_upload.py` 的 `_navigate_to_publish_settings`，约 4414–4441 行）：
点击给 5 秒短超时、超时用 JS 派发点击兜底；点完等「是否继续编辑」弹窗真正消失（10 秒）再继续。
工具更新丢了补丁的话，照下面把分支 2 的点击部分换回这个写法：

```python
        # 2) 草稿恢复弹窗"是否继续编辑" -> 按 draft_action 关闭
        if await page.locator("text=是否继续编辑").count() > 0:
            draft_btn = page.locator("button", has_text=draft_action)
            if await draft_btn.count() > 0:
                try:
                    await draft_btn.first.click(timeout=5000)
                except PWTimeout:
                    await page.evaluate(
                        """(label) => {
                            const btns = [...document.querySelectorAll('button')].filter(
                                b => (b.innerText || '').trim() === label
                                     && b.getClientRects().length > 0);
                            if (btns.length) btns[btns.length - 1].click();
                        }""", draft_action)
                try:
                    await page.locator("text=是否继续编辑").first.wait_for(
                        state="hidden", timeout=10000)
                except PWTimeout:
                    pass
                await page.wait_for_timeout(300)
                continue
```

注：GUI 窗口开着旧代码，要重启才用得上补丁；无头脚本不受 GUI 影响（但别同时开两个批次）。

## 4. 其它要点

- 新建（publish）只能把章追加到书尾：中间缺章补不回原位，要用「修改内容」（edit）按章号覆盖；
  修改可逆（再改一次即可），不会新增章节。
- `display_status`：10=待发布，4=审核中（审核中没有 editUrl，edit 会跳过），1=已发布。
- 每日/每月字数上限（日志出现「字数额度」）会中止整批，剩余章在失败清单里，第二天/下月再跑。
- 登录态在 `.auth_state.json`（账号 11 的备份 `.auth_11.json`）。报「登录状态可能已失效」就只能
  让用户在 GUI 里重新扫码登录。
- 用 `C:\Python313\python.exe`（装了 playwright）；PowerShell 默认 python 没有 playwright。
