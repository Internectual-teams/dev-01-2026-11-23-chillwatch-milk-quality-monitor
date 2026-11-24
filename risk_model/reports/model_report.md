# ChillWatch cost-aware model

Five-fold stratified cross-validation used the 480 training batches.
PR-AUC is reported as average precision for the REJECTED class.

| Model | Mean CV PR-AUC | Fold standard deviation |
| --- | ---: | ---: |
| Logistic regression | 0.630 | 0.117 |
| Histogram gradient boosting | 0.644 | 0.157 |
| Random forest | 0.629 | 0.135 |

Selected model: **Histogram gradient boosting**.

## Alert threshold

We evaluated 91 thresholds from 0.05 to 0.95 on 120 synthetic test batches.
Each missed litre costs Rs 38 and each false supervisor visit costs Rs 250.

| Result | Value |
| --- | ---: |
| Selected threshold | 0.05 |
| Total cost at selected threshold | Rs 77,446 |
| Total cost at threshold 0.50 | Rs 322,302 |
| Missed rejected batches | 2 |
| Litres in missed batches | 1,742 |
| False supervisor visits | 45 |

![Total alert cost by threshold](cost_vs_threshold.png)

The selected cost is the minimum observed on the same test batches used to
choose the threshold. A fresh set of batches is needed to estimate future cost.
