# Changes after PLAN.md, all made before any test request was run
- The user asked for cheap models and their API credits for everything except the asking. So the pretend user and the judge are Haiku on the key. The asking (`brain`, and `plain`/`none` which it is compared with) stays Sonnet on the plan.
- The first pretend user made up needs. Now the small model only points at needs by number, and code answers with the need's own words, or "You decide".
- The judge now splits each need into parts, must quote the brief word for word (checked by code), looks twice, and a third time where the two differ. Checked against 72 hand labels: 70 the same (first version: 66). Pretend user: 27 of 28.
- Each request is run twice per way instead of once, to lower chance.
- After the run, a sample of test briefs is labelled by hand without looking at the judge's verdicts.
