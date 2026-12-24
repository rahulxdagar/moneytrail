# Project report

This report is updated as the project grows. Last update: 24 December 2026. What was done when is in the
[project log](log.md).

## In short

Banks get far more money laundering alerts than people can check. MoneyTrail tests whether an AI agent can help.

- **Machine learning makes the difference.** A second model that learns from closed cases sorts the alerts much better
  than the risk score alone (AUC 0.93 instead of 0.87, and 0.80 instead of 0.58 on the hardest ones).
- **The language model does not judge better than machine learning.** When it wanted to change the estimate by 5 points or
  more, the direction was right in only 6 of 19 cases.
- **The language model is useful for investigating and explaining.** It follows the money and writes a report in which
  code checks the evidence.

These are development results on one day of synthetic data. The final test of the agent has not been run.

## How it works

```
5 million payments
   -> 1. risk model            flags suspicious payments                     (machine learning)
   -> 2. facts and shapes      counts, loops, routes to the same account     (graph algorithms)
   -> 3. closed cases          how did similar alerts turn out?              (machine learning)
   -> 4. investigation         follows the money, searches official guidance (language model + tools)
   -> 5. evidence check        every finding must cite real payments         (code)
   -> a person decides
```

## Machine learning techniques

| Technique | Used for |
|---|---|
| Gradient boosted trees (XGBoost) | The risk model that raises the alerts, and the second model that learns from closed cases |
| Feature engineering on a payment network | 52 features on what both accounts did in the 24 and 72 hours before a payment, on top of 8 about the payment |
| Handling rare events | About 1 in 1,000 payments is laundering, so the risk model is judged by F1 and average precision, never by accuracy |
| Random search | 16 settings per feature set, chosen on the validation days and tracked in MLflow |
| Graph algorithms | Shortest loops, and several routes that start or end at the same account |
| Two-stage model | The second model takes the risk score plus 24 facts about each alert, averaged over 5 trained models |
| SHAP values | Show which facts moved a score. The agent gets them in plain words |
| Splitting by time | Every model learns only from days before the ones it is judged on |
| Bootstrap intervals | Show how sure a result is. Payments of one scheme are kept together |

## Where language models are used

Both models are open and run locally in Ollama, so the case data never leaves the computer.

| Model | Job |
|---|---|
| **Qwen 3.5, 9B** | Chooses which accounts and payments to look at, follows the money with tools, names the scheme, writes the report |
| **bge-m3** | Turns text into numbers, so that the agent can search the warning signs of Canada's regulator FINTRAC by meaning |

The agent is built with LangGraph. It reaches its tools through an MCP server that is fixed to one alert, so it can't look
at other alerts or past the time of the investigation. It has its own database without labels.

## Results

### 1. Raising alerts

F1 on the laundering class, on test days that were used once:

| Model | 9-10 September (main result) | Full test period |
|---|---|---|
| XGBoost, only the payment itself | 14.8 (12.0 to 17.7) | 23.4 (20.2 to 26.7) |
| **XGBoost, with network features** | **47.8 (41.6 to 53.0)** | **65.3 (59.9 to 70.3)** |

About half of the alerts on 9-10 September are false alarms. The full test period looks better mostly because of a flaw in
the data: after 10 September almost only laundering is left. More in the [risk model results](risk_model_results.md).

### 2. Sorting the alerts

How well real cases are ranked above false alarms on 8 September (AUC: 0.5 is guessing, 1.0 is perfect). The second model
learned from the 547 alerts of 6-7 September:

| | Risk score | With closed cases | Difference (95% interval) |
|---|---|---|---|
| All 318 alerts | 0.87 | **0.93** | +0.06 (+0.03 to +0.09) |
| 133 weak alerts (risk score below 0.5) | 0.58 | **0.80** | +0.22 (+0.12 to +0.32) |

### 3. The agent

40 practice alerts of 8 September: 20 false alarms and 20 real cases, half of them weak alerts:

| | Real cases escalated | False alarms dismissed | AUC (95% interval) |
|---|---|---|---|
| Risk score, escalate from 0.5 | 10 of 20 | 18 of 20 | 0.76 (0.60 to 0.90) |
| Closed cases, escalate from 50% | 17 of 20 | 14 of 20 | 0.89 (0.76 to 0.97) |
| Agent | 17 of 20 | 13 of 20 | 0.88 (0.76 to 0.97) |

The agent wrote a readable report for all 40 cases, in 55 seconds each (median), and named the right scheme in 10 of 20
real cases. How it got there, including the runs that failed, is in [how the agent was developed](agent_development.md).

### 4. Searching the guidance

For 16 test questions, search by meaning finds the right warning sign among the first 5 results for 13. Keyword search
manages 8.

## What did not help

- **Letting the language model judge.** See above.
- **Earlier alerts on the same accounts.** They added nothing to the risk score (AUC 0.883 instead of 0.885).
- **Older closed cases.** Adding 4-5 September made the second model worse. Recent cases teach more.
- **Loops and scatter-gather patterns in the risk model.** No gain on the validation days. In the second model, similar
  shapes did help a little.

## Limits

- **The data is synthetic.** The results don't show how the system would do at a real bank.
- **The results on 8 September are probably too good.** That day was used to choose the design, and the risk model was
  tuned on it.
- **The estimate may be too high on the test days.** About 80% of the closed alerts are real, but only half of the alerts
  on 9-10 September. The order of the alerts matters more than the percentage.
- **Closed cases are known very fast here.** A real bank may need weeks to close a case.
- **The risk model misses all laundering without a named scheme.** The agent never sees those payments.
- **The evidence check has limits.** It proves that the cited payments exist and involve the right accounts, not that the
  conclusion is right.

## Next

1. Let the estimate decide, and let the agent investigate, explain and flag cases where the evidence contradicts it.
2. Find out how many alerts can be handled without a person, and which ones can't.
3. Test if a criminal could trick the agent, for example with instructions hidden in an account name.
4. Write the test plan for the agent, then run the final comparison once on 9-10 September.
5. Build a review app and a public demo with saved investigations.
