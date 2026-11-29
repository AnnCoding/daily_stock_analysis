# 趋势动物 (TrendTrader) 选股机器人接入说明

本项目接入第三方「趋势动物」趋势交易 API，做成一个**独立的定时选股机器人**：每个 A 股交易日扫描「温转热 A 股」组合成分，按全局强度筛选，附所属板块温度强度，状态变化时经**独立飞书 webhook** 推送。

> ⚠️ 趋势动物指标仅供参考，不构成投资建议，交易盈亏由用户自行承担。

---

## 1. 工作流程

```
每个 A 股交易日 17:30（数据约 16:36 更新后）
  ├─ getUpdateStatus           确认 A 股 asOfDate
  ├─ getComponentTicker(622466) 取「温转热(A股)」组合成分（实测 17 只）
  ├─ getTickerSnapshot          取成分的 强度+温度+板块归属
  │      └─ 筛 strength≥阈值 → 按强度降序取前 N（默认 20）
  ├─ getTickerSnapshot          去重板块取 温度+强度
  ├─ diff vs 历史选股池          新增/移除（SQLite）
  └─ 首次或有变化 → 飞书 webhook 推送；无标的/无变化 → 如实说明或不打扰
```

关键代码：

- 客户端：`src/services/trendtrader_client.py`
- 扫描/diff：`src/services/trend_pool_scanner.py`
- 调度/推送文案：`src/services/trend_pool_scheduler.py`
- 飞书推送：`src/notification_sender/trend_feishu_sender.py`
- 存储：`src/storage.py` 的 `TrendPoolDaily` 模型与 `save/get_trend_pool_daily`
- 注册：`main.py`（`if start_serve and trendtrader_enabled`）

## 2. 为什么这样设计（成本）

全 A 约 5600 只，逐只拉截面筛选约 56 元/次，远超余额，**不可行**。
实测发现「温转热」是趋势动物的**预置组合**（`assetCategory="资产组合"`）：

| 组合         | tmId       | 说明                       |
| ------------ | ---------- | -------------------------- |
| 温转热(A股)  | **622466** | 默认选股池来源（约 17 只） |
| 温转热(全集) | 624503     | —                          |
| 温转热(美股) | 622460     | —                          |

通过 `getComponentTicker` 取组合成分再筛选，单次成本压到 **~0.44 元**。

## 3. 计费（以 `getSnapshotColumnBilling` 实时返回为准）

> ⚠️ `getApiDocIntro` 的计费概要已过时；**真源是 `getSnapshotColumnBilling`**（免费接口）。

实测单价（元/行）：

| 等级   | 单价  | 代表字段                                                                                  |
| ------ | ----- | ----------------------------------------------------------------------------------------- |
| free   | 0     | tmId, asset, tickerName, tickerSymbol, asOfDate                                           |
| low    | 0.001 | **industryTmId, industryName**, tradableFlag, constituentCount                            |
| median | 0.002 | priceIndex, marketCap, return*, amount*                                                   |
| high   | 0.004 | **trendTemperatureCurr, trendStrengthGlobalCurr, trendStrengthLocalCurr, trendPhaseCurr** |

接口级：

- `getComponentTicker`：0.1 元/次 + **0.005 元/行**（组合榜单成分）
- `searchTicker`：0.01 元/次
- `getUpdateStatus` / `getSnapshotColumnBilling` / `getAccountBalance`：免费
- 命中缓存不计费（`getComponentTicker`、`getTickerSnapshot` 有缓存，当天重复免费）

单次扫描（17 只成分 + 11 板块）≈ `0.185 + 0.170 + 0.088` ≈ **0.44 元**（缓存命中后更低）。

## 4. 字段语义

| 字段                            | 含义                               | 用途                       |
| ------------------------------- | ---------------------------------- | -------------------------- |
| `trendTemperatureCurr`          | 温度档位词（沸/热/温/平/凉/寒/冻） | 展示                       |
| `trendStrengthGlobalCurr`       | 全局强度 0-100（跨资产比较）       | **默认筛选用**（有区分度） |
| `trendStrengthLocalCurr`        | 局部强度 0-100（同资产内）         | 池内天然 ≥96，无区分度     |
| `trendPhaseCurr`                | 趋势节气词（立夏/夏至…）           | 展示                       |
| `industryTmId` / `industryName` | 所属行业板块 tmId / 名称           | 取板块温度强度             |

> 「温转热」条件由组合本身隐含，无需再判温度。

## 5. 配置（`.env`）

```ini
# 趋势动物 API（默认关闭）
TRENDTRADER_API_KEY=你的 apiKey
TRENDTRADER_ENABLED=true
# TRENDTRADER_BASE_URL=https://www.trendtrader.cn/apiData/data
# TRENDTRADER_HOT_POOL_TMID=622466
# TRENDTRADER_STRENGTH_FIELD=trendStrengthGlobalCurr
# TRENDTRADER_STRENGTH_THRESHOLD=90.0
# TRENDTRADER_POOL_MAX_SIZE=20
# TRENDTRADER_SHOW_SECTOR=true
# TRENDTRADER_SCAN_TIME=17:30
# TRENDTRADER_BALANCE_WARN_THRESHOLD=2.0

# 推送：独立飞书自定义机器人 webhook（在飞书群「添加自定义机器人」即得）
TREND_FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxxx
# TREND_FEISHU_WEBHOOK_SECRET=
# TREND_FEISHU_WEBHOOK_KEYWORD=
```

## 6. 飞书 webhook 配置步骤

1. 在要接收推送的飞书群里：设置 → 群机器人 → **添加自定义机器人**。
2. 复制得到的 webhook URL（形如 `https://open.feishu.cn/open-apis/bot/v2/hook/...`）。
3. （可选）安全设置里配置「加签」或「关键词」，对应 `TREND_FEISHU_WEBHOOK_SECRET` / `TREND_FEISHU_WEBHOOK_KEYWORD`。
4. 把 URL 填入本地 `.env` 的 `TREND_FEISHU_WEBHOOK_URL`（**勿提交到仓库**）。

> 这是「自定义机器人 webhook」，与日常分析用的飞书 bot / webhook 互不干扰。

## 7. 推送策略

- **首次运行**（无历史池）：全量推送，标注「首次推送」。
- **有状态变化**（新增/移除）：推送，列出 🟢 新进 / 🔴 移出。
- **无变化**：不打扰（仅写库）。
- **无满足条件标的**：如实说明「今日无满足条件的标的（组合共 N 只）」，**不编造**。
- **池上限**：候选数超过 `TRENDTRADER_POOL_MAX_SIZE`（默认 20）时按强度取前 N，文案注明「候选 X 只，按强度取前 N」。
- **余额护栏**：余额低于 `TRENDTRADER_BALANCE_WARN_THRESHOLD`（默认 2 元）时暂停扫描并发告警。

## 8. 推送示例

```
🔥 温转热A股选股池  2026-07-22（数据日）
全局强度 ≥ 90，共 16 只（较 2026-07-21 🟢+2 🔴-1）
🟢 新进：天目药业、星宸科技
🔴 移出：XXX

长江电力 600900.SH  热｜全局强度 96.0
  └ 电力板块：平｜全局强度 84.9
天目药业 600671.SH  热｜全局强度 94.9
  └ 中药板块：平｜全局强度 90.9
…
⚠️ 仅供参考，不构成投资建议，盈亏自负
```

## 9. 排障

| 现象         | 排查                                                                                                                      |
| ------------ | ------------------------------------------------------------------------------------------------------------------------- |
| 不推送       | 检查 `TRENDTRADER_ENABLED=true`、`TREND_FEISHU_WEBHOOK_URL` 已填、当天为 A 股交易日且到 `SCAN_TIME`；看日志 `[TrendPool]` |
| 推送未变化   | 设计如此：状态无变化不打扰，仅写库                                                                                        |
| 余额告警     | 充值或调高 `TRENDTRADER_BALANCE_WARN_THRESHOLD`                                                                           |
| 计费不符     | 以 `getAccountBalance?viewLevel=ledger` 实际扣费为准                                                                      |
| 接口偶发失败 | 内置 tenacity 重试 + 失败降级，单次失败不拖垮主服务                                                                       |

## 10. 手动触发

调度器自动在交易日 17:30 跑。如需手动验证：

```python
from src.services.trendtrader_client import TrendTraderClient
from src.services.trend_pool_scheduler import TrendPoolScheduler
TrendPoolScheduler().run_once()   # 扫描 + diff + 推送 + 写库
```
