# MoneyTrail

Banks get far more money laundering alerts than people can check. MoneyTrail is an AI agent that takes an alert, follows
the money from account to account, and writes a case report in which every statement points to the transactions behind
it. A person makes the final decision.

The project is built to answer one question with numbers: **does an AI agent investigate better than a good machine
learning model alone?**

**[Open the visual report](https://rahulxdagar.github.io/moneytrail/)** to see how it works and what came out, in your
browser.

[![The visual report: a money laundering pattern with moving payments, and how many of its kind the model found](docs/images/visual_report.png)](https://rahulxdagar.github.io/moneytrail/)

> **The data is synthetic.** It comes from an IBM simulator, not from a real bank. Results here do not show how the system
> would perform on real transactions.

## Status

| Step | State |
|---|---|
| 1. Data pipeline, quality tests, exploration | Done |
| 2. Risk model that raises the alerts | Done |
| 3. Investigation agent | Second version works, being improved |
| 4. Evaluation: risk model, single LLM call and agent on the same cases | Planned |
| 5. Review app and dashboard | Planned |

## Results so far: the risk model

F1 on the laundering class, with the 95% interval:

| Model | 9-10 September (main result) | Full test period |
|---|---|---|
| XGBoost, only the payment itself | 14.8 (12.0 to 17.7) | 23.4 (20.2 to 26.7) |
| **XGBoost, plus what both accounts did before** | **47.8 (41.6 to 53.0)** | **65.3 (59.9 to 70.3)** |

- On the full test period the model is close to the best published results on this data (63 to 65).
- About 17 of those points come from a flaw in the dataset, so 9-10 September is the main result.
- The model finds 77% of the laundering that follows a named scheme, and none of the rest.

The rules were [written down before the test](docs/risk_model_test_plan.md). See the [full results](docs/risk_model_results.md).

## Results so far: sorting the alerts

About half of the alerts are false alarms. A second model learns from the cases of the two days before how similar alerts
turned out. On 8 September it ranks real cases above false alarms much better than the risk score (AUC, 0.5 is guessing):

| | Risk score | With closed cases |
|---|---|---|
| All 318 alerts | 0.87 | **0.93** |
| 133 weak alerts | 0.58 | **0.80** |

The agent then investigates each case with a local language model (Qwen 3.5, 9B). It follows the money, searches the warning
signs published by Canada's regulator FINTRAC, and writes a report. Code checks that every finding cites real payments.

**So far the language model explains cases, but does not judge them better.** On 40 practice cases the agent reaches an AUC
of 0.88, and the second model alone 0.89. These are development results. The final test of the agent comes in step 4.

Read more: [visual report](https://rahulxdagar.github.io/moneytrail/), [project report](docs/report.md),
[project log](docs/log.md) and [how the agent was developed](docs/agent_development.md).

## What the data shows

From the [data exploration notebook](notebooks/01_data_exploration.ipynb):

- About 1 in 1,000 of the 5 million transactions is laundering.
- **The dataset has a shortcut built in.** After 10 September normal activity stops, but laundering schemes run on. A rule
  that only looks at the date scores F1 48 on the test period without detecting anything. Results will therefore be
  reported both with and without those days.
- **The order of the rows gives away part of the answer.** Within the same minute, laundering transactions appear
  earlier in the file than chance would allow. Transaction IDs are therefore built from the time and a hash, not the row
  number, and a test checks that they give no hint.

## How the data flows

```
Kaggle files -> raw -> staging -> intermediate -> marts        transactions, accounts, currencies (no labels)
                                               -> features     input of the risk model (no labels, IDs or dates)
                                               -> evaluation   labels, laundering schemes, train/validation/test split
```

- **raw**: the files as they are, loaded as text into DuckDB.
- **staging**: correct types and one consistent account ID. The two source files write bank IDs differently.
- **marts**: the tables the agent will be allowed to use. A test fails if a label column ever appears here.
- **features**: what each account did in the 24 and 72 hours before a payment. A test checks that nothing later is used.
- **evaluation**: the answers, kept apart so the agent can't see them.

The split is by time, in whole days, with the same rule as
[IBM's published code](https://github.com/IBM/Multi-GNN): training on 1-6 September, validation on 7-8, test from 9.

## Run it

You need [uv](https://docs.astral.sh/uv/) and about 5 GB of free disk space. On a Mac, XGBoost also needs `brew install libomp`.
No Kaggle account is needed.

```bash
make all      # download the data (about 510 MB), load it, build the tables, run the data tests
make explore  # re-run the exploration notebook
make tune     # search for good model settings on the validation days (about 10 minutes)
make test     # check the Python code
```

`make evaluate` scored the test period. It refuses to run again while `results/risk_model.json` exists, because the test
period should be used only once.

### Run the agent

You also need [Docker](https://www.docker.com/) and [Ollama](https://ollama.com/), about 9 GB for the two models, and a computer
that can run a 9B model. It was built on a Mac with 24 GB of memory.

The alerts come from `make evaluate`. On a fresh copy, delete `results/risk_model.json` first. That repeats the published test,
it is not a new one.

```bash
make guidance     # start the search database and load FINTRAC's indicators
make agent-data   # learn from closed cases, then create the agent's own database, without labels
make investigate  # investigate the 40 development cases (about 75 minutes), then compare them with the labels
```

A stopped run continues where it left off. On a Mac it takes a break when the computer gets hot.

## Data source

[IBM Transactions for Anti Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml),
HI-Small version, under the Community Data License Agreement - Sharing - Version 1.0. The data is not included in this
repository. It is described in Altman et al., [Realistic Synthetic Financial Transactions for Anti-Money Laundering
Models](https://arxiv.org/abs/2306.16424) (NeurIPS 2023).

The warning signs come from FINTRAC, [Money laundering and terrorist financing indicators - Financial
entities](https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/indicators-indicateurs/fin_mltf-eng).
They are downloaded when you run the project and are not included in this repository. FINTRAC has not endorsed this project.
