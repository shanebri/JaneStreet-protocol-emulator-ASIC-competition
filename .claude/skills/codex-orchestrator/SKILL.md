---
name: "codex-orchestrator"
description: "Plan a task by splitting it between Claude and Codex by strength, steer Codex through its CLI/MCP, and verify and integrate its results."
---

# Claude + Codex orchestration

Claude is the lead: it plans, decides, reviews and integrates. Codex is a strong executor run through its CLI. Goal: the best result for the least total usage.

## Reaching Codex
- Prefer the MCP server: `claude mcp add codex -- codex mcp-server`. Otherwise use `codex exec --cd <worktree> "<brief>"` from the shell.
- Codex runs in the Linux engineering env with the ASIC tools (LibreLane, OpenROAD, IHP PDK, Icarus 13).

## 1. Split the task
Break the task into units. Put each unit in one column:
- **Claude**: ambiguous scope, architecture and trade-offs, specs and acceptance criteria, cross-file reasoning, reviewing diffs and evidence, write-up and docs, research, deciding what's next.
- **Codex**: well-specified implementation with a clear test, long mechanical edits, running tool flows and iterating on errors (synthesis, PnR, STA, gate sims), grinding through test failures, a second independent implementation or review.
- **Both, independently**: high-stakes correctness (timing claims, CRC or framing logic, signoff). Have each check it without seeing the other's answer, then compare.
State the split and the reason for each unit in one short table before starting.

## 2. Brief Codex
Each brief is self-contained. Codex has none of this conversation.
- Goal, and why it matters.
- Worktree path and branch (`codex/<topic>`). One writer per checkout.
- Exact files in scope and out of scope. Never touch the root checkout or the qualified release.
- Acceptance criteria as commands with expected pass counts.
- Fresh output directory for every run.
- Return format: the agent update format below.
Keep briefs tight. Don't send Codex what it doesn't need (saves usage).

## 3. Verify, don't trust
- Re-run the acceptance commands, or check the evidence (logs, hashes, reports) yourself.
- Review the diff for scope creep, weakened tests, and claims beyond the evidence.
- If it fails, send one focused correction brief. After two failures, take the unit back or re-split it.

## 4. Integrate and report
- Merge the units on a PR branch. Shane merges to main.
- Update `docs/agents/STATUS.md` (owner, branch, HEAD, waiting on).
- Report to Shane: outcome first, then what each model did (useful for the write-up's AI-use section).

## Agent update format
Owner and task / worktree, branch, starting HEAD / changes or commit / commands with pass/fail totals / evidence paths, hashes, CI IDs / physical setup, image, observation / open issues, next owner, shared files or hardware in use.

## Usage discipline
- Run cheap checks before expensive flows (lint and RTL sim before PnR).
- Don't have both models do the same work unless it's an intentional independent check.
- Keep a short log of how the split went so the split rules get tuned over time.