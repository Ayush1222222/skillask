# Results: routine non-website tasks (60 runs)

| Option | Works | Holds up |
|---|---|---|
| A no skill | 75 of 75 | 158 of 190 (83%) |
| B scoring step only | 75 of 75 | 167 of 190 (88%) |
| C matching skill | 70 of 75 | 148 of 190 (78%) |
| D matching skill and scoring step | 71 of 75 | 155 of 190 (82%) |

Frozen scores. After the fact, recheck.py found that 10 of the misses of C and 10 of D come from test files with only one to three orders: the skill refuses a file when more than 5% of the rows are bad. With 60 good orders and one bad one, C and D handle it 5 times of 5. The skill's extra question before removing an entry accounts for all misses on "works" (the tests give no answer to it, a person would).
So: the skills did not help. That they hurt is not shown.
The scoring step gave Works 3 every time and Holds up 2 in 29 of 30 runs; only Liked moved, between 1 and 2.

## Blind vote (12 results, one per cell, votes.txt)

| Option | Tracker | Shop report | Guide | Average |
|---|---|---|---|---|
| A no skill | 4 | 4 | 3 | 3.67 |
| B scoring step only | 5 | 3 | 5 | 4.33 |
| C matching skill | 3 | 5 | 5 | 4.33 |
| D matching skill and scoring step | 4 | 5 | 4 | 4.33 |

Three scores per option: no reliable winner. The page was rebuilt (vote5.py) before these scores, with the same results and codes.
