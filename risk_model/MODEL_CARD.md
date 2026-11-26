# ChillWatch batch rejection-risk model

## Purpose and data

The model estimates plant rejection risk from batch cooling measurements.
Training used 600 synthetic batches generated with NumPy seed 42. Of these,
72 were rejected. A stratified split assigned 480 batches to training and
120 to testing. The synthetic readings cover the first 180 minutes.

## Model and performance

Five-fold stratified cross-validation on the training set gave mean average
precision of 0.644 for histogram gradient boosting, 0.630 for logistic
regression, and 0.629 for random forest. Histogram gradient boosting was
selected. These values are cross-validation results on synthetic data.

## Alert threshold

The team evaluated thresholds from 0.05 to 0.95. Each litre in a missed
rejected batch cost ₹38, and each false alert cost ₹250. A threshold of 0.05
gave the lowest observed test-set cost of ₹77,446. The same test batches
were used to select the threshold, so future cost needs independent evaluation.

HIGH takes precedence at the threshold stored in threshold.json. The contract
sets MEDIUM at 0.35. With HIGH at 0.05, the current outputs are LOW and HIGH.
Risk levels use the full score before display rounding.

## How to read the reasons

For each batch, the scorer replaces one measurement at a time with its median
among accepted training batches and recomputes the score. Cooling time and
the never-reached flag are replaced together. The three largest score
decreases identify observations to show the supervisor. If no replacement
lowers the score, the reasons list is empty.

## Known limits

The reasons describe model behaviour and do not establish why a chiller
failed. The synthetic data and 180-minute observation window limit conclusions
about real plant outcomes and earlier alerts. A missing cooling time encoded
as 195 means the target was still unmet at the end of observation.