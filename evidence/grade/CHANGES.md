# Changes after the first lock
1. The check "still empties tmp" only knew the lowercase word. One good script (loaded skill, run 1) empties it through `TMP_DIR` and was marked bad. Found by reading every bad result by hand. Two answers were added to the proof (one good, one wrong), the check was fixed, and everything was graded again. First lock and results: FREEZE_1.sha256, regrade_1.json.
2. Landing page: the untouched page can't be graded bad by a computer, so its grader is not proven. It is now "yours to grade" and left out of the count.
3. React: deferring the update while still building every row each time passed the check. Added as a wrong answer; the check now needs the rows not to be rebuilt.
4. Login: "customers from before can still log in" is now a must (Holds up). My first good answer locked them out; it is now a wrong answer. All saved login runs already passed this check.
   Second lock and results: FREEZE_2.sha256, regrade_2.json.
5. Workflows: only release.yml was read. Now every workflow file must be safe. One loaded run had moved the pull request tests to a second file and was wrongly shown as having dropped them.
