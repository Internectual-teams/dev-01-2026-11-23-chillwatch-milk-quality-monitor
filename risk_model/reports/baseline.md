# ChillWatch baseline model

Trained StandardScaler + LogisticRegression on 480 synthetic batches.
The stratified test set contained 120 batches, including 14 rejected batches.

| Metric for REJECTED | Test result |
| --- | ---: |
| Precision | 0.636 |
| Recall | 0.500 |
| F1 | 0.560 |
| PR-AUC (average precision) | 0.552 |

At the default 0.5 threshold, the model caught 7 rejected batches,
missed 7, and raised 4 false alarms.

These results use synthetic data and cooling readings through minute 180.
Performance at earlier warning times still needs to be evaluated.
