# 会员空间平台 · 商机看板接口（S3-MATCH-036）

一个只读聚合接口 `GET /api/opps/board`，把需求条目、AI 匹配运行、商机三类对象
按阶段折成五列看板，每张卡片带 SLA 状态、剩余倒计时与下一步建议。接口面向
React 工作台，不包含任何前端页面代码。

本仓库只使用虚构数据（企业简称、需求标题均为编造），不包含客户名称、真实
个人信息或联系方式字段。

## 五列映射

| 列 key | 列名 | 数据来源 | card_type |
| --- | --- | --- | --- |
| pending_review | 需求发布 | demand_items.status = pending_review | item |
| ai_match | AI 匹配 | match_runs.status = awaiting_review 且 pending_candidate_count > 0 | match_run |
| employee_followup | 员工跟进 | opportunities.stage = following | opportunity |
| offline_meet | 线下对接 | opportunities.stage = offline | opportunity |
| deal | 成交记录 | opportunities.stage in (won, closed) | opportunity |

卡片固定字段：`card_type`、`id`、`column`、`title`、`company_a`/`company_b`、
`owner`、`stage_entered_at`、`stage_dwell_seconds`、`sla_status`、
`sla_deadline`、`sla_remaining_seconds`、`next_action`，以及可选的
`demand_type`、`origin`、`candidate_count`。`next_action` 是按列的固定文案，
集中在 `app/services/board.py` 的 `NEXT_ACTION` 常量表。

SLA 判定：剩余秒数 < 0 为 `overdue`；0 到 4 小时（含边界）为 `due_soon`；
其余为 `on_time`。倒计时为负表示已经超时。

## 技术栈

- Python 3.11+、FastAPI 0.115、SQLAlchemy 2.0（2.0 风格声明式映射）
- PostgreSQL 16、Alembic 1.13、psycopg 3
- pytest 8 + httpx TestClient

## 目录结构

~~~
app/
  config.py           只从环境变量读取配置，缺失即 ConfigError
  db.py               engine / session
  models.py           demand_items、match_runs、opportunities
  identity.py         X-Agent-Token 的 HMAC 校验与角色解析
  api.py              GET /api/opps/board
  schemas.py          Pydantic 响应模型
  services/board.py   五列聚合、SLA、keyset 游标
  seed.py             1 万条量级的虚构数据生成器
  main.py             ASGI 入口（导入即校验配置）
alembic/versions/0001_board_schema.py
scripts/bench_board.py   基准脚本（写 docs/checks/bench-board.log）
scripts/seed_demo.py     小规模演示数据
tests/                   47 条用例
docs/checks/             基准与查询计划证据
~~~

## 配置（只从环境变量读取）

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| DATABASE_URL | 是 | PostgreSQL 16 连接串，形如 `postgresql+psycopg://user:pass@host:5432/db` |
| IDENTITY_SIGNING_KEY | 是 | S2-IAM 共享的 HMAC 密钥，至少 32 字符 |

两个变量都没有默认值。缺失、格式不对或密钥过短时，`app.config.load_settings`
抛 `ConfigError`，`app.main.create_app` 在启动阶段就会失败，不会带病提供服务。
密钥只从环境读取，不落盘、不进日志、不写进仓库。

## 初始化与运行

~~~powershell
$env:DATABASE_URL = 'postgresql+psycopg://<user>:<password>@<db-host>:5432/clawhunt2065'
$env:IDENTITY_SIGNING_KEY = '<32+ character shared key>'

python -m alembic upgrade head
python scripts/seed_demo.py
uvicorn app.main:app --host <bind-address> --port 8000
~~~

小规模演示数据（60 条需求 / 30 次匹配 / 120 条商机）用于手工联调；
1 万条基准数据由 `scripts/bench_board.py` 自己生成并写入独立基准库。

## 身份与数据范围

请求头：

~~~
X-Agent-Token: <agent_id>.<role>.<unix_ts>.<hex_hmac>
X-Org-Id:      <uuid>
X-Site-Id:     <uuid>
~~~

签名算法：`hmac_sha256(IDENTITY_SIGNING_KEY, f"{agent_id}|{role}|{ts}")` 的十六进制
小写摘要，签名比较用 `hmac.compare_digest`，时间戳允许 ±300 秒。角色写在签名
载荷里，客户端无法只改角色提权。

角色与范围：

- `member_manager`：只看 `owner_agent_id` 等于自己的卡片；查询参数 `owner` 指向
  别人时返回 403 `scope_forbidden`。
- `opp_manager` / `supervisor`：看本 `site_id` 全部卡片，可再用 `owner` 过滤。
- 其它角色：403 `role_not_allowed`。
- 旧明文头 `X-Role` / `X-Agent-Id` 一律 403 `legacy_identity_header`，避免历史上
  的明文信任路径残留。

多租户：`X-Org-Id` / `X-Site-Id` 缺失或非 UUID 返回 422；查询参数 `site_id` 与
请求头不一致返回 404（不是 403），接口为只读，跨租户请求零写入。

## 接口

~~~http
GET /api/opps/board?site_id=&owner=&demand_type=&origin=
~~~

- `site_id` 可选，必须与 `X-Site-Id` 相同；不一致按 404 处理。
- `owner`、`demand_type`、`origin` 可选；后两个对所有列生效，商机列通过
  `demand_id` 半连接回需求表。
- 每列默认 20 条，独立游标。分页参数形如
  `cursor=deal:<token>&cursor=ai_match:<token>`，一个列只允许一个游标；游标串列
  或格式非法返回 422 `invalid_cursor`。

响应（截断）：

~~~json
{
  "generated_at": "2026-12-03T02:00:00+00:00",
  "scope": {"org_id": "...", "site_id": "...", "role": "supervisor", "agent_id": "agent-7001"},
  "columns": [
    {
      "key": "employee_followup",
      "title": "员工跟进",
      "card_type": "opportunity",
      "total": 2500,
      "limit": 20,
      "items": [
        {
          "card_type": "opportunity",
          "id": "...",
          "column": "employee_followup",
          "title": "北辰智造 × 云舟数据 资源对接",
          "company_a": "北辰智造",
          "company_b": "云舟数据",
          "owner": "agent-7001",
          "stage_entered_at": "2026-12-02T20:00:00+00:00",
          "stage_dwell_seconds": 21600,
          "sla_status": "due_soon",
          "sla_deadline": "2026-12-03T03:00:00+00:00",
          "sla_remaining_seconds": 3600,
          "next_action": "24 小时内完成首次触达并回填跟进纪要。",
          "demand_type": null,
          "origin": null,
          "candidate_count": null
        }
      ],
      "next_cursor": "..."
    }
  ]
}
~~~

## 排序与游标

每列按 SLA 紧急程度排序：`overdue` → `due_soon` → `on_time`，同段内剩余秒数
升序，再按 `id` 升序。由于 SLA 分段完全由「截止时间相对当前时刻的位置」决定，
上面的顺序与 `ORDER BY sla_deadline ASC, id ASC` 完全等价；游标取
`(priority_rank, sla_deadline, id)` 三要素，SQL 侧用
`(sla_deadline, id) > (:deadline, :id)` 的 keyset 谓词，不产生 OFFSET 深翻。
`overdue` 段内截止时间越早越靠前，语义上就是「越紧急越靠前」。

游标是 base64url 编码的 JSON（列 key、截止时间、id、当时的 rank）。插入更早
截止的新数据时，翻页结果以游标时刻为准，新数据出现在后续刷新后的第一页。

## 查询优化

三个业务表都带 `deleted_at` 软删除过滤和租户列，索引按「过滤 + 排序」联合设计：

- `ix_demand_scope (org_id, site_id, status, sla_deadline)`
- `ix_demand_owner (org_id, owner_agent_id, status)`
- `ix_match_scope (org_id, site_id, status, sla_deadline)`
- `ix_match_owner (org_id, owner_agent_id, status)`
- `ix_opp_scope (org_id, site_id, stage, sla_deadline)`
- `ix_opp_owner (org_id, owner_agent_id, stage)`
- `ix_opp_site_deadline (org_id, site_id, sla_deadline)`（成交列跨 won/closed 两个阶段）

每列的过滤列 + `sla_deadline` 与索引前缀一致，排序可直接沿索引读取；同 deadline
的少量行由 `id` 做增量排序（Incremental Sort），不会全表排序。1 万条数据下
单列分页查询的执行时间在亚毫秒级，证据见 `docs/checks/query-plan.log`。

## 基准

~~~powershell
$env:DATABASE_URL = 'postgresql+psycopg://<user>@<bench-host>:5432/clawhunt2065'
$env:IDENTITY_SIGNING_KEY = '<key>'
python scripts/bench_board.py --requests 200
~~~

脚本会清空基准库、写入 4000 条需求 / 2500 次匹配 / 10000 条商机，预热 20 次后
串行发起 200 次请求（走完整 ASGI 栈：鉴权、SQL、序列化），把 p50 / p95 / max
写进 `docs/checks/bench-board.log`。2026-12-03 实测 p50 = 61.55 ms、
p95 = 92.02 ms、max = 147.14 ms，P95 预算 500 ms，gate = PASS。

## 测试

测试库必须是独立库（库名以 `_test` 结尾），conftest 会拒绝在其它库上跑破坏性
用例：

~~~powershell
$env:DATABASE_URL = 'postgresql+psycopg://<user>@<test-host>:5432/clawhunt2065_test'
$env:IDENTITY_SIGNING_KEY = '<key>'
python -m pytest -q
~~~

当前 47 条用例覆盖：五列数据来源与 card_type 对照、三种角色的数据范围、越权
owner 参数、租户隔离、SLA 三段的边界与段内顺序、复合游标的翻页与非法游标、
签名身份（缺 token、伪造签名、过期、未知角色、明文旧头）、迁移往返与索引存在
性、基准日志门禁，以及「分页 SQL 带 LIMIT 且无 OFFSET」的运行时断言。

## 与其它工单的对接点

- S2-IAM 负责签发 `X-Agent-Token` 并维护 agent → role 映射；本仓库只校验签名与
  角色，不实现登录。联调时用 `app.identity.build_token` 生成测试 token。
- 需求、匹配、商机三张表在本单内自建，后续由对应工单写入；看板只读，不产生
  状态变更。
- 企业简称、需求标题全部来自 `app/seed.py` 的虚构词表，不接入任何真实企业数据。

## 已知边界

- 每列返回 `total`，因此一次请求会在每列上多一条 count 查询；1 万条量级下
  仍在预算内，数据量继续增长时可改为异步预聚合。
- 游标翻页期间若有更早截止的新卡片插入，需要重新拉第一页才能看到它（keyset
  分页的固有语义）。
- 看板不缓存；如后续 QPS 升高，可在网关层对相同 `(org, site, role, owner, 过滤, 游标)`
  做短 TTL 缓存。
