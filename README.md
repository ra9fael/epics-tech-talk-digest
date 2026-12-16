# EPICS Tech-talk 每日简报 — $0 自动化 starter kit

© 2026 IMP-CAS Beam Feedback and Machine Protection Group · Ren Fei

Summaries are AI-generated from the public EPICS Tech-talk archive;
original messages © their authors. This is a community digest, not an
official EPICS site. Live site: https://ra9fael.github.io/epics-tech-talk-digest/

针对 Ren 最后一个问题做的：做网页到底要不要花钱买服务器、域名、token？
答案是这套可以做到 **$0**，下面就是能直接用的东西，不只是方案。
2026-12-13 又加上了 SandBase 免费 DeepSeek 摘要选项，AI token 也可以是 $0。

## 里面有什么

| 文件 | 作用 |
| --- | --- |
| `scripts/fetch_digest.py` | 抓官方全文 RSS，去重、去引用、合并进累积邮件库，再把全部邮件按主题分组、分类打标签。只用 Python 标准库，不用装任何依赖，不用 AI key 也能跑；设了环境变量就多一步 SandBase 免费 AI 摘要 |
| `.github/workflows/daily.yml` | GitHub Actions 每天 00:30 UTC 跑一次；只提交状态文件，有变化才发布到 GitHub Pages，没新邮件的日子不提交、不部署 |
| `data/messages.json`（运行后生成，提交） | 累积邮件库：见过的每封邮件按 ID 存一份。站点从它生成，所以历史不止 RSS 里最近 20 封 |
| `data/ai-cache.json`（运行后生成，提交） | AI 摘要缓存，按主题的邮件 ID 集合做键；没变过的主题不重复调用，不浪费免费额度 |
| `data/sample-digest-2026-12-08.json` | 12 月 2–8 日 7 封真数据的样例输出，标题、作者、日期、链接逐封对过 epics.anl.gov |
| `site/index.html` | 最小可用简报页：读 `data/latest.json`，中/英/日/韩/法/德切换（有 AI 摘要时），每个主题按前后顺序列邮件链并链回原文。之后可换成你自己的原型站页面 |
| 页脚访客计数 | Vercount（vercount.one）异步脚本填访问/访客数；第三方服务，加载失败整行隐藏，不影响简报本身，localhost 不加载 |
| `feed.xml`（运行后生成，**不提交**） | 本站的订阅 RSS：最近 50 个主题的英文摘要，每条直达 `#thread/msgNNNNN` 主题卡；脚本写进 `site/public/`，Vite 构建自动带入 dist，workflow 不用改。fork 时用环境变量 `EPICS_DIGEST_SITE_URL` 改站点地址 |
| `data/latest.json`（运行后生成，**不提交**） | 部署时现生成的简报数据，`site/index.html` 就读它；工作流发布前把它复制进 `site/data/`。已写进 `.gitignore`，不再有每天一个 `digest-日期.json` 的快照文件 |

## 数据怎么流（2026-12-14 定版）

每天 00:30 UTC：Actions 抓 RSS → 新邮件合并进 `data/messages.json` →
全部邮件重新分组 → 新主题/有新回复的主题调一次 AI 摘要进
`data/ai-cache.json` → 生成 `latest.json` → 发布 Pages。

仓库里长期只提交两个状态文件（`messages.json` + `ai-cache.json`），
不提交每日快照。状态文件按固定格式写（键排序），没新邮件、没新摘要
时内容逐字节不变，工作流就跳过提交和部署——仓库只在真有新东西的
日子多一个 bot 提交。手动 Run workflow、或推送改了站点/脚本时，
则照常部署。

为什么状态必须存回仓库：Actions 环境跑完就销毁，不存的话 AI 缓存
和邮件历史每次都从零开始，而 RSS 只留最近约 20 封，滚出去的邮件
就永久丢了。体积不用担心：每封存的是去引用后截断的正文，一年
几百封也就几 MB。

## 成本对照（按你问的三样分开算）

| 项目 | 费用 | 说明 |
| --- | --- | --- |
| 服务器 | $0 | 静态站 + Actions 定时跑，没有常驻服务器 |
| 域名 | $0（可选） | 直接用免费的 `用户名.github.io/仓库名` 就能公开访问；想好看才自己买域名，约 $10–15/年 |
| GitHub token | $0 | Actions 部署用的 `GITHUB_TOKEN` 是自动发的，不用买、不用贴 |
| AI token | $0 | 默认无 AI 也能跑；开启 SandBase 免费模型 `deepseek/deepseek-v4.1-flash:free`（目录标价 $0/$0 每百万 token）后，一天通常 0–5 次调用，远低于免费额度 |

## AI 摘要：多供应商链（2026-12-16 改）

不绑死一家供应商。脚本按 `priority` 从高到低逐个试 OpenAI 兼容接口
（不写默认 0，相同优先级按 JSON 顺序），
一家失败（401/402/429/5xx、超时、返回坏 JSON）就换下一家，
全部失败才用无 AI 摘要；某家报每日限额就整轮跳过它。
摘要缓存与供应商无关，换供应商不会重新生成已有主题。

默认（不配供应商列表）还是单家 SandBase 免费模型
`deepseek/deepseek-v4.1-flash:free`，现有 workflow 不改也能跑。
注意 SandBase 的 key 消费上限要设小额**非零**（比如 $1）：
2026-12-14 实测 $0 上限会连免费模型一起挡掉，返回 402。

多家配置：环境变量 `EPICS_DIGEST_AI_PROVIDERS` 放一个 JSON 数组，
每项 `{name, base_url, model, api_key}`，可选 `priority`、
`delay_seconds`、
`timeout`、`headers`（也可以用 `key_env` 指向另一个环境变量，
二选一）。推荐把**整个 JSON 存成一个 GitHub Actions secret**
（名字就叫 `EPICS_DIGEST_AI_PROVIDERS`），workflow 只传这一行，
以后加/换供应商只改 secret 内容，不用再改 yaml。JSON 里含 key，
绝不能进仓库。用什么模型（免费或付费）由配置决定，脚本不做限制。

```bash
EPICS_DIGEST_AI=providers \
EPICS_DIGEST_AI_PROVIDERS='[
  {"name":"sandbase","base_url":"https://api.sandbase.ai/v1",
   "model":"deepseek/deepseek-v4.1-flash:free","api_key":"...",
   "priority":10},
  {"name":"openrouter","base_url":"https://openrouter.ai/api/v1",
   "model":"<model id>","api_key":"sk-or-..."}]' \
python3 scripts/fetch_digest.py
```

在 Actions 里用：建一个 repository secret
`EPICS_DIGEST_AI_PROVIDERS`，值是上面的 JSON 数组（key 直接写在
里面）；workflow env 里传
`EPICS_DIGEST_AI_PROVIDERS: ${{ secrets.EPICS_DIGEST_AI_PROVIDERS }}`
这一行即可，之后增删供应商只改 secret。没 key 的供应商会被
跳过；一家 key 都没有时用缓存/无 AI 摘要，整轮照样成功。

用量：一个主题一次成功调用，一次返回全部语言
（en/zh tier 0，ja/ko/fr/de/ru tier 1 并标机翻）。
每轮尝试上限 `EPICS_DIGEST_AI_MAX_CALLS_PER_RUN`（默认 20，
跨供应商共享），调用间隔默认 3.2 秒（每家可单独设）。
日志会写每个主题最终用了哪家、前面几家为什么失败。

输出的每个主题多两个字段：`ai`（各语言标题/摘要/邮件链摘要、
分类、标签、状态、结论、供应商和模型名）和 `ai_status`
（`ok` / `cached` / `fallback_*`）。

## 5 步上线

1. 在 GitHub 新建一个公开仓库，先到 Settings → Pages 把 Source
   选成 **GitHub Actions**（先开好，第一次推送触发的工作流才能
   直接部署成功）。
2. 把整个 starter kit 传上去（包括隐藏的 `.github/`、`.gitignore`
   和 `site/`，漏了 `.github/` 就没有定时任务）。推送改了
   `site/`/`scripts/` 会自动触发一次抓取+部署。`site/index.html`
   已是能用的简报页，不用先接原型站。
3. （可选，开 AI）按上面把 `SANDBASE_API_KEY` 加进 Actions Secrets，
   然后 Actions 标签页点 `daily-digest` → **Run workflow** 手动跑一次，
   让已有主题补上 AI 摘要。
4. 跑完检查仓库里多了 `data/messages.json`（和开 AI 时的
   `data/ai-cache.json`），页面是否更新。`data/latest.json` 不进仓库，
   看不到是正常的。
5. 以后每天 00:30 UTC 自动跑：有新邮件才提交和部署，没新邮件
   就安静跳过，不用管。

## 两个实测过的坑，脚本里已经处理了

- **RSS 只留最近约 20 封**（实测 2026-12-10 时是 msg01100–msg01119）。所以必须每天跑、把新邮件合并进 `data/messages.json`，不能指望事后补历史；站点从累积库生成，历史因此能越积越全。
- **RSS 不带 `In-Reply-To`**，分 thread 只能靠标题归一化 + 时间邻近 + 引用匹配来猜，可能猜错。所以每条摘要都链回 epics.anl.gov 原文，分错了点进去能看出来。
- **ANL 的 WAF 按 User-Agent 拦人**（2026-12-14 第一次 Actions 运行就死在这）：裸的程序名 UA、完整 Chrome UA、Feedly 式 UA 都吃 403，只有 `Mozilla/5.0 (compatible; epics-tech-talk-digest/1.0; +仓库地址)` 这种形式能过。脚本里写死了，别改回裸 UA。

## i18n 分层怎么接

- 数据层（`data/*.json`）只存语言无关的东西：thread、日期、作者、分类、标签、原文链接。
- 摘要层按语言存：AI 一次返回 `summary.en/zh/ja/ko/fr/de`，
  中英 tier 0，日韩法德 tier 1 标机翻；其他语言按需翻译、翻完缓存。
- 只翻标题、摘要、分类和标签，不翻正文全文，正文永远链回原文。

## 本地测试（不用联网、不用 key）

```bash
python3 scripts/fetch_digest.py --test   # 分组/分类 + AI 选项的离线测试（假 transport）
python3 -m json.tool data/sample-digest-2026-12-08.json > /dev/null  # 样例 JSON 合法
```
