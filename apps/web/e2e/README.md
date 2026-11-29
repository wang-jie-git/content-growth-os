# E2E 走查

Phase 9（P9-6）要求验证「用户能否不依赖开发者完成整个流程」。
单元测试覆盖 API，但覆盖不到「入口能不能点」——内容创作曾经因为导航路径写错而完全打不开。

## 已固化的检查（`scripts/e2e-walkthrough.py`）

1. 注册 → 进入工作台
2. 侧边栏 9 个入口全部可到达
3. 新建品牌 → 品牌详情
4. 生成 Brand DNA → 轮询 → 草稿渲染 → 不崩溃

## 运行

```bash
# 需要 web (3081) 与 api (8010) 都在运行
python3 scripts/e2e-walkthrough.py
```

## 这一轮发现并修复的真实缺陷

| 缺陷 | 影响 |
|---|---|
| DNA 生成用 `setTimeout(3000)` 刷新 | 超过 3 秒的生成永远不显示，且无错误提示 |
| `ListEditor` 对缺失段落 `values.length` 崩溃 | 整个品牌页白屏 |
| `DictEditor` 对 `undefined` 调 `Object.entries` | 同上 |
| `invalidateQueries` 只标记 stale | 界面可能继续显示旧的「0 个版本」 |
