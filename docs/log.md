# Project log

What was done, in order, with what was learned. The current state is in the [project report](report.md).

## 24 December 2026

**1. Data** ([#1](https://github.com/rahulxdagar/moneytrail/pull/1), [#2](https://github.com/rahulxdagar/moneytrail/pull/2),
[#3](https://github.com/rahulxdagar/moneytrail/pull/3))
- Loaded 5 million synthetic payments into DuckDB and built tested tables with dbt.
- Found two shortcuts in the data that make models look better than they are: the days after 10 September, and the order
  of the rows. Both are handled and covered by tests.

**2. Risk model** ([#4](https://github.com/rahulxdagar/moneytrail/pull/4), [#5](https://github.com/rahulxdagar/moneytrail/pull/5),
[#6](https://github.com/rahulxdagar/moneytrail/pull/6))
- Wrote the test plan first, then trained XGBoost with and without network features, and used the test days once.
- Network features raise F1 from 14.8 to 47.8 on 9-10 September.

**3. First agent** ([#7](https://github.com/rahulxdagar/moneytrail/pull/7), [#8](https://github.com/rahulxdagar/moneytrail/pull/8),
[#9](https://github.com/rahulxdagar/moneytrail/pull/9), [#10](https://github.com/rahulxdagar/moneytrail/pull/10))
- Added the search over FINTRAC's warning signs, the investigation tools and the agent with a local model.
- Run 1 failed: every report said "dismiss", because the strict answer format lost the conclusion.
- Run 2 worked, but judged only a little better than guessing: 6 of 10 real cases and 5 of 10 false alarms were right.
- Long runs overheated the laptop. Runs now rest between cases, stop when it gets hot, and continue where they left off.

**4. Learning from closed cases** ([#11](https://github.com/rahulxdagar/moneytrail/pull/11))
- Looked for evidence that the risk score doesn't have. Three things helped: outcomes of recent cases, what happens in the
  24 hours after the alert, and the shape of the payments.
- A second model with this evidence raises the AUC on weak alerts from 0.58 to 0.80.

**5. Second agent** ([#12](https://github.com/rahulxdagar/moneytrail/pull/12))
- The agent now starts from a case file prepared by code. It got 17 of 20 real cases and 13 of 20 false alarms right.
- The language model did not add to the decision. The estimate alone is as good.

**6. Report**
- Wrote the project report and this log.
