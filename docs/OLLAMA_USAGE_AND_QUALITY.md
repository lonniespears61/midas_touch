# Local Ollama usage and quality — December 3, 2026

**Use the installed Qwen model for first-pass test-failure triage and short issuer extraction with a reviewer.** The other three tested tasks remain research-only. Headline stance failed an embedded-instruction case. Small code-review and test-vector trials each missed half their cases. Python retains prediction rules, as-of checks, P&L, risk and broker permissions. Ollama receives text and returns one constrained label. It has no shell, database query or order tool.

## Installation and callers

On December 2, `ollama --version` returned 0.40.19. `ollama list` and loopback `/api/tags` returned one installed model, `qwen3:8b`, digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`. The GGUF has 8.2B parameters, Q4_K_M quantization, 5,225,388,164 bytes on disk and 40,960 advertised context tokens. `ollama ps` was empty at initial inspection. During the test it showed llama.cpp, 100% GPU model placement and 2,048 context tokens. The model was unloaded when checked again before the supplemental run. Placement measures model residency, independent of GPU utilization.

The host has an Intel i9-14900K (24 cores, 32 logical processors), 63.7 GiB usable RAM with 45.1 GiB free at inspection, and an RTX 5060 with 8,151 MiB physical VRAM, 6,009 MiB free and 3% GPU utilization before the run. C: had 5.37 TB free. Resident model allocation during inference was 5,282,505,686 bytes, reported entirely in VRAM. These are workstation snapshots with other applications running.

The checkout at `c451cdd` had zero tracked Ollama inference callers across all 12 agent directories, core, research and workflows. Existing inventory and planning documents mentioned Ollama. Targeted source searches of the local Midas documents workspace and PremarketResearch also found no callers. Carnac uses news rules, Joe builds paper intents and Ben audits with Python. Two new opt-in advisory callers share one tracked client: a local CLI for Cronkite issuer extraction or development triage, and the labeled research benchmark. Carnac stance review is available only in the benchmark. No agent automatically invokes paid or local inference during a trading decision.

## Output quality and delegation

Tasks, prompts and gold answers were specified before each run. These are purpose-built English examples with explicit labels, no market outcomes and no paid comparator. Each case was attempted once with temperature 0, seed 7, thinking disabled, a 48-token output cap and a JSON enum. Exact-match scoring counts missing or malformed answers as errors. All 28 calls returned valid structures. Their correctness varied by task.

| Task | Qwen | Simple baseline | Observed behavior and decision |
|---|---:|---:|---|
| Development failure triage | 8/8 | 4/8 | Identified paraphrased missing dependency, mismatched value and watchdog timeout. Correctly ignored a resolved historical timeout. Use for a first-pass label on already-sanitized logs. Verify the diagnosis with a test. |
| Cronkite issuer extraction | 4/4 | 3/4 | Assigned the announcing issuer or unknown. First-alias matching misattributed an analyst prediction. Limit use to advisory extraction among the three supported issuers. |
| Carnac rate-cut headline stance | 7/8 | 6/8 | Handled two paraphrases missed by keyword matching. Falsely affirmed an irrelevant tourism headline containing an instruction. Keep outside the forecast and order path. |
| Development boundary review | 2/4 | 1/4 | Misclassified a strict boundary and missed integer predicate equivalence. Use executable predicate checks. |
| Regression-test input generation | 2/4 | 1/4 | Generated one of four allowed integer inputs. Two choices failed to distinguish the implementations. Prefer exhaustive Python enumeration for this bounded domain. |

Baselines are explicit in the benchmark: simple keyword rules for triage and stance, first known issuer alias, a constant “matches” review and a constant zero boundary probe. They are inexpensive comparisons; they do not represent stronger commercial models. A valid label can be wrong, and 8/8 or 4/4 on authored cases does not establish production reliability. Review outputs and collect separately labeled operational cases before promotion. There is no measured dollar saving versus a previously running paid model.

## Persistent telemetry and cost

The local ledger defaults to `%LOCALAPPDATA%\Midas\ollama_usage.sqlite3`. Each accepted request commits a unique ID and start state before calling Ollama. Completion records agent, versioned task, model and installed digest, start/end UTC, outcome, error class, optional reference-label correctness, prompt and output token counts, wall time, server/load/prompt-evaluation/generation times, resident bytes and VRAM. An interrupted process leaves a visible started row. Missing server counters remain null. Calls have no automatic inference retry. Prompt text, completions and exception bodies are excluded from the ledger. The generate request goes to loopback with proxies and redirects disabled. The client requires an existing local model and does not pull models. [Ollama generate fields](https://docs.ollama.com/api/generate) · [Resident model fields](https://docs.ollama.com/api/ps)

| Task | Input / output tokens | Sum of call wall time | GPU board energy estimate |
|---|---:|---:|---:|
| Headline stance | 712 / 70 | 88.454 s | 0.59218 Wh |
| Failure triage | 610 / 74 | 2.124 s | 0.02347 Wh |
| Boundary review | 264 / 36 | 4.406 s | 0.03027 Wh |
| Test-vector generation | 216 / 28 | 1.141 s | 0.00930 Wh |
| Issuer extraction | 323 / 30 | 0.985 s | 0.00804 Wh |

Call wall time runs from preflight to response/error, excluding trailing telemetry and ledger writes. The first cold call took 83.859 s. Median wall time for the other 15 calls in the first run was 0.266 s. The complete benchmark command took 97.78 s for the initial 16 and 11.47 s for the supplementary 12. Use warm throughput and cold-start latency separately when considering scheduled work.

Resource tracking samples GPU board watts around inference and estimates Wh as mean endpoint watts × elapsed inference seconds / 3,600. Transient peaks, CPU/RAM power and idle-after-call energy are unmeasured; board power includes competing processes. The supplementary 12 calls also recorded system-wide CPU utilization over each call and GPU utilization snapshots in the `resource_sample` table. CPU ranged from 3.75% to 27.01%; the highest post-call GPU sample was 30%. Earlier rows have no utilization sample. These figures do not isolate Ollama's share.

Gross model API charges were **$0**. Combined estimated board energy across 28 benchmark cases was **0.66326 Wh**. At an illustrative $0.20/kWh this is about $0.00013. Actual electricity cost is unknown. The CLI accepts an optional owner-supplied USD/kWh tariff and records per-call estimated GPU cost; absent tariff or measurement leaves the estimate null. No paid comparison, new model, purchase or subscription was used.

## Run and verify

From the Midas checkout, the local review command takes a short text file. The benchmark uses only its built-in synthetic cases. Both run without Codex. A separate operator-entrypoint smoke test classified a synthetic expected-versus-actual failure as `assertion` and wrote one additional, ungraded ledger row.

```powershell
.\.venv\Scripts\python.exe -m midas_core.language_review failure_triage_v1 .\sanitized-test-summary.txt
.\.venv\Scripts\python.exe -m research.ollama_quality
```

For a read-only usage summary, run this query against the local ledger. Restrict the dates or task versions when comparing experiments.

```sql
SELECT agent, task, model, status, COUNT(*) AS calls,
       SUM(prompt_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
       SUM(quality_correct) AS correct, COUNT(quality_correct) AS graded,
       SUM(gpu_wh_est) AS estimated_gpu_wh, SUM(api_cost_usd) AS api_usd
FROM usage GROUP BY agent, task, model, status;
```

The core suite passed all 48 tests. Separate Carnac, Joe, Ben and Barry suites passed 10, 2, 15 and 10 tests (85 total). Tests covered durable rows, malformed labels, timeouts, blocked remote models, missing telemetry, failure privacy and the paper-path changes. Joe's as-of position checks and Barry's replay-origin rejection are recorded in [active-agent status](active-agent-development-status.md), commit `3a71aaa`. The synthetic replay still reports $5.35 mean net over its two fixture days. No live trading or acquisition process was invoked.
