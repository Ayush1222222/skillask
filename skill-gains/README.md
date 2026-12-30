# What does a skill add?

One page that shows how much agent skills help, by kind of job, by model and job by job. It uses public SkillsBench runs. We ran none of these tests ourselves.

**To see it:** open `index.html`. It needs no server and no build step. To host it, publish this folder as it is.

## Where the data comes from

- **Jobs, skills and runs:** [SkillsBench](https://www.skillsbench.ai) by BenchFlow and its contributors ([paper](https://arxiv.org/abs/2602.12670)), Apache License 2.0.
- **Cleaned table of runs:** [SkillsBench reanalysis](https://github.com/rrrrr4788/skillsbench-lift-reanalysis) by Haozhe Zhang and Zhen Long ([paper](https://arxiv.org/abs/2611.33943)), MIT License.
- **Changes we made:** we grouped and averaged the runs, left out five setups with fewer than 40 jobs, and wrote our own one-line job descriptions.

The licences, including those of the fonts, are in `licenses/`. The authors have not checked or approved this page.

## Make the data again

Put these files in one folder:

- `normalized_trials.csv` and `task_static_features_87.csv` from the reanalysis (`data/provenance_tables/S02` and `S05`)
- `tasks.json`: the list of tasks in SkillsBench's `website/src/data/tasks-registry.json`

Then run this with Python, pandas and numpy:

```
python build/make_data.py <that folder> build/jobs.txt
```

"Clearly helps" comes from shuffling the runs with and without a skill 20,000 times inside each job and setup (Benjamini-Hochberg, 10%, within each list).
