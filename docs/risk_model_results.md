# Results of the risk model

The rules were fixed beforehand in the [test plan](risk_model_test_plan.md), and the test period was scored once.
All numbers are in [risk_model.json](../results/risk_model.json).

## Main result

F1 on the laundering class, mean of 5 training runs, with the 95% interval in brackets:

| Model | 9-10 September (main result) | Full test period |
|---|---|---|
| Rule: flag every ACH transfer | 1.4 | 2.4 |
| Rule: flag everything after 10 September | 0.0 | 48.2 |
| XGBoost, basic features | 14.8 (12.0 to 17.7) | 23.4 (20.2 to 26.7) |
| **XGBoost, network features** | **47.8 (41.6 to 53.0)** | **65.3 (59.9 to 70.3)** |

**The network features help a lot.** On 9-10 September they add 33.0 points of F1 (95% interval 28.5 to 36.8). By the
rule in the test plan, the network model is better.

On those two days, 49% of its alerts are right (precision) and it finds 47% of the laundering (recall).

## Compared with published results

On the full test period, 65.3 is close to the published 63.2 and 64.8 for XGBoost with graph features
([Blanuša et al.](https://arxiv.org/abs/2402.08593), Table 4). The split and the features are not identical, so this
shows that the model is in the expected range, not that it is better.

**About 17 points of that score come from the last days of the data.** After 10 September normal activity stops, but
laundering schemes run on, which makes them easy to find. A real bank would not see this. The published test sets are the
last 20% of transactions by time, so by that description they include these days too.

## What the model misses

These counts are for the first training run, the one that raises the alerts.

| Laundering on 9-10 September | Transactions | Found |
|---|---|---|
| Part of a named scheme | 585 | 449 (77%) |
| No named scheme | 371 | 0 (0%) |

The model does not find laundering in general. It finds the movement of money that schemes such as fan-out and
scatter-gather create. Every alert is an ACH transfer. Laundering by cheque, card or cash has no named scheme, and the
model misses all of it.

It does find most schemes: 167 of the 183 that reach the test period have at least one alert. Without the days after
10 September, it is 148 of 174. The table above and the numbers for 9-10 September in this paragraph were calculated after
the test and were not part of the test plan.

## Limits

- The data is synthetic. These scores say nothing about how the model would do at a real bank.
- The best validation F1 was 59.0, compared with 47.8 on 9-10 September. Part of that drop is expected, because the settings
  and the threshold were chosen on the validation days.
- Validation and test are only a few days long, so the intervals are wide.

## What this means for the agent

- The risk model raises 861 alerts for 9-10 September, and about half are false alarms. Sorting these out is the agent's job.
- The agent only sees what the model flags, so it can't find laundering that raises no alert.
