# Syn_session / 会话同步技能

## 概述 / Overview

`Syn_session` 用于同步本地 Codex 会话的 `model_provider` 信息，保证：

`Syn_session` keeps local Codex session `model_provider` metadata in sync so that:

- `state_5.sqlite` 里的 `threads.model_provider` 一致
- 每条会话对应的 `rollout-*.jsonl` 里的 `session_meta.payload.model_provider` 一致
- 可选地把 `provider-sync` 备份库一起更新

---

## 什么时候用 / When to use

- 中文：当你要把当前账号下的本地会话统一到同一个 provider 时使用，比如从 `openai` 统一到另一个值。
- English: Use this when you want to normalize all local sessions under one provider value for the current account.

- 中文：当数据库和 rollout 日志里的 provider 不一致时使用。
- English: Use it when the SQLite row and rollout log disagree on the provider field.

---

## 如何使用 / How to use

### 1. 先做预演 / Dry run first

```bash
python C:\Users\Administrator\.codex\skills\syn-session\scripts\sync_session_provider.py --provider openai --dry-run
```

中文：先看会影响多少条记录，不真正写入。  
English: Preview how many records would be changed without writing anything.

### 2. 执行同步 / Run the sync

```bash
python C:\Users\Administrator\.codex\skills\syn-session\scripts\sync_session_provider.py --provider openai
```

中文：把所有当前不同于目标 provider 的会话统一改掉。  
English: Update all sessions that differ from the target provider.

### 3. 同步单条会话 / Update one thread

```bash
python C:\Users\Administrator\.codex\skills\syn-session\scripts\sync_session_provider.py --provider openai --thread-id 019e7253-1526-7441-aaa5-de74a91f2a90
```

### 4. 只同步某个来源 / Filter by source provider

```bash
python C:\Users\Administrator\.codex\skills\syn-session\scripts\sync_session_provider.py --provider openai --from-provider apiXZY
```

### 5. 需要时同步备份 / Mirror backups if needed

```bash
python C:\Users\Administrator\.codex\skills\syn-session\scripts\sync_session_provider.py --provider openai --mirror-backups
```

---

## 原理 / How it works

### 数据源 / Data sources

- 中文：主库是 `~/.codex/state_5.sqlite`
- English: The main source is `~/.codex/state_5.sqlite`

- 中文：每条线程对应一个 `rollout_path`
- English: Each thread points to a `rollout_path`

- 中文：rollout 文件是 JSONL，里面的 `session_meta` 记录保存会话元信息
- English: Rollout files are JSONL, and their `session_meta` records store session metadata

### 同步逻辑 / Sync logic

1. 中文：先从 SQLite 中筛选目标会话
   English: Select the target threads from SQLite first
2. 中文：更新 `threads.model_provider`
   English: Update `threads.model_provider`
3. 中文：同时刷新 `updated_at` 和 `updated_at_ms`
   English: Refresh `updated_at` and `updated_at_ms`
4. 中文：打开对应 rollout JSONL，找到匹配 `thread id` 的 `session_meta`
   English: Open the matching rollout JSONL and locate the `session_meta` for the same thread id
5. 中文：把 `payload.model_provider` 改成目标值
   English: Change `payload.model_provider` to the target value
6. 中文：若开启 `--mirror-backups`，再同步 `provider-sync` 备份库
   English: If `--mirror-backups` is enabled, also sync `provider-sync` backup databases

---

## 输出说明 / Output

脚本会输出一个简短 JSON 汇总，包含：

The script prints a short JSON summary containing:

- `matched`
- `updated_db`
- `updated_rollout`
- `missing_rollout`
- `rollout_errors`
- `dry_run`

---

## 安全边界 / Safety boundaries

- 中文：只处理当前用户自己的本地 Codex 数据。
- English: Only process the current user's own local Codex data.

- 中文：不会自动去扫描其他账号目录。
- English: It does not automatically scan other user accounts.

- 中文：如果 rollout 文件缺失或损坏，会跳过并继续。
- English: If a rollout file is missing or malformed, it skips it and continues.

---

## 常见场景 / Common scenarios

- 中文：把全部会话统一成同一个 provider。
- English: Normalize all sessions to one provider.

- 中文：修复数据库与回放日志不一致的问题。
- English: Fix mismatches between SQLite and rollout logs.

- 中文：把旧 provider 批量迁移到新 provider。
- English: Bulk-migrate an old provider value to a new one.
