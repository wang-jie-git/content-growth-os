# ADR-0005 — 知识沉淀的数据模型与作用域

- 状态：已接受（用户决策 2026-11-29：「按你建议做吧！支持跨品牌共享」）
- 背景：Phase 8 要求 `knowledge_curator` 能把经验沉淀为「已批准知识」，但蓝图 §7 未定义表结构

## 背景

蓝图 §11.22 说 Knowledge Curator「Proposes extraction of reusable brand, audience, creative,
production and performance knowledge... adds provenance, scope, confidence, owner and expiry」，
但 §7 没有给表。实验（`experiment_planner`）同样没有表。

用户已明确：**知识需要跨品牌共享**。这直接决定作用域模型，不能由实现者猜。

## 决策

### 1. 只建 `knowledge_items`，暂不建 `experiments`

知识沉淀是所有后续阶段的地基（Phase 9 的「经验可沉淀为已批准知识」依赖它），结构也稳定。
实验表需要设计状态机、对照组、评估口径，字段多且容易定错——**等真实跑过一两次实验再建**，
那时才知道该存什么，而不是凭想象。

### 2. 作用域：三层，可向上取用

```
workspace  ← 最上层，全工作区通用（跨品牌共享就落在这里）
  └ brand  ← 单品牌经验
      └ project ← 单个内容项目的经验
```

**取用规则（继承）**：查询某个项目可用的知识时，取 `project = P` ∪ `brand = P.brand` ∪ `workspace`。
下层看不到上层的兄弟分支（A 品牌看不到 B 品牌的知识），但**所有品牌都能看到 workspace 级**——
这就是「跨品牌共享」的落点。

`scope_type` 与 `scope_id` 成对出现：`workspace` 时 `scope_id` 为 NULL。

### 3. 状态机：知识必须先被批准才能进上下文

```
proposed → approved → archived
        ↘ rejected
```

- `proposed`：AI 提出，**默认状态**。图谱里可见，但**默认不进模型上下文**。
- `approved`：人批准后才可被 Context Builder 取用。这是蓝图「user can review/edit/approve」的落点。
- `rejected` / `archived`：保留记录，永不进上下文。

**理由**：一条错误知识被自动喂回模型，会污染之后所有产出，而且极难发现。宁可多一次点击。

### 4. 出处（provenance）是必填

每条知识必须带 `source_type` + `source_ids`：

| source_type | source_ids 指向 |
|---|---|
| `insight` | `insights.id` |
| `review` | `reviews.id` |
| `content` | `contents.id` |
| `manual` | 空数组（人写的经验） |

没有出处的知识不入库——这样「这条结论哪来的」永远能查回去。

### 5. 有效期

`expires_at` 可空。过期知识**仍可见但不进上下文**，并在 UI 上标「已过期」。
平台规则、算法偏好这类会变的知识必须给有效期。

## 后果

- ✅ 跨品牌共享有明确落点（workspace 级），不是模糊的「共享」。
- ✅ AI 产出的知识默认不可信（`proposed`），要人批准。
- ✅ 每条知识可溯源，可校验。
- ⚠️ 一个项目能看到的知识可能来自三层，UI 需要标明来源层级，否则人会困惑「这条是谁的经验」。
- ⚠️ `experiments` 仍未建，Phase 8 验收中「experiments are tracked」暂无法满足，将在后续 ADR 处理。
