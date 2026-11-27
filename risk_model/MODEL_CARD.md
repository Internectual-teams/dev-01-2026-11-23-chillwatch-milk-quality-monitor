## Risk levels and alert threshold

The scorer assigns LOW for scores below 0.35, MEDIUM for scores from
0.35 up to but excluding 0.70, and HIGH for scores of 0.70 or above.
These fixed bands tell supervisors how to interpret a batch's score.

The separate alert cutoff in `risk_model/threshold.json` is 0.05.
We selected it by comparing thresholds from 0.05 to 0.95, counting
₹38 per litre for a missed rejection and ₹250 for a false alert.
On 120 synthetic test batches, 0.05 gave the lowest observed cost of
₹77,446. Future cost needs evaluation on fresh batches.

The two thresholds serve different decisions. For example, a score of
0.10 qualifies for an alert under the cost rule and carries a LOW label
on the dashboard. The HIGH label starts at 0.70.