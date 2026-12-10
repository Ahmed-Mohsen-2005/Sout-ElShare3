# Confidence rubric v1 (task M2-11, first version)

Each scenario gets a label from points computed in `services/analytics/analysis.py::confidence`. Labels are never set by hand.

| Check | +1 point when |
|---|---|
| Sample size | 100 or more agents |
| Repeat-run stability | SD of stated intent across repeated runs (same population, different behavioural noise seeds) is 5 points or less |
| Data behind the budget share | the category's budget share is published data (not an assumption) |
| Social dynamics | no herding flag (opinion spread fell by 35% or less) |
| Precision | 95% bootstrap interval of stated intent is narrower than 20 points |

-2 points when a scenario changes the ad message but the engine cannot read text (rules engine).

5 points = higher, 3-4 = moderate, 2 or less = low. Until the hold-out Arab Barometer benchmark (M2-09, M2-10) exists, the label is capped at **moderate**. Owner M2 replaces this rubric with the benchmark-based one.
