# 特朗普信号监控系统方案

## 文档维护说明

本中文版方案对应英文版：

```text
trump_signal_monitor_plan.md
```

后续只要修改监控策略、信息源、架构、前端面板、部署方式或告警规则，必须在同一次变更中同时更新英文版和中文版，避免两份规格不一致。

## 1. 目标

构建一套运行在 Linux 云服务器上的自动监控系统，用于自动采集特朗普相关的市场机会信号，并通过 Telegram 推送告警。

系统不能依赖人工看 App、人工刷社交媒体、人工盯直播或人工看视频。

核心规则：

```text
正式告警 = 特朗普本人 + 直接点名公司 / 品牌 / CEO / ticker + 可验证来源
辅助信号 = 白宫新闻稿 / Fact Sheet / Presidential Action / SEC 披露 / 市场异动
```

辅助信号可以把公司加入观察名单，也可以增强背景信息，但不能单独触发交易级正式告警。

## 2. 信号规则

### 2.1 正式信号

只有满足以下任一条件，才允许触发正式告警：

```text
1. 特朗普本人在 Truth Social 发文，并点名公司、品牌、CEO 或 ticker。
2. 特朗普本人在官方文字稿中讲话，并点名公司、品牌、CEO 或 ticker。
3. GovInfo / WhiteHouse.gov / 其他可验证逐字稿确认特朗普本人说过相关内容。
```

示例：

```text
"Go out and buy a Dell"
"Michael Dell is here"
"Apple is investing..."
"Nvidia is doing a great job"
```

### 2.2 辅助信号

辅助信号包括：

```text
白宫新闻稿提到公司
白宫 Fact Sheet 提到公司或行业
Presidential Action 影响某家公司或行业
SEC 披露出现相关信息
市场数据出现异常波动
```

这些信号应该被存储，并可把实体加入观察名单；但在没有特朗普本人点名的情况下，不能触发正式告警。

### 2.3 信号等级

```text
S 级：
特朗普直接点名公司、品牌或 ticker。

A 级：
特朗普点名 CEO 或产品，并且可以映射到上市公司。

B 级：
白宫官方材料点名公司、CEO 或行业。

C 级：
市场异动或外部披露看起来相关，但特朗普本人没有点名。
```

默认通知行为：

```text
S 级：立即发送 Telegram 告警。
A 级：发送 Telegram 告警，但标记为“需要映射/语境确认”。
B 级：加入观察名单；可选每日摘要。
C 级：仅存储；可选每日摘要。
```

## 3. 信息源策略

尽可能使用官方 API 和官方页面。不追求秒级监控，默认不做实时直播转写。

优先级：

```text
1. 官方 API
2. 官方 sitemap / RSS / 官方页面轮询
3. 官方视频元数据
4. 必要时才做转写
5. 第三方 API 只作为适配器或加速器
```

## 4. 主信号源

### 4.1 Truth Social

Truth Social 使用双通道：

```text
官方公开接口轮询 + 官方页面轮询
第三方 API 保留为可选备用通道
```

用途：

```text
采集 @realDonaldTrump 的特朗普本人发文。
```

规则：

```text
官方公开接口命中 = 正式来源。
官方页面单独命中 = 正式来源。
第三方 API 命中 + 官方页面或官方公开接口确认 = 正式来源。
第三方 API 命中但官方页面尚未确认 = 待确认信号。
第三方 API 与官方页面 / 官方公开接口冲突 = 不触发正式告警。
```

推荐适配器结构：

```text
truthsocial_public_api_adapter
truthsocial_official_page_adapter
truthsocial_third_party_adapter_a
truthsocial_third_party_adapter_b
```

统一输出：

```json
{
  "source": "truthsocial",
  "channel": "official_page",
  "author": "realDonaldTrump",
  "post_id": "...",
  "url": "...",
  "published_at": "...",
  "text": "...",
  "raw_html_path": "..."
}
```

轮询频率：

```text
第三方 API：每 1 分钟
官方页面：每 2-3 分钟
```

### 4.2 WhiteHouse.gov Remarks

用途：

```text
查找特朗普本人讲话的官方文字稿类材料。
```

采集方式：

```text
白宫 sitemap 轮询 + 页面解析
```

相关 URL 模式：

```text
/remarks/
```

说话人验证：

```text
说话人必须是 "THE PRESIDENT"、"President Donald J. Trump" 或等价表述。
```

### 4.3 GovInfo CPD

用途：

```text
对总统讲话、声明和文件进行官方确认。
```

采集方式：

```text
GovInfo API
```

参考：

```text
https://www.govinfo.gov/features/api
https://www.govinfo.gov/app/collection/cpd
```

轮询频率：

```text
每 15-30 分钟
```

### 4.4 白宫 YouTube

用途：

```text
发现新的特朗普视频和官方活动。
```

采集方式：

```text
YouTube RSS
YouTube Data API
```

RSS：

```text
https://www.youtube.com/feeds/videos.xml?channel_id=UCYxRlFDqcWM4y7FfpiAN3KQ
```

默认规则：

```text
YouTube 视频不能单独触发正式告警，除非已经有官方文字稿或经过验证的特朗普讲话文本。
```

只有在以下情况下才安排转写：

```text
1. 视频很可能包含特朗普讲话。
2. 相关公司或 CEO 已经在观察名单中。
3. 30-60 分钟后仍未出现官方文字稿。
```

## 5. 辅助信息源

### 5.1 WhiteHouse.gov Sitemap

官方 sitemap 入口：

```text
https://www.whitehouse.gov/sitemap.xml
https://www.whitehouse.gov/post-sitemap.xml
https://www.whitehouse.gov/past_event-sitemap.xml
https://www.whitehouse.gov/gallery-sitemap.xml
https://www.whitehouse.gov/page-sitemap.xml
```

重点 URL 模式：

```text
/releases/
/briefings-statements/
/fact-sheets/
/presidential-actions/
/gallery/
/videos/
/news/
```

用途：

```text
发现公司、CEO、ticker、行业和政策提及。
把匹配到的实体加入观察名单。
为未来正式告警提供背景。
```

轮询频率：

```text
每 3-5 分钟
```

### 5.2 Federal Register

用途：

```text
采集总统文件、行政令、公告和通知。
```

采集方式：

```text
Federal Register API
```

参考：

```text
https://www.federalregister.gov/developers/documentation/api/v1
https://www.federalregister.gov/presidential-documents
```

轮询频率：

```text
每 15-30 分钟
```

### 5.3 SEC EDGAR

用途：

```text
采集公司披露，例如 8-K、Form 4、13D、13G。
```

采集方式：

```text
SEC 官方 API
```

参考：

```text
https://www.sec.gov/edgar/sec-api-documentation
https://www.sec.gov/files/company_tickers.json
```

目标选择：

```text
SEC EDGAR 是定向辅助采集器。
它从 active 状态的实体库和 active 状态的观察名单中读取 ticker。
ticker -> CIK 解析使用 SEC 官方 company_tickers.json 词典。
如果没有 active 实体 / 观察名单 ticker，SEC 采集保持为空，不再回退到硬编码 ticker。
SEC 改成动态目标，不会限制 Truth Social、白宫或 GovInfo 的广域采集。
```

SEC 请求必须带清晰的 User-Agent：

```text
User-Agent: trump-signal-monitor contact@example.com
```

轮询频率：

```text
观察名单公司每 1-5 分钟
```

### 5.4 市场数据

用途：

```text
确认市场是否对信号产生反应。
```

可选供应商：

```text
Stooq 免费 CSV 行情（默认）
Polygon
IEX Cloud
Nasdaq Data Link
Alpha Vantage
Broker API
```

MVP 使用 Stooq 免费 CSV 行情作为无 key 默认数据源。后续如接入 Polygon、IEX、券商 API，可通过 provider adapter 替换。

采集规则：

```text
目标 ticker 来自 active 实体库和 active 观察名单。
默认每 5 分钟采集一次。
每次采集写入 market_snapshots。
默认日内涨跌幅绝对值 >= 3% 且成交量 >= 5,000,000 时，生成 B 级市场辅助信号。
市场数据不能单独触发正式告警，也不会发送特朗普本人正式 Telegram 告警。
```

## 6. 实体匹配

先从确定性匹配开始：

```text
公司名
品牌名
CEO 姓名
Ticker
已知别名
```

系统使用两层匹配：

```text
1. 实体库匹配器
   使用 Dashboard 中 active 状态的实体、别名、CEO 姓名和 ticker。
   这是常规信号生成的高置信匹配层。
   被禁用的实体不会参与匹配、SEC 监控或市场数据监控。
   YAML 种子文件只用于初始化，不能覆盖 Dashboard 中的禁用操作。

2. 发现匹配器
   使用 SEC 官方 company_tickers.json 词典。
   只在特朗普本人来源上运行。
   不在 SEC 披露、白宫新闻稿等辅助来源上运行。
   新发现的上市公司会标记为需要确认，并加入观察名单。
   公司名发现必须保守：去掉法律后缀后的普通公司名匹配，至少需要是多词短语。
   默认忽略单词级公司名匹配，因为 "Hello" 这样的普通词也可能是上市公司名称。
   强 ticker 证据仍然允许，包括 cashtag 和明确交易所格式，例如 "$DELL" 或 "NASDAQ: DELL"。

3. 加密资产匹配器
   使用独立的加密资产监控范围，不依赖 SEC 上市公司发现层。
   只在特朗普本人来源上运行。
   监控对象包含资产名称、符号、稳定币术语和广义加密政策主题。
   默认种子文件：data/crypto_assets.yaml。
   active 加密资产可以在 Dashboard 的“加密资产”页面管理。
   辅助来源不会单独生成加密资产告警。
```

实体黑名单：

```text
Dashboard 的实体库页面提供“实体黑名单”。
操作者可以手动添加 entity、ticker、aliases、reason，并启用或停用。
active 黑名单会同时拦截实体库确定性匹配和 SEC 公司词典发现层。
命中黑名单的实体不会生成候选、观察名单、信号或 Telegram 告警。
发现层“忽略”不是永久黑名单；只有手动加入实体黑名单的项目才会永久拦截。
```

实体配置示例：

```yaml
entities:
  - company: Dell Technologies Inc.
    ticker: DELL
    aliases:
      - Dell
      - Dell computer
      - Dell Technologies
    ceos:
      - Michael Dell
    sector: Technology Hardware

  - company: NVIDIA Corporation
    ticker: NVDA
    aliases:
      - Nvidia
      - NVIDIA
      - Blackwell
    ceos:
      - Jensen Huang
    sector: Semiconductors
```

正式信号引擎使用“宽筛候选 + 语境验证”流程：

```text
1. 确定性匹配先生成实体候选。
2. 高置信候选在本地直接通过：
   明确 ticker / cashtag / 交易所 ticker
   完整公司名
   多词品牌或产品短语
3. 需要语境判断的候选交给 DeepSeek 验证：
   Dell、Apple、United、Shell、Oracle 这类短公司名
   CEO / 创始人姓名
   发现层公司候选
4. 只有语境确认通过的候选，才能生成特朗普本人正式信号。
5. rejected 和 needs_review 候选会保留用于审计，但不会发送 Telegram 告警。
```

DeepSeek 只接收命中文本附近的短上下文和实体元数据。它判断当前这段话是否真的指向候选公司、品牌、ticker、CEO 或创始人，并且是否属于商业 / 公司语境。它不替代确定性实体匹配，只验证候选的具体语境。

对于加密资产候选，DeepSeek 或本地高置信规则需要确认文本确实指向监控中的加密资产、加密符号、稳定币术语或加密政策主题。语境确认通过后的加密资产信号，使用与 S/A 级特朗普本人公司信号相同的 Telegram 投递流程。

验证缓存和成本控制：

```text
缓存键：entity + ticker + match_text + match_type + prompt_version + context_hash。
默认上下文窗口：命中文本前后约 420 个字符。
默认每日验证上限：3000 次模型调用。
明确 ticker 和完整公司名使用本地高置信通过，不消耗模型调用。
白宫 / GovInfo 逐字稿被切成说话人片段后，只使用当前说话人的正文做匹配和验证；页面标题只能作为元数据和来源说明，不能单独触发“特朗普本人点名”。
```

短公司名和姓氏防护规则：

```text
短公司名本身也是有效公司 / 品牌名，但每一段具体文本都必须做语境确认。
当单词级别名在文本中实际表示人名姓氏、家族名、国家/地点、普通词或无关短语时，不应视为公司点名。
以下例子本身不应触发 Dell Technologies Inc. / DELL：
Michael and Susan Dell
Susan Dell
the Dell family

以下例子仍可触发：
DELL
NASDAQ: DELL
Dell Technologies
Dell computer
Buy Dell computers
```

前端面板包含“候选验证”页面，用于查看候选状态、验证器判断、置信度、原因、证据、来源和生成信号链接。信号详情页也会显示已通过候选的验证依据。

## 7. 说话人验证

### 7.1 Truth Social

```text
作者必须是 @realDonaldTrump。
```

### 7.2 白宫 Remarks

```text
说话人标签必须识别为特朗普，例如：
THE PRESIDENT
President Donald J. Trump
```

### 7.3 GovInfo CPD

```text
文件标题和正文必须表明这是特朗普讲话或总统声明。
```

### 7.4 视频来源

默认：

```text
仅视频元数据不足以触发正式告警。
```

如果使用转写：

```text
除非有官方文字稿或清晰视频证据支持，否则转写结果标记为 ASR 派生、待确认。
```

## 8. 转写策略

默认不使用实时直播转写。

只在高价值补漏场景下使用转写：

```text
1. 视频很可能包含特朗普讲话。
2. 观察名单中的公司或 CEO 与该视频相关。
3. 30-60 分钟后仍没有官方文字稿。
4. 系统有足够算力预算。
```

转写队列优先级：

```text
高：白宫活动，且观察名单公司在场或相关。
中：C-SPAN / PBS 视频，标题显示特朗普讲话且相关。
低：没有实体线索的一般视频。
```

## 9. 告警设计

目标渠道：

```text
Telegram
```

必需环境变量：

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Telegram 消息模板：

```text
[S 级｜特朗普本人直接点名] DELL / Dell Technologies Inc.

实体名称：Dell Technologies Inc.
股票代码：DELL
来源：Truth Social 公开接口
说话人：Donald J. Trump
验证状态：官方来源已确认
触发原因：特朗普本人提到了匹配实体。

内容片段：
去买一台戴尔……

链接：https://...

备注：公司/产品被点名不等于直接推荐股票，请结合上下文判断。
```

Telegram 告警中的内容片段优先使用中文翻译，不附带英文原文；如果翻译失败，则回退发送英文原文，确保告警内容不为空。实体名称和股票代码必须单独展示。

告警载荷：

```json
{
  "level": "S",
  "entity": "Dell",
  "ticker": "DELL",
  "speaker": "Donald J. Trump",
  "quote": "go out and buy a Dell...",
  "source": "whitehouse_remarks",
  "source_url": "...",
  "published_at": "...",
  "verification_status": "official_confirmed",
  "auxiliary_context": []
}
```

## 10. Linux 部署架构

推荐部署方式：

```text
Linux 云服务器 + Docker Compose
```

服务：

```text
app:
  采集器和信号引擎

worker:
  页面解析、补采、可选转写任务

scheduler:
  使用 APScheduler / Celery Beat / cron 执行周期任务

postgres:
  持久化数据库

redis:
  队列和去重缓存

notifier:
  Telegram 告警投递

web:
  用于查看系统运行状态的前端监控面板

api:
  前端面板使用的后端 API
```

简化 MVP 部署：

```text
单个 Python app + SQLite + APScheduler + 轻量前端监控面板
```

MVP 后续可迁移到 Postgres 和 Redis。

运行维护：

```text
SQLite 备份默认写入 /app/runtime/backups。
备份默认保留 14 天。
采集任务历史默认保留 30 天。
发现候选日志默认保留 30 天。
```

## 11. 前端监控面板

系统需要一个 Web 面板，让操作者不用手动读服务器日志，也能看到程序正在做什么。

这个面板用于可观测性和运维，不是营销页面。

### 11.1 面板目标

面板需要回答：

```text
系统是否正在运行？
哪些采集器健康？
系统最近采集到了什么？
哪些实体在观察名单中？
生成了哪些正式信号？
哪些 Telegram 告警已经发送？
哪些任务失败了？
每个信号附带了哪些证据？
```

### 11.2 推荐前端技术栈

推荐 MVP：

```text
FastAPI 后端 + 服务端渲染 HTML 或 React/Vite 前端
```

快速实现优先：

```text
FastAPI
Jinja2 templates 或 React
HTMX 可选
Tailwind 可选
SQLite/Postgres
```

如果需要更丰富的面板：

```text
React + Vite + TypeScript
FastAPI JSON API
```

### 11.3 面板页面

#### Overview

展示系统整体健康状态：

```text
采集器状态
最近一次成功运行时间
最近一次错误时间
今日生成信号数
今日 Telegram 告警数
观察名单实体数量
待确认信号数量
```

#### Collectors

每个采集器一行：

```text
Truth Social official public API
Truth Social third-party API
Truth Social official page
WhiteHouse sitemap
WhiteHouse remarks
GovInfo CPD
Federal Register
SEC EDGAR
YouTube RSS
Market data
```

字段：

```text
status
last_run_at
next_run_at
last_success_at
last_error_at
last_error_message
items_collected_24h
average_duration_ms
```

#### Raw Items

展示最近采集到的原始内容：

```text
source
title
url
published_at
collected_at
matched_entities
processing_status
```

原始内容详情页应展示：

```text
来源元数据
采集到的全文
匹配记录
关联信号
原始 JSON payload
来源链接
```

筛选：

```text
source
date range
entity
processed / unprocessed / failed
```

#### Signals

展示正式信号和候选信号：

```text
level
entity
ticker
speaker
quote
source
verification_status
published_at
created_at
telegram_status
```

信号详情页展示：

```text
完整原文
匹配到的实体
规则为什么触发
来源链接
辅助上下文
证据快照
Telegram 投递结果
```

#### Discovery

展示由 SEC 公司词典在特朗普本人来源中发现的新上市公司：

```text
company
ticker
status
signal_count
latest_signal
latest_quote
first_seen_at
last_seen_at
是否已在实体库
```

操作：

```text
确认到实体库
确认前编辑 company / ticker
添加 aliases
添加 CEO names
添加 sector
忽略误报
恢复已忽略项目
运行手动发现测试文本
重处理历史特朗普本人原始内容
查看候选日志和跳过原因
```

历史重处理不应自动发送 Telegram 告警。它只更新发现候选、观察名单和信号，供操作者复核。

手动测试输入只写候选日志，不创建正式信号，也不发送 Telegram 告警。

发现层误报防护规则：

```text
不要接受普通单词级公司名发现匹配。
保留 "Hello Group"、"Palantir Technologies" 这类多词公司名匹配。
保留 "$MOMO"、"NASDAQ: MOMO" 这类明确 ticker 证据。
同一个 ticker 优先保留最长的公司名命中。
```

已实现的候选验证层：

```text
实体匹配先创建信号候选。
特朗普本人来源的候选使用 DeepSeek 和短上下文做语境验证。
只有验证 pass 才能创建特朗普本人正式信号。
reject 和 needs_review 候选会保留用于审计，不会发送 Telegram。
Dashboard 已提供“候选验证”页面，展示状态、原因、置信度、证据和生成信号链接。
发现层信号只有语境验证通过后才算有效发现。
DeepSeek 验证上线前产生的旧发现层数据会标记为 legacy_unvalidated，直到完成回填验证。
Dashboard 提供旧版发现层验证操作，会把历史发现层信号重新送入同一套候选验证器。
Telegram 会跳过未验证或已拒绝的发现层信号。
```

#### Watchlist

展示当前观察的公司和 CEO：

```text
company
ticker
aliases
CEO names
reason added
source that added it
first_seen_at
last_seen_at
status
```

操作：

```text
enable / disable / remove entity
add alias
add CEO
mark false positive
```

MVP 中，观察名单行支持直接从面板启用、禁用和移除。默认观察名单显示 active 和 disabled 项；ignored 和 removed 项需要通过状态筛选查看。实体编辑放在实体库页面处理。

#### Entity Blacklist

实体黑名单是独立页面，用于维护永久拦截项：

```text
entity
ticker
aliases
reason
status
updated_at
```

操作：

```text
add blacklist item
edit blacklist item
enable / disable blacklist item
```

#### Managed Entities

展示确定性匹配器使用的实体范围：

```text
company
ticker
aliases
CEO names
sector
status
updated_at
```

操作：

```text
add entity
edit company / ticker / aliases / CEO names / sector
enable / disable entity
```

#### Crypto Assets

展示加密资产匹配器使用的独立监控范围：

```text
asset
symbol
aliases
category
status
updated_at
```

操作：

```text
add crypto asset
edit asset / symbol / aliases / category
enable / disable crypto asset
```

#### Alerts

展示 Telegram 投递历史：

```text
signal id
Telegram chat id
message preview
sent_at
delivery status
error message
retry count
```

操作：

```text
resend alert
copy message
open source link
```

MVP 中，告警列表和信号详情页都支持重新发送 Telegram 告警。
后台每 5 分钟自动重试 telegram_status=failed 的 S/A 级特朗普本人信号，单条信号默认最多重试 3 次。翻译失败不算发送失败，消息会回退发送英文原文。

系统通知：

```text
采集器连续失败 3 次后发送 Telegram 管理告警。
同一次连续失败只告警一次，直到该采集器恢复成功后才会重新开始计数。
每日 08:30 北京时间发送过去 24 小时摘要。
摘要包含新增原始内容、信号数、正式信号、发现层信号、候选需复核、Telegram 成功/失败和当前采集器错误数。
```

#### Jobs and Logs

展示调度器和 worker 活动：

```text
job name
status
started_at
finished_at
duration
error
```

这个页面应清楚显示系统当前是空闲、采集中、处理中还是失败中。

#### Settings

MVP 阶段可编辑设置可以很少。敏感值不能完整展示。

可见：

```text
polling intervals
enabled collectors
Telegram configured: yes/no
GovInfo configured: yes/no
market data configured: yes/no
```

不要展示完整密钥：

```text
Telegram bot token
API keys
database URL password
server credentials
```

### 11.4 API 端点

推荐面板 API：

```text
GET /api/health
GET /api/collectors
GET /api/raw-items
GET /api/signals
GET /api/signals/{id}
GET /api/watchlist
GET /api/alerts
GET /api/jobs
GET /api/logs
POST /api/alerts/{id}/resend
POST /api/watchlist/{id}/disable
POST /api/watchlist/{id}/enable
POST /api/watchlist/{id}/aliases
```

### 11.5 认证与暴露方式

前端面板不能在没有认证的情况下直接暴露到公网。

推荐选项：

```text
方案 1：面板只绑定 localhost，通过 SSH tunnel 访问。
方案 2：放在 Caddy / Nginx 后面，开启 basic auth 和 HTTPS。
方案 3：使用 Cloudflare Tunnel 并启用访问控制。
```

推荐 MVP：

```text
容器内 FastAPI 监听 DASHBOARD_HOST:DASHBOARD_PORT，默认 0.0.0.0:8080。
宿主机 / 外网访问端口由 Docker 的 DASHBOARD_BIND_HOST:DASHBOARD_HOST_PORT 映射控制。

当前云服务器公开访问：

http://your-server-ip:18080

如果改为 SSH tunnel，则可以：

ssh -L 8080:127.0.0.1:18080 deploy@server-ip

然后本地打开：

http://127.0.0.1:8080
```

### 11.6 前端 MVP 范围

优先构建：

```text
Overview 页面
Collectors 状态页面
Recent raw items 页面
Signals 页面
Signal detail 页面
Telegram alerts 页面
```

暂缓：

```text
可编辑设置 UI
手动运行采集器按钮
复杂图表
角色权限控制
高级搜索
```

### 11.7 面板刷新频率

由于系统不要求秒级交易告警，面板刷新可以适度：

```text
Overview：每 15-30 秒
Collectors：每 30 秒
Signals：每 30-60 秒
Raw items：手动刷新或每 60 秒
Logs：手动刷新
```

## 12. 推荐项目结构

```text
trump-signal-monitor/
  app/
    api/
      routes.py
      schemas.py
    collectors/
      truthsocial.py
      whitehouse_sitemap.py
      youtube.py
      govinfo.py
      federal_register.py
      sec_edgar.py
    parsers/
      whitehouse.py
      govinfo.py
      truthsocial.py
    engine/
      entity_matcher.py
      signal_rules.py
      scoring.py
    notifiers/
      telegram.py
      email.py
    storage/
      models.py
      migrations/
    web/
      templates/
      static/
  data/
    entities.yaml
    ceos.yaml
    tickers.yaml
  frontend/
    package.json
    src/
  docker-compose.yml
  .env.example
  README.md
```

如果使用服务端渲染 HTML，`frontend/` 目录可以省略。

## 13. 数据库表

核心表：

```text
sources
raw_items
entities
entity_mentions
watchlist
signals
alerts
evidence_snapshots
collector_runs
jobs
```

重要 signal 字段：

```text
id
source
source_url
speaker
is_trump_personal_signal
entity
ticker
signal_level
quote
published_at
collected_at
verification_status
evidence_json
```

Collector run 字段：

```text
id
collector_name
status
started_at
finished_at
duration_ms
items_found
items_created
error_message
```

Alert 字段：

```text
id
signal_id
channel
recipient
message_preview
status
sent_at
error_message
retry_count
```

## 14. 轮询计划

推荐频率：

```text
Truth Social 官方公开接口：每 1 分钟
Truth Social 第三方 API：每 1 分钟
Truth Social 官方页面：每 2-3 分钟
WhiteHouse sitemap：每 3-5 分钟
WhiteHouse remarks/releases/fact-sheets：每 5 分钟
YouTube RSS：每 5 分钟
GovInfo CPD：每 15-30 分钟
Federal Register：每 15-30 分钟
SEC EDGAR 观察名单公司：每 1-5 分钟
Telegram 失败自动重试：每 5 分钟
采集器连续失败检查：每 5 分钟
每日摘要：每天北京时间 08:30
市场数据：每 1-5 分钟
数据库备份：每天北京时间 03:30
运行数据保留清理：每天北京时间 04:00
```

## 15. 环境变量

```env
APP_ENV=production
DATABASE_URL=
REDIS_URL=

TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

GOVINFO_API_KEY=
SEC_USER_AGENT=trump-signal-monitor contact@example.com

TRUTHSOCIAL_THIRD_PARTY_API_KEY=
TRUTHSOCIAL_THIRD_PARTY_API_BASE_URL=

YOUTUBE_API_KEY=
MARKET_DATA_API_KEY=
MARKET_DATA_PROVIDER=stooq
MARKET_DATA_BASE_URL=https://stooq.com/q/l/
MARKET_DATA_MOVE_THRESHOLD_PCT=3.0
MARKET_DATA_VOLUME_THRESHOLD=5000000
BACKUP_DIR=/app/runtime/backups
BACKUP_RETENTION_DAYS=14
COLLECTOR_RUN_RETENTION_DAYS=30
DISCOVERY_LOG_RETENTION_DAYS=30

TRANSLATION_PROVIDER=deepseek
TRANSLATION_API_BASE_URL=https://api.deepseek.com
TRANSLATION_API_KEY=
DEEPSEEK_API_KEY=
TRANSLATION_MODEL=deepseek-v4-flash

DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=8080
DASHBOARD_BIND_HOST=0.0.0.0
DASHBOARD_HOST_PORT=18080
DASHBOARD_BASIC_AUTH_USER=
DASHBOARD_BASIC_AUTH_PASSWORD=
```

说明：`DASHBOARD_PORT=8080` 是容器内应用端口；`DASHBOARD_HOST_PORT=18080` 是服务器宿主机 / 外网访问端口。

## 16. MVP 范围

优先构建：

```text
1. Truth Social 官方页面 + 第三方 API adapter 框架
2. WhiteHouse sitemap collector
3. WhiteHouse remarks / releases / fact-sheets parser
4. GovInfo CPD collector
5. SEC EDGAR collector
6. 确定性的公司 / CEO / ticker 匹配
7. Telegram notifier
8. SQLite 或 Postgres 持久化
9. Docker Compose 部署
10. 前端 Dashboard overview 和状态页面
11. 原始内容详情页
12. 信号详情页，展示原始内容、证据快照和投递历史
13. 实体库新增 / 编辑 / 启用 / 禁用
14. 观察名单启用 / 禁用
15. Dashboard 中重新发送 Telegram 告警
16. SEC 目标列表从 active 实体库和观察名单 ticker 读取
17. 基于 SEC 公司词典的特朗普本人内容新实体发现层
18. 原始内容 / 信号证据快照存储和详情页展示
19. Telegram 失败自动重试
20. 采集器连续失败 Telegram 管理告警
21. 每日 Telegram 摘要
22. 市场数据辅助采集器、行情快照和 Dashboard 市场数据页面
23. Dashboard POST 操作 CSRF 保护
24. 错误信息入库和展示前脱敏
25. 每日 SQLite 备份和运行数据保留清理
```

暂缓：

```text
1. 实时直播转写
2. 完整视频 ASR pipeline
3. LLM 语境分类器
4. 期权流监控
5. 高级市场反应评分
6. 高级 Dashboard 图表和分析
```

## 17. 开发计划

Phase 1：本地 MVP

```text
创建项目骨架。
实现存储。
实现实体匹配。
实现 WhiteHouse sitemap collector。
实现 Truth Social adapter interface。
实现 Telegram notifier。
实现 Dashboard overview 页面。
实现 collectors 和 signals 页面。
用历史 Dell 示例测试。
```

Phase 2：官方确认来源

```text
加入 GovInfo API collector。
加入 Federal Register API collector。
加入 SEC EDGAR collector。
先将 SEC EDGAR 限制到重要表格：8-K、Forms 3/4/5、SC 13D、SC 13G。
加入 evidence snapshot storage。
加入 signal detail 页面。
加入 alerts 页面。
加入 raw item detail 页面。
加入 Dashboard 告警重发、实体和观察名单启停流程。
```

Phase 3：云服务器部署

```text
创建 Docker Compose。
创建 .env.example。
部署到 Linux 云服务器。
运行 scheduler。
启用 Telegram alerts。
加入日志和 health checks。
通过 SSH tunnel 或带认证的反向代理暴露 Dashboard。
```

Phase 4：增强功能

```text
加入 YouTube RSS。
加入可选转写队列。
加入市场数据供应商。
加入每日摘要报告。
加入语境分类器。
加入更丰富的 Dashboard 筛选和图表。
```

## 18. 安全说明

不要在聊天里分享 root 密码。

推荐部署访问方式：

```text
SSH key + 临时 deploy 用户
```

推荐服务器用户：

```bash
adduser deploy
usermod -aG docker deploy
```

只在以下位置存储密钥：

```text
.env
server secret manager
CI/CD secret store
```

不要提交真实 API key、Telegram token 或服务器密码。

Dashboard 安全：

```text
不要在没有认证的情况下把 Dashboard 暴露到公网。
MVP 优先使用 localhost 绑定 + SSH tunnel。
如果通过域名暴露，必须使用 HTTPS 和 basic auth / access control。
UI 中不要展示完整 API key 或 Telegram token。
Dashboard 的 POST 操作必须携带 CSRF token。
错误信息写入 SQLite 或展示到 Dashboard 前必须脱敏。
```

## 19. 最终运行逻辑

```text
每分钟：
  检查 Truth Social。

每 3-5 分钟：
  检查 WhiteHouse sitemap 并解析新的官方页面。

每 15-30 分钟：
  检查 GovInfo 和 Federal Register。

每 1-5 分钟：
  检查观察名单公司的 SEC 披露。

当白宫辅助来源点名公司：
  将实体加入观察名单。

当特朗普本人点名公司 / 品牌 / CEO / ticker：
  创建正式信号。
  发送 Telegram 告警。
  保存证据。

当后续出现官方确认：
  将证据附加到已有信号。

持续：
  更新 Dashboard 表格，让操作者看到采集器、原始内容、信号、告警和错误。
```
