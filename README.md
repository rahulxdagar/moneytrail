# MoneyTrail

Banks get far more money laundering alerts than people can check. MoneyTrail is an AI agent that takes an alert, follows
the money from account to account, and writes a case report in which every statement points to the transactions behind
it. A person makes the final decision.

The project is built to answer one question with numbers: **does an AI agent investigate better than a good machine
learning model alone?**

> **The data is synthetic.** It comes from an IBM simulator, not from a real bank. Results here do not show how the system
> would perform on real transactions.

## Status

| Step | State |
|---|---|
| 1. Data pipeline, quality tests, exploration | Done |
| 2. Risk model that raises the alerts | Next |
| 3. Investigation agent | Planned |
| 4. Evaluation: risk model, single LLM call and agent on the same cases | Planned |
| 5. Review app and dashboard | Planned |

## What the data shows so far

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
                                               -> evaluation   labels, laundering schemes, train/validation/test split
```

- **raw**: the files as they are, loaded as text into DuckDB.
- **staging**: correct types and one consistent account ID. The two source files write bank IDs differently.
- **marts**: the tables the agent will be allowed to use. A test fails if a label column ever appears here.
- **evaluation**: the answers, kept apart so the agent can't see them.

The split is by time, in whole days, with the same rule as
[IBM's published code](https://github.com/IBM/Multi-GNN): training on 1-6 September, validation on 7-8, test from 9.

## Run it

You need [uv](https://docs.astral.sh/uv/) and about 2 GB of free disk space. No Kaggle account is needed.

```bash
make all      # download the data (about 510 MB), load it, build the tables, run the data tests
make explore  # re-run the exploration notebook
make test     # check the Python code
```

## Data source

[IBM Transactions for Anti Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml),
HI-Small version, under the Community Data License Agreement - Sharing - Version 1.0. The data is not included in this
repository. It is described in Altman et al., [Realistic Synthetic Financial Transactions for Anti-Money Laundering
Models](https://arxiv.org/abs/2306.16424) (NeurIPS 2023).
