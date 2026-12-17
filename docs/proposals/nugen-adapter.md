# Proposal: Nugen as an optional provider for the evaluation AI arm

**Status: PROPOSAL. No adapter is built, and no authenticated call to Nugen has been made.**
Everything about the API below was read in public pages on 17 December 2026 and is labeled
that way. The live probe is still to be run (see "Probe").

**Recommendation: do not build the adapter yet.** Three findings, most serious first:

1. **Publishing the results needs Nugen's written consent.** Terms §12.3: "You will not publish
   performance or comparative tests of the Services without our written consent." Arm B exists to
   produce such a comparison, in a public repository and a project report.
2. **The confidence score is not available to us.** It is documented as null on base models. Only
   models aligned on data uploaded to Nugen return one.
3. **The cost cannot be computed.** No public price list was found.

Scope: `evaluation/` only. Nothing here touches `services/ai-review` or `apps/web`.

## Where it fits the plan

[`AI_ARM_DESIGN_AND_COST.md`](../AI_ARM_DESIGN_AND_COST.md) rules out a second provider, and its
gate asks for an Anthropic key with a spending limit. Nugen would therefore have to **replace**
Anthropic as the Arm B provider, or the team would have to change that rule. The gate is closed
either way: all label sheets on `main` are blank (0 of 40 items labeled).

## Probe

| Step | State |
|---|---|
| `GET /api/v3/models/base` with a key | **NOT RUN**: the key was not visible to the session doing this work |
| One trivial chat completion | **NOT RUN**: same reason |
| Probe script against a local mock server with a fake key | Run, passes. It shows the script is safe to use, and nothing about Nugen |

The model list and the real response shape go here once the probe has run.

## Where an adapter would sit

**There is no provider interface in this repository today**, on `main` or any other branch. The
nearest things are `run_arm_a(CaseInputs) -> ArmAResult` in `evaluation/runners/arm_a_static.py`
and the Ollama demo on `demo/ai-arm`, which calls its API inline in a TypeScript route.

Proposed split, so that a provider is only transport:

| File (none exist yet) | Job |
|---|---|
| `evaluation/providers/base.py` | `Provider` protocol: `complete(messages, max_output_tokens) -> ProviderReply` |
| `evaluation/providers/nugen.py` | HTTP only: `httpx`, no vendor SDK, no prompt text, no knowledge of findings |
| `evaluation/runners/arm_b_ai.py` | Prompt, JSON validation, evidence check, spending cap; the same for every provider |

`ProviderReply` carries `text`, `model`, `finish_reason`, `prompt_tokens`, `completion_tokens` and
`raw_confidence`. `httpx` is already listed in `services/ai-review/requirements.txt`, the
environment the harness runs in, so there is no new dependency. Tests replay recorded replies
through `httpx.MockTransport` and never use the network.

**Existing code this would touch** (each needs approval):

- `evaluation/run.py` and `evaluation/record.py` are written for Arm A: they import its ID, label
  and result type. They also count only findings with `change_status == "new"`, so Arm B needs a
  rule for which AI findings are "new". That is true for any provider.
- `evaluation/README.md` says the dataset scripts are the harness's only network use.
- `tests/test_scope_guards.py` does not know about Nugen. Because no SDK is involved, a Nugen call
  in production code would be caught only indirectly, by the test that counts `.post(` calls. Add
  `api.nugen.in` to its forbidden strings.

## Request mapping

`POST https://api.nugen.in/api/v3/inference/chat/completions`, with a bearer key from
`NUGEN_API_KEY`.

| Field | Send | Why (source: OpenAPI file, version 26.12.11) |
|---|---|---|
| `model` | one pinned ID, recorded per run | |
| `messages` | system instructions, then code inside data blocks | same separation as the design note |
| `prompt_truncate_len` | **always, above the input size** | defaults to **1500**; see below |
| `max_tokens` | **always** | defaults to **200**, which would cut the JSON short |
| `temperature` | 0 | range 0–2. There is no `seed` field, so still 3 runs per case |
| `stream` | `false` | defaults to true. A non-streaming call over 50 s returns 504 |
| `tools`, `n`, `reasoning` | not sent | |

**Silent truncation is the main technical risk.** By the design note's estimate even the smallest
case class is about 2,800 input tokens, above the default of 1500 (the unit is not stated). The
model would review partial code and "find nothing", which would look like a valid result. The
runner must set the field and also compare the returned `prompt_tokens` with its own estimate,
failing the case as `input_truncated` when the count is far too low.

**No structured output.** The chat request has no `response_format` or JSON Schema field, which
the design note assumes a provider offers. JSON would be requested in the prompt and validated
locally, with invalid items discarded and counted. A forced tool call is a possible alternative,
NOT VERIFIED.

## Response mapping

| Response | Becomes |
|---|---|
| `choices[0].message.content` | text for the shared JSON validator |
| `finish_reason == "length"` | case `failed`, `output_truncated`; never "zero findings" |
| `usage.prompt_tokens`, `usage.completion_tokens` | token record and cost |
| `model` | recorded; a mismatch with the request stops the run |
| `confidence_score` | `raw_confidence` in the run metadata only (next section) |
| 401, 403, 422 | stop the run: wrong key or a bug on our side |
| 429 | wait for `Retry-After`, with a limited number of retries |
| 504 or client timeout | case `failed`, no automatic retry: whether a timed-out call is billed is unknown |

## Confidence: keep `Finding.confidence` null

The API documents `confidence_score` as one number from 0 to 100 at the top level of the response.
`Finding.confidence` is 0 to 1, per finding. Dividing by 100 would pass validation and still be
wrong:

- **It is null on base models.** Getting one needs an aligned model, which means uploading
  documents and a benchmark. This spike forbids uploading our cases, and aligning on them would
  mean training on the test set.
- **It describes the whole response.** Five findings in one reply would share one number.
- **It measures something else.** Nugen describes it as flagging drift from the aligned domain,
  not as the chance that a statement is correct.
- **It is uncalibrated for us.** Checking it needs human labels on AI findings. The 40 items
  waiting for labels are all Arm A findings.

So: store the raw value, unscaled, in the run metadata; never use it to filter or rank findings;
never show it to users, which `research-design.md` already forbids. Streaming returns one score
per generated span, which might be matched to single findings later. That is an idea, not a plan.

**Conflict to settle:** `packages/schemas/review.schema.json` describes confidence as "Required for
AI findings", although its type allows null. That wording needs to change for any provider without
a usable per-finding score.

## Evidence check

It belongs in `arm_b_ai.py`, after JSON validation, and is identical for every provider. Two
versions of the rule exist today:

| | Design note | Ollama demo (`lib/ai-review.ts`) |
|---|---|---|
| Quote must be real code | yes | yes |
| Quote must be at the reported lines | **yes**, otherwise discarded | no: the lines are replaced by where the quote is found |
| Quote appears more than once | not an issue | first match wins, which may be the wrong place |

**Use the design note's rule**, and number the lines in the prompt so the model can cite them. The
demo's rule would repair a wrong location for the model, and Arm B is scored on location.

The check catches invented code. It does not catch a real quote with a false claim about it, or a
bug missed because the input was truncated. A confidence score replaces neither check.

## Cost per review

**Measured tokens: none yet. Price: not found.** The documentation, the OpenAPI file and the home
page give no rates, and `nugen.in/pricing` returns 404. Terms §6.1 says rates are "published in the
Documentation or quoted to you". Once both are known:

    cost = (prompt_tokens × input rate + completion_tokens × output rate) / 1,000,000

Until then these are **estimates**, using the design note's formula and case sizes:

| Review of one | Input tokens | Output tokens (assumed) |
|---|---|---|
| mutation case | ≈ 2,800 | 1,000–4,000 |
| real-bug case | ≈ 5,800 | 1,000–4,000 |
| pull request | ≈ 12,000 | 1,000–4,000 |

The API file's example 429 error gives a base-model limit of 10 requests per minute. At that rate
the pilot (90 requests) takes at least 9 minutes and the full corpus (705) at least 71. The trivial
probe call will confirm that token counts are returned; it cannot give the cost of a real review.

If the rates are visible only after login, check §12.4 before committing them: it lists non-public
pricing as confidential.

## Data terms, as published

- Customer content is not used to train shared models (§7.2).
- Inference content is not stored by default, unless capture is switched on (§10.1), with
  exceptions for security and legal needs (§10.2). Capture is documented as off by default; confirm
  with `GET /api/v3/inference/capture` before any code is sent.
- Dataset and benchmark features may send content to third-party model providers (§9.1). Plain
  inference is stated to stay on infrastructure Nugen operates or controls (§9.4).

This is a reading of the terms by a developer tool, not legal advice.

## Still unknown

- Which models our key can use, and whether any is suited to code review.
- Whether a real response matches the documented shape, including where `confidence_score` sits.
- Prices, free credits, and whether failed or timed-out calls are billed.
- The unit of `prompt_truncate_len`, its maximum, and each model's context length.
- Whether unsupported fields are rejected or silently ignored.
- Whether "comparative tests" in §12.3 covers a student report. Only Nugen can answer that.
- Which source is right where they disagree: the default temperature is 1 in the docs and 0.75 in
  the API file, and Nugen's overview page says "every response carries a confidence score".

## Decisions for the team

1. **Ask Nugen for written consent to publish?** Recommended first step: without it, Arm B results
   from Nugen could not go in the repository or the report.
2. **Replace Anthropic as the Arm B provider, or allow a second one?** Replacing keeps the plan's
   rule.
3. **Accept null confidence** for AI findings, and fix the schema wording?
4. **What may be sent later?** The design note allows public cases; this spike allows none from
   `evaluation/cases`. Arm B cannot run until those rules agree.
5. **Set a spending cap**, once the rates are known.
