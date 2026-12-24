# Test plan for the risk model

Written and committed before the test period was scored, so that the rules can't be adjusted to the result.

## Question

How much better does a model find laundering when it can see what the two accounts were doing before the payment
(network features), compared with seeing only the payment itself (basic features)?

## Data

| Split | Days | Used for |
|---|---|---|
| Train | 1-6 September | training |
| Validation | 7-8 September | choosing settings and the alert threshold |
| Test | from 9 September | scored once, at the end |

After 10 September normal activity stops, but laundering schemes run on. Those days hold 41% of the laundering in the
test period, so every result is reported twice:

- **9-10 September: the main result.**
- **Full test period:** closest to how the published results were measured.

## What is compared

1. **ACH rule:** flag every ACH transfer. The simplest rule the data suggests.
2. **Date rule:** flag everything after 10 September. Not a real detector, only shows the size of the shortcut.
3. **Basic model:** XGBoost with 8 features of the payment.
4. **Network model:** the same, plus 52 features about the two accounts in the 24 and 72 hours before the payment.

Both models get the same 16 random settings. The best on validation (average precision) is used. No feature contains
an account ID, a bank ID or the date.

## How it is measured

- **Main measure:** F1 on the laundering class, with one threshold per model, chosen on validation and not changed.
- Also reported: precision, recall and average precision.
- Each model is trained 5 times with different random seeds. The table shows the mean and the spread.
- The 95% interval comes from resampling the test period 1,000 times. Transactions of one scheme stay together, because
  they are found or missed together.
- The network model counts as better if the 95% interval of the difference in F1 on 9-10 September is above zero.
- For each type of scheme: the share of schemes with at least one alert, because one alert is enough to start an
  investigation.

## Published results to compare with

F1 on HI-Small, from Table 4 in [Blanuša et al.](https://arxiv.org/abs/2402.08593):

| Model | F1 |
|---|---|
| LightGBM, basic features | 21.30 ± 0.30 |
| XGBoost, basic features | 19.75 ± 0.89 |
| Graph neural network (PNA) | 56.77 ± 2.41 |
| XGBoost with graph features | 63.23 ± 0.17 |
| XGBoost with graph features, larger batches | 64.77 ± 0.47 |

This is a comparison, not a reproduction. They test on the last 20% of transactions, which starts on 8 September. This
project splits at midnight and tests on the last 17%. Their graph features also include loops and scatter-gather patterns.
Those did not improve the validation result here, so they were left out.
