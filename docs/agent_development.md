# How the agent was developed

There were two versions of the agent. The first one judged only a little better than guessing. The second one is much
better, but **because of machine learning, not because of the language model**. This page shows what was tried, what went
wrong and what comes next.

## How it works

```
alert -> case file (code)             both accounts, shapes, estimate from closed cases
              |
         investigate <-> tools        up to 5 tool calls
              |
         search FINTRAC's indicators  always, even if the model forgets
              |
         write the report
              |
         check the evidence (code) -> repair, up to 2 times -> finished report
```

- **Model:** Qwen 3.5 with 9 billion parameters, running locally in Ollama. The case data never leaves the computer.
- **Tools:** look up an account, list its payments, follow the money, find loops, search the guidance. They run as an MCP
  server that is fixed to one alert and shows nothing after the time of the investigation, at most 24 hours later.
- **Evidence check:** every finding must cite transactions that a tool really returned, and they must involve the accounts
  that the finding names. If the finding is that something is missing, it cites the empty tool result instead. Code checks
  this, not the model. What still fails after two repairs is removed.
- **No answers:** the agent has its own database without labels.

The first version had no case file, up to 12 tool calls, and saw nothing after the minute of the alert.

## Version 1

### The cases

20 alerts from the validation days (7-8 September): 10 real, 10 false alarms, each from a different scheme or sender. The
test period was not touched. With so few cases, the numbers below help to find mistakes but do not measure how good the
agent is. That is the job of the evaluation, on new cases.

### Results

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

**This version added nothing to the risk score.** In run 2, the simple rule "escalate above a risk score of 0.5" finds
the same 4 real cases without a single false alarm. That rule looks better here than it really is, because the risk model
was tuned on the same days.

### What went wrong

**Every report said "dismiss, suspicion 0".** In its reasoning the model called payments suspicious, but the strict JSON
format it had to answer in lost the conclusion. The report is now handed in as a tool call.

**The run crashed on case 15,** because of one badly written tool call. The agent now asks again, and a case that still
fails is saved and counted as a failure.

**The agent excused alerts because "the money has not moved on yet".** It only sees what happened up to the alert, so that
proves nothing. The instructions now say so, and a dismissal needs a payment as evidence.

**Three reports in run 2 were unreadable.** The model called the wrong tool or wrote lists as text. Lists as text are now
accepted, and the agent gets a clear explanation of what was wrong. All three cases then gave a readable report.

### What was still weak

These counts are for the 17 reports that were readable in the first pass.

- **It escalates too many false alarms:** 5 of 9. Each time it saw a loop or an account that collects money, which
  normal businesses have too.
- **It dismisses real cases:** 4 of 8, all with a risk score below 0.5.
- **It rarely recognises the scheme:** 1 of 8.
- **It ignores an instruction:** 7 of 17 reports use "no loops found" as a sign against laundering, although the
  instructions say that a missing loop proves nothing.

What it does well: it does not make up numbers. Of 37 dollar amounts in the findings, 36 match a tool result exactly and
one is a correct rounded difference.

## Version 2

The mistakes had one thing in common: the agent judged like a beginner. It found accounts that collect money suspicious,
but among weak alerts these are usually harmless. It could not know that, so it now gets what an experienced investigator
has:

- **Closed cases:** how similar alerts of the two days before turned out.
- **Hindsight:** what happened in the 24 hours after the alert, when the money has often moved on.
- **Shapes:** loops and routes to the same account, found by code.

It starts from the estimate that closed cases give and may move it by at most 20 points.

### The cases

40 new alerts of 8 September: 20 false alarms and 20 real cases, half of them weak alerts. Another 40 are set aside for one
single check.

### Results

| | Risk score | Closed cases, no language model | Agent |
|---|---|---|---|
| Real laundering escalated | 10 of 20 | 17 of 20 | 17 of 20 |
| False alarms dismissed | 18 of 20 | 14 of 20 | 13 of 20 |
| Ranking quality (AUC) | 0.76 (0.60 to 0.90) | 0.89 (0.76 to 0.97) | 0.88 (0.76 to 0.97) |

All 40 reports were readable. The agent named the right scheme in 10 of 20 real cases and took 55 seconds per case (median).

### What is still weak

- **The language model does not improve the decision.** It wanted to change the estimate by 5 points or more in 19 cases,
  and the direction was right in 6. It turned one case the right way and two the wrong way.
- **Many reports need repairs:** 26 of 40, and 8 still had a problem at the end. Most often the report said that something
  was not found, without a source. The case file now has an ID that can be cited for this. The effect is not measured yet.

## Limits of the evidence check

The check proves that the cited payments exist and involve the right accounts. It does not prove that the sentence about
them is true, or that the conclusion follows. This is why a person will grade about 50 reports by hand in the evaluation.

## Next

1. Let the estimate decide. The agent investigates, explains, and flags cases where the evidence contradicts the estimate.
2. Run the 40 cases that were set aside, once.
3. Fix the test cases and the measures in writing, then compare all versions on the test days.
