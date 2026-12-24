# How the agent was developed

The agent works from start to finish, but **its judgement is not good yet**. On 20 development cases it told real
laundering from false alarms only a little better than guessing. This page shows what was tried, what went wrong and what comes
next.

## How it works

```
alert -> investigate <-> tools        up to 12 tool calls
              |
         search FINTRAC's indicators  always, even if the model forgets
              |
         write the report
              |
         check the evidence (code) -> repair, up to 2 times -> finished report
```

- **Model:** Qwen 3.5 with 9 billion parameters, running locally in Ollama. The case data never leaves the computer.
- **Tools:** look up an account, list its payments, follow the money, find loops, search the guidance. They run as an MCP
  server that is fixed to one alert and stops at the minute of that alert.
- **Evidence check:** every finding must cite transactions that a tool really returned, and they must involve the accounts
  that the finding names. If the finding is that something is missing, it cites the empty tool result instead. Code checks
  this, not the model. What still fails after two repairs is removed.
- **No answers:** the agent has its own database without labels.

## The cases

20 alerts from the validation days (7-8 September): 10 real, 10 false alarms, each from a different scheme or sender. The
test period was not touched. With so few cases, the numbers below help to find mistakes but do not measure how good the
agent is. That is the job of the evaluation, on new cases.

## Results

| | Run 1 | Run 2 | Run 2, unreadable cases repeated |
|---|---|---|---|
| Cases run | 14 of 20 (crashed) | 20 | 20 |
| Readable reports | 13 | 17 | 20 |
| Real laundering escalated | 0 of 8 | 4 of 8 | 6 of 10 |
| False alarms dismissed | 5 of 5 | 4 of 9 | 5 of 10 |
| Ranking quality (AUC) of the agent's suspicion | 0.50 | 0.62 (0.33 to 0.86) | 0.67 |
| Ranking quality (AUC) of the risk score, same cases | 0.85 | 0.86 (0.65 to 1.00) | 0.90 |
| Right scheme named | 2 of 8 | 1 of 8 | 1 of 10 |
| Median time per case | 99 seconds | 76 seconds | 78 seconds |

An AUC of 0.5 is guessing, 1.0 is perfect. The brackets are 95% intervals.

**So far the agent adds nothing to the risk score.** In run 2, the simple rule "escalate above a risk score of 0.5" finds
the same 4 real cases without a single false alarm. That rule looks better here than it really is, because the risk model
was tuned on the same days.

## What went wrong

**Every report said "dismiss, suspicion 0".** In its reasoning the model called payments suspicious, but the strict JSON
format it had to answer in lost the conclusion. The report is now handed in as a tool call.

**The run crashed on case 15,** because of one badly written tool call. The agent now asks again, and a case that still
fails is saved and counted as a failure.

**The agent excused alerts because "the money has not moved on yet".** It only sees what happened up to the alert, so that
proves nothing. The instructions now say so, and a dismissal needs a payment as evidence.

**Three reports in run 2 were unreadable.** The model called the wrong tool or wrote lists as text. Lists as text are now
accepted, and the agent gets a clear explanation of what was wrong. All three cases then gave a readable report.

## What is still weak after run 2

These counts are for the 17 reports that were readable in the first pass.

- **It escalates too many false alarms:** 5 of 9. Each time it saw a loop or an account that collects money, which
  normal businesses have too.
- **It dismisses real cases:** 4 of 8, all with a risk score below 0.5.
- **It rarely recognises the scheme:** 1 of 8.
- **It ignores an instruction:** 7 of 17 reports use "no loops found" as a sign against laundering, although the
  instructions say that a missing loop proves nothing.

What it does well: it does not make up numbers. Of 37 dollar amounts in the findings, 36 match a tool result exactly and
one is a correct rounded difference.

## Limits of the evidence check

The check proves that the cited payments exist and involve the right accounts. It does not prove that the sentence about
them is true, or that the conclusion follows. One report in run 2 stated an amount and cited only an empty tool result,
which the check accepted. This is why a person will grade about 50 reports by hand in the evaluation.

## Next

1. Give the agent what a real investigator has: experience from closed cases, and what happened after the alert.
2. Fix the evidence check for amounts without a payment behind them.
3. Fix the test cases and the measures in writing, then compare the risk model, a single model call and the agent.
