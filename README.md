# 区块链与数字货币 · 作业一：图数据库 TuGraph 基本操作

- 课程：区块链与数字货币（2026 秋）
- 实验平台：TuGraph 4.5.0（Docker 运行时镜像 `tugraph/tugraph-runtime-ubuntu18.04:4.5.0`）
- 数据集：**Bitcoin OTC 场外交易信任网络**（Stanford SNAP `soc-sign-bitcoin-otc`）
- 说明：作业二将改用 Elliptic 交易数据集，两份作业使用不同数据集。

---

## 一、实验基础知识

### 1. 图数据库

图数据库用 **顶点（Vertex / Node）—边（Edge / Relationship）—属性（Property）** 三要素建模。顶点表示实体，边表示实体间关系，属性以键值对形式附着在顶点或边上。与关系数据库相比，图数据库把“关系”作为一等公民存储，对多跳关联、路径查找、社群发现等查询具有天然优势。TuGraph、Neo4j、NebulaGraph 等主流产品均采用属性图模型。

### 2. TuGraph

TuGraph 由蚂蚁集团与清华大学联合研发，支持 TB 级数据容量、低延迟查询与内置图分析算法，兼容 OpenCypher。其核心服务 `lgraph_server` 默认通过以下端口对外服务：

| 端口 | 用途 |
| --- | --- |
| 7070 | Web 管理界面与 RESTful API |
| 7687 | Bolt 协议（兼容 Neo4j 客户端） |
| 9090 | RPC / 监控服务 |

本实验使用 Docker 镜像快速部署，并通过 Web Browser 完成建模、导入与查询，同时用 REST API 做结果核验。

### 3. Cypher 查询语言

Cypher 是声明式图查询语言，关键字不区分大小写，标签、属性名与变量区分大小写。常用语法：

- 节点：`(n:Label {key: value})`
- 关系：`(a)-[r:REL]->(b)`
- 查询：`MATCH ... WHERE ... RETURN ...`
- 更新：`CREATE` / `SET` / `DELETE` / `REMOVE`
- 复杂查询：`WITH` 中间结果传递、`count/avg` 聚合、`ORDER BY`、`LIMIT`、变长路径 `[*..n]`

### 4. 数据集准备

本实验选用 Bitcoin OTC 数据集，记录比特币场外交易平台用户之间的信任评分，共 **35,592 条评分边**、**5,881 个用户节点**，时间跨度为 2010-11-09 至 2016-01-25。原始字段为 `src,dst,rating,time`：

- `src` / `dst`：评分发出者与接收者编号；
- `rating`：信任评分，取值 -10 至 10，正分表示正向信任，负分表示不信任；
- `time`：Unix 时间戳（秒，含小数），预处理时另存为可读的 UTC 日期时间字符串。

原始数据集中正评分 32,029 条、负评分 3,563 条，评分分布高度偏向正向，反映了场外交易信任网络的声誉机制特征。

预处理脚本 [`scripts/prepare_data.py`](scripts/prepare_data.py) 将压缩包拆成两份导入文件：

- `import/user.csv`：`uid` 一列，去重后的全部用户；
- `import/rates.csv`：`src,dst,rating,ts,datetime` 五列。

---

## 二、启动 TuGraph 平台

### 1. 启动步骤

本机 Windows 环境下使用 Docker Desktop 启动（实验室机房同法）。确认 Docker Engine 正常运行后，在 PowerShell / CMD 中依次执行：

```powershell
docker pull tugraph/tugraph-runtime-ubuntu18.04:4.5.0
docker run -d --name tugraph-demo `
  -p 7070:7070 -p 7687:7687 -p 9090:9090 `
  -v D:\tugraph-data:/var/lib/lgraph/data `
  -v D:\tugraph-log:/var/log/lgraph_log `
  tugraph/tugraph-runtime-ubuntu18.04:4.5.0 `
  lgraph_server -c /usr/local/etc/lgraph.json -d run --enable_plugin true
```

参数说明：`-d` 后台运行；`-p` 将容器内 7070/7687/9090 映射到宿主机；`-v` 挂载数据卷实现持久化；`--enable_plugin true` 启用图计算插件。

启动后在浏览器访问 `http://localhost:7070`，使用默认账号 `admin` / 密码 `73@TuGraph` 登录。若系统要求修改初始密码，按提示设置新密码后重新登录，进入 Cypher 工作台即表示登录成功。

> 本仓库使用 GitHub Actions 在 Linux 运行器中复现了同样的 Docker 启动流程，截图见 [`screenshots/02_login_success.png`](screenshots/02_login_success.png)。

### 2. 登录成功截图

![登录成功](screenshots/02_login_success.png)

---

## 三、图建模与数据导入

### 1. 图模型设计

| 元素 | 标签 | 属性 | 说明 |
| --- | --- | --- | --- |
| 顶点 | `User` | `uid` (INT64，主键) | Bitcoin OTC 平台用户 |
| 边 | `Rated` | `rating` (INT64)、`ts` (DOUBLE)、`datetime` (STRING) | `src` 用户对 `dst` 用户的信任评价，方向为评分发出者 → 接收者 |

建模逻辑：`User` 顶点的 `uid` 作为主键；`Rated` 边约束起止顶点均为 `User`，边属性同时保存原始评分、Unix 时间戳与可读时间，便于后续按时间窗做信任演化分析。

### 2. 导入配置

完整配置见 [`import/import.json`](import/import.json)。`schema` 段声明标签与属性类型，`files` 段按列顺序把 CSV 映射到属性；边文件用 `SRC_ID` / `DST_ID` 占位符引用顶点主键。

```json
{
  "schema": [
    { "label": "User", "type": "VERTEX", "primary": "uid",
      "properties": [{ "name": "uid", "type": "INT64" }] },
    { "label": "Rated", "type": "EDGE",
      "properties": [
        { "name": "rating", "type": "INT64" },
        { "name": "ts", "type": "DOUBLE" },
        { "name": "datetime", "type": "STRING" }
      ],
      "constraints": [["User", "User"]] }
  ],
  "files": [
    { "path": "user.csv", "header": 1, "format": "CSV", "label": "User",
      "columns": ["uid"] },
    { "path": "rates.csv", "header": 1, "format": "CSV", "label": "Rated",
      "SRC_ID": "User", "DST_ID": "User",
      "columns": ["SRC_ID", "DST_ID", "rating", "ts", "datetime"] }
  ]
}
```

### 3. 数据导入步骤

在 TuGraph Web 界面中，可通过「导入」模块选择对应 CSV 并映射列完成导入；本实验使用更高效的离线批量导入工具 `lgraph_import`，在宿主机执行：

```bash
docker run --rm \
  -v D:\tugraph-data:/var/lib/lgraph/data \
  -v D:\lab1\import:/import \
  tugraph/tugraph-runtime-ubuntu18.04:4.5.0 \
  bash -c "cd /import && lgraph_import -c import.json \
           --dir /var/lib/lgraph/data --graph default --overwrite true"
```

导入完成后重新启动服务，登录 Web 界面，在「建模」页可以看到 `User` 与 `Rated` 两个标签，说明 Schema 已建立；在「查询」页执行计数语句核对数据量。

### 4. 导入成功界面截图

![导入核验界面](screenshots/03_import_schema.png)

上图为 TuGraph 项目首页的 `default` 图概览，直接显示导入核验数据：**1 个顶点标签、5,881 个点、1 个边标签、35,592 条边**，与原始数据集统计完全一致，证明离线批量导入完整、无遗漏。

导入规模核验结果（详见 [`results/queries.json`](results/queries.json)）：

- `User` 顶点：**5,881** 个
- `Rated` 边：**35,592** 条

与原始数据集统计完全一致，说明导入完整、无遗漏。

---

## 四、Cypher 增删改查示例

### 1. 基础查询：按用户与属性过滤信任边

业务问题：查看用户 `uid=6` 给出的正向信任评价中评分最高的记录。

```cypher
MATCH (a:User)-[r:Rated]->(b:User)
WHERE r.rating > 0 AND a.uid = 6
RETURN a.uid AS src, b.uid AS dst, r.rating AS rating, r.datetime AS datetime
ORDER BY r.rating DESC
LIMIT 10;
```

语句要点：`MATCH` 用 `(a:User)-[r:Rated]->(b:User)` 匹配有向信任边；`WHERE` 同时约束边属性与顶点主键；`RETURN` 投影出业务可读字段并按评分降序排列。

真实查询结果：共返回 10 条记录，用户 6 给出的最高评分为 9（对象 2188，2013-03-21），其次为评分为 8 的多条记录（对象 856、1363、1 等）。可见该用户不仅给出高信任评分，且评价对象分散在多个不同用户上，属于网络中的活跃评价者。

结果分析：用户 6 是该数据集中最早活跃的用户之一，其评分以 4–9 分的正向评价为主，说明早期场外交易信任评价整体偏积极；高评分对象分布在多个用户，符合"声誉背书"行为的特征。完整结果见 [`results/queries.json`](results/queries.json) 的 `basic_edges` 字段。

![基础查询](screenshots/04_query_workbench.png)

### 2. 复杂查询：识别高声誉“意见领袖”

业务问题：在信任网络中，哪些用户既高频给出正向评价，又保持较高的平均评分？这类用户往往具备较强的声誉背书能力，是信任传播与虚假评价检测的重点对象。

```cypher
MATCH (a:User)-[r:Rated]->(b:User)
WHERE r.rating > 0
WITH a, count(DISTINCT b) AS trusted_users, avg(r.rating) AS avg_rating
WHERE trusted_users >= 20 AND avg_rating >= 5
RETURN a.uid AS uid, trusted_users, avg_rating
ORDER BY trusted_users DESC, avg_rating DESC
LIMIT 10;
```

语句要点：`WITH` 把第一步匹配结果按 `a` 隐式分组，计算去重后的被信任用户数与平均评分；第二个 `WHERE` 对聚合结果过滤；最后排序限量。Cypher 没有显式 `GROUP BY`，分组由聚合函数自动触发。

真实查询结果：筛选出 **用户 3744**——他向 20 个不同对象给出了好评，平均评分高达 **10 分（满分）**。这是全网络中"高频且满分背书"特征最突出的用户。

结果分析：用户 3744 满足"正向评价对象 ≥20 人且平均分 ≥5"的严格条件，且平均分达到满分 10，说明其背书行为极为一致和极端。在真实风控场景中，这类"从不给差评、只给满分"的高活跃账号需要重点监控：正常的声誉评价通常会有波动，而持续满分背书可能是"刷信誉"团伙核心账号的信号，也可能是平台早期最具公信力的中介。结合其评价对象的时间分布与网络社群结构，可以进一步判定其性质。这正体现了图数据库在反洗钱、异常交易识别中的价值——用 `WITH` + 聚合即可从 3.5 万条边中快速锁定可疑账号。

补充观察：评分分布查询（`rating_dist`）显示正向评分占绝对多数（评分为 1 的有 20,048 条、评分为 2 的有 5,562 条），而极端负评（-10）也有 2,413 条，呈现"两极化"特征——绝大多数交易获得信任，少数严重失信行为被明确标记。这与场外交易依赖声誉机制、正负评价分化的业务现实一致。所有原始数值见 [`results/queries.json`](results/queries.json)。

### 3. 增删改语句

仓库另附 [`cypher/crud.cypher`](cypher/crud.cypher)，演示 `CREATE` 插入测试节点、`SET` 添加属性、`DELETE` 删除节点，形成完整的增删改查闭环。

---

## 五、实验总结

本次实验完成了 TuGraph 图数据库的 Docker 部署、属性图建模、CSV 批量导入与 Cypher 查询。通过 Bitcoin OTC 数据集，将“用户—信任评价”关系抽象为 `User` 顶点与 `Rated` 边，并用计数查询核验导入完整性，用聚合查询从信任网络中提取高声誉节点。实验表明，图模型能够直观表达场外交易中的声誉关系，Cypher 的 `WITH` + 聚合写法适合做多阶段风控指标计算，为后续作业二中的图算法分析打下基础。

---

## 六、仓库文件说明

| 路径 | 内容 |
| --- | --- |
| `README.md` | 实验报告 |
| `import/import.json` | TuGraph 导入配置 |
| `import/user.csv` / `import/rates.csv` | 预处理后的导入数据 |
| `scripts/prepare_data.py` | 从原始 gz 生成导入 CSV |
| `scripts/run_queries.py` | CI 中执行查询并抓取截图 |
| `cypher/*.cypher` | 基础、复杂与增删改语句 |
| `results/queries.json` | TuGraph REST API 返回的真实查询结果 |
| `screenshots/*.png` | CI 自动抓取的 5 张 TuGraph Web 界面截图 |
| `.github/workflows/run_lab.yml` | 一键复现实验的 GitHub Actions 工作流 |

## 七、实验截图索引

本仓库全部截图均由 GitHub Actions 在云端启动真实 TuGraph 服务后自动抓取，非手工绘制：

| 截图 | 内容 | 证明的实验环节 |
| --- | --- | --- |
| [`01_login_page.png`](screenshots/01_login_page.png) | TuGraph Browser 登录页（Bolt 地址、账号、密码） | 平台启动成功，7070 Web 与 7687 Bolt 端口可用 |
| [`02_login_success.png`](screenshots/02_login_success.png) | 登录成功、默认密码安全提示 | 使用 `admin` 账号登录 TuGraph 成功 |
| [`03_import_schema.png`](screenshots/03_import_schema.png) | `default` 图概览：5,881 点 / 35,592 边 | 数据导入完整，图规模与数据集一致 |
| [`04_query_workbench.png`](screenshots/04_query_workbench.png) | 语句查询工作台、Cypher 编辑器、User 标签 | TuGraph 图查询功能可用 |
| [`05_query_result.png`](screenshots/05_query_result.png) | 执行 `MATCH (a:User)-[r:Rated]->...` 语句，显示「执行结果 成功」 | Cypher 查询在 Web 界面执行成功 |

> 说明：聚合查询（`avg` / `WITH`）的精确数值结果以 [`results/queries.json`](results/queries.json) 中 REST API 的返回为准；Web 界面截图用于证明操作流程与查询语句可正常执行。

---

## 八、复现方式

1. `python scripts/prepare_data.py` 生成导入 CSV（优先使用仓库 `data/` 内的 gz，缺失时从 SNAP 下载）；
2. 按第二节命令启动 TuGraph；
3. 按第三节命令导入数据；
4. 在 Web 界面执行 `cypher/` 中的语句，或运行 `python scripts/run_queries.py` 自动获取结果与截图。
