# SkillAsk: what we know so far

Running report, last updated 30 December 2026. It is added to after every test. Until that day SkillAsk was called SkillGate, and the test records still say so.

**How to read the labels**

| Label | Means |
|---|---|
| FACT | Measured, and the gap was large or showed up more than once |
| HINT | Measured, but on too few cases to rely on |
| TASTE | One person's scores. True for that person |
| BET | We believe it, nobody has tested it |

## Corrections

Found on 29 December 2026 while the paper was rewritten and every number was checked again. They apply to everything below.

- **The voter is the author of this project.** "Blind" below means that the labels were hidden. The bold style itself is easy to recognise, so read the votes as one person's stated taste.
- **Five of the 11 projects were used to pick the bold style, so they can't confirm it.** On the six later ones: 5 wins and 1 tie, 4.17 against 2.50, p 0.06. The gap over all 11 is 1.73.
- **"One missing sentence" was one to three sentences**, depending on the job (26).
- **The needs test has 56 different needs, each checked in two runs** (112 checks).
- **"72% of the first four questions brought something new" (31) could not be worked out again** from the saved data. Don't rely on it.
- **The "hand-written" answers and labels were made with AI help.**

## The short version

- SkillAsk gets the right skill loaded far more often than Claude does by itself, but it still misses some: 12 of 80 on the newest test.
- Skills change **how results look and read** much more than whether they work. On ordinary tasks the model already works without one.
- What people like and what passes tests are two different things, so we measure both.
- The router loads the right skill in about 85% of new messages that need one, but also loads one in 13 to 23 of 80 that need nothing (9). A fix for its silence failed on new messages and was undone (18).
- **Claude judges a named skill well.** We named the right skill in one line: Claude opened it in 24 of 24 real jobs and 2 of 24 tiny ones (19c). Graded again with a proven grader, 9 of 11 projects were good in both runs with the skill loaded, and 10 of 11 without any skill: no visible difference (19d). Whether naming does better is not known.
- On hard analysis, giving the model steps made it worse on one of two tasks. Adding "make sure the method fits the data" seemed to win that back, but on fresh data it changed nothing. So: state the goal (20, 21).
- **For reliability, knowing the situation matters more than any skill we tried.** Told how a program is used in daily life, plain Haiku got 11 of 13 jobs right. With that one sentence left out, five of nine jobs broke, and skills repaired few of them (25, 26).
- **So the brain should ask.** On two jobs it had never seen, its questions took Haiku from 1 of 8 to 7 of 8 (28).
- **SkillAsk now works as an MCP server.** In a simulation, Claude chose the right skill from the router's short list for 30 of 30 new jobs, and none for 30 of 30 messages that need none (41). On one job the finished program got better with its questions (45).
- The largest gap is not technical: nobody outside this project has seen it yet.

## The three buckets

| Bucket | The question | How we measure it |
|---|---|---|
| **Liked** | Does a person enjoy seeing, reading or using it? | Blind scores from 1 to 5. No computer check stands in for this |
| **Works** | Does it do what was asked? | Automatic tests of what the request says |
| **Holds up** | Does it survive real life? | Automatic tests of trouble the request never mentions: bad input, odd names, a locked file, two clicks at once |

## What holds as research

### Skills and quality
1. **FACT (TASTE): asking for a bold look makes a big difference to this voter.** Bold scored 4.6 against 2.8 for a plain request over the five projects it finished (2.7 over all six), then 4.7 against 2.0 on three new apps. Both votes were blind.
2. **FACT: computer checks do not predict what this voter likes.** Over 58 pages, scores and checks were unrelated (correlation -0.14). Scores went up with the "signs of AI slop" that design skills warn about (+0.41).
3. **FACT: on ordinary coding tasks a plain request is already hard to beat.** In our main test, hidden tests passed 208 of 208 without SkillAsk and 207 of 208 with it, and blind AI judges saw no reliable difference. In a separate search for hard tasks, Haiku with no skill fully solved 32 of 38 runs, and four of the six misses were by a single check.
4. **HINT: one skill can be good at all three buckets.** Version b was fully right in 9 of 9 apps, against 6 of 9 for Bold and 8 of 9 for no skill. All four versions were perfect on the app nobody had seen, so the gap comes from two apps.
5. **HINT: adding rules for safety costs some beauty.** Version b scored 4.0, Bold 4.7.
6. **Not shown: that scoring the task first is what helped version b.** It differs from the other versions in more than that one line. Finding 14 tested the line alone: it did not clearly change the results.

### Choosing the skill
7. **FACT: Claude rarely opens an installed skill by itself.** Haiku opened the right one in 1 of 16 runs and Sonnet in 3 of 8. SkillAsk delivered it in 16 of 16 and 8 of 8. The price: the first router also added a skill in 2 of 8 messages that needed none.
8. **FACT: the newer router copes much better with a big library.** Same 100 difficult prompts, 80 of which need a skill:

   | Skills in the library | First router: right skill loaded | Newer router: right skill loaded | First router: loaded one when none was needed | Newer router |
   |---|---|---|---|---|
   | 30 | 65 of 80 | 58 of 80 | 5 of 20 | 0 of 20 |
   | 300 | 50 of 80 | 58 of 80 | 7 of 20 | 0 of 20 |
   | 3,000 | 41 of 80 | 50 of 80 | 10 of 20 | 0 of 20 |

   The newer router stays quiet more often, which costs it some right picks in a small library. At 30,000 only an earlier version of it was tested: 36 of 80, against 32 of 80 for the first router. This table is about the router before the changes of 29 December.
   *Correction: an earlier version of this report said the newer router had not been tested with a big library. That was wrong.*
9. **FACT: the newer router interrupts more than we thought.** On 160 new messages it loaded a skill in 13 of 80 that needed none with 31 skills, 20 with 300 and 23 with 3,000. With 31 skills, 11 of the 13 are small questions or tiny jobs on a skill's own topic, such as changing one value in a Dockerfile. It matches the topic, not whether help is needed. *Correction: an earlier exam (1 of 38) made it look much quieter. It held few messages of this kind.*
10. **HINT: spotting "build me something" by its wording mostly works.** 18 of 23 found on a hidden test, 1 wrong pick in 23.

11. **HINT: reading the skill's text helps a little, cutting it into chunks adds nothing we can see.** 130 prompts, 104 of which need a skill, newer router:

    | What the router reads | Best guess right, 30 skills | Best guess right, 300 skills | Wrong skill loaded, 300 skills |
    |---|---|---|---|
    | Name, description and triggers only | 94 of 104 | 88 of 104 | 9 of 130 |
    | Also the text, as one block | 99 of 104 | 93 of 104 | 4 of 130 |
    | Also the text, in chunks (what we use) | 98 of 104 | 94 of 104 | 4 of 130 |

    Our skills are about 270 words, so there is little to cut. Chunks may matter for skills of several thousand words. Not tested.
12. **FACT: a vector database is not needed at this size.** Searching 30,000 skills takes about 15 ms of a total of 150 ms, and the files take about 150 MB. Most of the time goes to the two small models. A vector database would find the same skills, not better ones.

### Other kinds of tasks
Three everyday tasks (clean a shop's orders, a spending tracker, a guide for a program), four options, 60 runs with Haiku. The scores are one blind vote on 12 of those results.

| Option | Liked (3 scores) | Works | Holds up |
|---|---|---|---|
| No skill | 3.7 (4, 4, 3) | 75 of 75 | 158 of 190 |
| Scoring step only | 4.3 (5, 3, 5) | 75 of 75 | 167 of 190 |
| Matching skill | 4.3 (3, 5, 5) | 70 of 75 | 148 of 190 |
| Matching skill and scoring step | 4.3 (4, 5, 4) | 71 of 75 | 155 of 190 |

Scores in brackets: tracker, shop report, guide.

13. **FACT: on these three tasks the skills did not make results work better.** They look slightly worse, but most of that comes from our own test: the files had one to three orders, and the skill refuses a file when over 5% of it is bad. So harm is not shown.
14. **HINT: asking the model to score the task first does little.** It gave nearly the same ratings to every task. Holds up was 88% with it and 83% without.
15. **TASTE: no option clearly won the vote.** The three with extra instructions tie at 4.3 against 3.7, but that is three scores each, and one point on one score moves an average by 0.3. The gap is far smaller than for websites (4.7 against 2.0).
16. **HINT: liking and testing disagree here too.** The two shop reports scored 5 passed the fewest hidden tests (9 of 14). The one scored 3 passed the most (13 of 14). Both favourites showed a check of the totals, which may be why.

16b. **HINT: details a skill names are often fixed, and some it leaves out stay broken.** Found by looking again at the 60 runs above, only at the biggest misses. "Set encodings explicitly" took one crash from 5 of 5 runs to 0 of 5. Saving at the same moment, which the skill doesn't mention, stayed at 5 of 5. Not every case fits: one miss fell from 5 to 1 without a direct mention. Table in SKILL_TEST_PLAN.md.

### Why the right skill is not loaded
17. **FACT: in small and medium libraries most of the loss is in the last step, not in the search.** Out of 104 messages that need a skill:

    | Skills | First choice wrong (search) | First choice right, but stayed silent |
    |---|---|---|
    | 30 | 6 | 24 |
    | 300 | 10 | 20 |
    | 3,000 | 19 | 20 |

    With 3,000 skills the search loses about as much. In 12 of the 24, one small model gave a score so low that it alone blocked the skill, and in 4 more it was one of two reasons. That model was trained on web searches, which may be why (a guess).
18. **Tested and dropped: taking away that block.** It looked good on the messages we had studied:

    First look (studied messages). The same model still ranks, but can't block alone:

    | Test | Right skill loaded, now | Without the block | Loaded when none was needed |
    |---|---|---|---|
    | 30 skills, 104 messages | 74 | 86 | 0 to 1 of 26 |
    | 300 skills, 104 messages | 74 | 83 | 0 to 1 of 26 |
    | Five other message sets, 120 messages | 113 | 114 | 8 to 9 of 125 |

    On 160 new messages that nobody had read, the gain was gone:

    | Skills | Right skill loaded, before and after (of 80) | Loaded when none was needed (of 80) |
    |---|---|---|
    | 31 | 68, 70 | 13, 15 |
    | 300 | 67, 68 | 20, 22 |
    | 3,000 | 64, 65 | 23, 25 |

    **Undone.** The two tables use different messages, so 70 of 80 can't be compared with 86 of 104. What counts is before against after on the same messages. AI models wrote and labelled the new messages, and unclear ones were left out.
19. **HINT: the block also hid some of the benefit of reading the skill's text.** Without it, adding the text loads the right skill 83 times instead of 78 (300 skills: 5 better, 0 worse). Chunks and one block still tie, 83 each.

19b. **FACT (10 small projects, twice, Haiku): Claude judges a named skill well.** We named a skill in one line instead of loading it. When it was the right one Claude opened it in 20 of 20 runs, when it was the wrong one in 0 of 20. The wrong ones were about another topic, so this does not yet show what Claude does with a tiny job on the skill's own topic. As built, the line also came up in 10 to 15 of 80 messages that needed nothing, over our limit of 8, so it is not turned on.

19c. **FACT (12 new projects, twice, Haiku, 144 runs): Claude opens a named skill for real jobs and mostly leaves it alone for tiny ones.** It opened the skill in 24 of 24 real jobs and in 2 of 24 tiny ones (both from 1 of the 12 projects). It decided this before it had seen the file. All 18 tiny edits were made, with no extra lines, in all three ways. The 6 question runs changed nothing; nobody checked the answers. Cost for 48 runs: $0.136 loaded, $0.110 named, $0.077 without. On its own the router would have picked the right skill for 7 of the 12 real jobs and stayed silent on 5.

    **WITHDRAWN: all quality numbers of the real jobs** (things done 63, 68, 67 of 72; rule problems 11, 5, 11), and the claim that the loaded skill did no better than no skill. Two faults, both ours:
    - **Claude could read the scoring rules.** The opened skill file held the rule list. The loaded text does not.
    - **The scoring was wrong.** It searched the text for words, comments included. Correct code lost a point because a comment said "replacement for time.sleep(1)". It also counted the skill's own preferences, such as no `SELECT *`, as if they were quality.

19d. **HINT (11 projects, twice, Haiku): on these real jobs a loaded skill made no visible difference to whether the work was good.** Good in both runs: 9 of 11 projects with the skill loaded, 10 of 11 without a skill. By run: 20 of 22 both ways. Without a skill nearly everything was good already, so this set is too easy to show a difference.
    - What failed: three workflow files that can't be read because of a colon in one line (one with the skill, two without), and one Docker file that copies a file that doesn't exist (with the skill).
    - Shown, not part of the grade: on the login job, both runs with the skill slowed down password guessing and closed the login to other websites; neither run without it did. On the database job, one of the two runs with the skill did not write the index it needs; both runs without it did.
    - It is a hint because we had already seen these answers when we wrote the grader. The named-skill runs are left out: Claude could see the rules there. The landing page is left out too: only a person can grade how it reads.
    - How we grade now: [GRADING.md](GRADING.md). The grader gets all 91 hand-written answers right, good and bad. Getting there took several fixes, five of them after the first lock; all are noted beside the grader. One of those fixes changed a result: a good cleanup script had been marked bad.
    - Docker, Terraform, workflow and cleanup script were read, not run.

### Hard tasks: one right answer, any route
Two analysis tasks, four data sets each, Haiku, 48 answers per way of asking. The computer knows the right answers.

| How we asked | Sensors | Leaflets | Both |
|---|---|---|---|
| A. The goal only | 17 of 24 | 24 of 24 | 41 of 48 |
| B. Goal + "make sure the method fits the data" | 21 | 19 | 40 |
| C. Goal + the steps a sensible person might give | 19 | 12 | 31 |
| D. The same steps + that sentence | 23 | 21 | **44** |
| E. Goal + our "look first" skill | 22 | 9 | 31 |

20. **Not confirmed: "add one sentence telling it to check the steps".** In the first test (table above) the sentence beat the steps alone on 7 of 8 data sets and lost on none (44 against 31 of 48, p 0.02). We repeated it on 12 fresh data sets, sent the way SkillAsk would send it: **43 of 72 with the sentence, 43 of 72 without** (better on 4, worse on 2). In the first test the sentence stood in the user's message, in the second it came through SkillAsk's hook. So either the first result was luck, or the sentence only works inside the message. We can't tell which. *Correction: this was labelled FACT.*
21. **HINT: steps can narrow its view.** On leaflets, C scored exactly 3 of 6 on all four data sets, against 6 of 6 with the goal alone. It did not follow the steps blindly: it allowed for the weather, which the steps left out. But it mostly never looked for an effect that arrives weeks later.
22. **The "look first" skill is not shown to help.** We predicted it would win on both tasks. All 8 runs hit the 120 second limit and two gave no answer, so this shows it can't be used under that limit, not that its advice is bad. It was better on sensors (22 against 17) and much worse on leaflets (9 against 24).

23. **HINT: the harm from steps depends on the task.** On three new kinds of task (how long parts last, which treatment works, what a new sign brings in) Haiku with the user's steps got 36 of 36 right in a first look. The checking sentence had nothing to repair here, and it did not help on fresh data for the two older tasks either (20). It is not turned on.
24. **TASTE (one person, 10 reports, blind): a convincing wrong report did not fool the user.** They guessed the number of right answers exactly for 9 of 10. They would act on the mostly right reports (4.0 of 5) and not on the mostly wrong ones (1.6). Both were almost equally easy to follow (4.8 and 4.4), so **easy to read does not mean right**. Several reports shared the same charts, which makes comparing easier, and this person had been sent our report about these tasks. Other people may do worse.

### Asking first, and reliability (29 December, evening)
Haiku builds, hidden tests check. They switch the program off in the middle, start several copies at once and lock files.

25. **FACT: told the situation, Haiku builds reliable programs without a skill.** In 11 of 13 jobs at least 3 of 4 runs were fully good. The exceptions: address lists (0 of 4) and renaming pictures (ran out of time, so it shows nothing).
26. **FACT: leave out one sentence about daily life, and many of these jobs break.** We tried it on nine jobs, 4 runs each:

| Job | Told | Not told | Not told + our skill | Not told + GitHub skill | The brain asks |
|---|---|---|---|---|---|
| Shop stock, four tills at once | 4 of 4 | 0 | 0 | 0 | 4 * |
| Deliveries, runs every night | 4 | 0 | **4** | 0 | 4 * |
| Reminders, started again after trouble | 4 | 0 | 0 | 0 | 4 * |
| Money between pots, laptop switches off | 4 | 0 | 0 | 0 | **4** |
| Invoices, three people at once | 4 | 1 | 3 | 2 | **3** |
| Report, backup, bank statement, visitors | 3 or 4 | 4 | not tested | not tested | not tested |

   \* The brain was improved because of these three jobs, so they are no proof. The two below them are: it had never seen them.
   General advice ("be careful, think of edge cases") was tried on the first three: 0 of 12.
27. **HINT: the right skill can stand in for the missing sentence, but rarely.** Our data skill did it for deliveries (4 of 4) and maybe invoices (3 of 4, against 1). The GitHub skills Sonnet found closest did not clearly help on any of five jobs. These were only two GitHub skills (python-error-handling and idempotency-keys), not all of GitHub.
28. **HINT: asking works, on new jobs too.** The situation came out in 10 of 10 conversations, and good results went from 1 of 8 to 7 of 8. Those 8 builds rest on 4 conversations, two for each job. By our own rule (3 more of 4) it helps on one of the two jobs; the other missed by one run. The pretend person knew the answer and gave it in full. Real people skip.
29. **FACT: a long brief can harm.** The first brain wrote a detailed brief with its own additions. Haiku then ran out of time in 4 of 4 runs on one job, and on another wrote programs that sent nothing without an extra option. Now code passes on only what the person answered.
30. **FACT: more thinking steps did not make better questions.** On 14 pretend people, the long version with fixed steps found 88% of their needs, a plain "ask if needed" 89%, no questions 21%. The long one cost about twice as much.
31. **HINT: the first four questions do the work.** 72% of them brought something new, the next four 16 to 23%, later ones nothing. So the brain stops after two rounds.
32. **HINT: a cheap model asks worse.** Haiku found 75% of the needs, Sonnet 89%. Haiku did notice 6 of 6 times that a complete request needs no questions.
33. **HINT: some gaps are facts, not skills.** Claude's file reader shows a UTF-16 file as normal text, so Claude can't know. On the address lists, no skill, advice, our skill and GitHub's all got 0 of 6. One line per file from a small free program made the result right in 6 of 6. It still broke in 6 of 6 when an office changed its format later. The idea came from this very job, so it needs a new one.

34. **HINT: on pages without a server, no skill was clearly more reliable.** Three pages, 23 finished ones. Trouble checks passed: no skill 31 of 34, ours 29 of 32, GitHub's uiux 31 of 32, GitHub's frontend-ui-engineering 34 of 40, one line of advice 16 of 16 (two pages only). uiux was the best of the four on the requested features too (31 of 31; ours 30 of 31, no skill 26 of 29). The one line "make it bold, with great care" ran out of time in 6 of 8 tries. Beauty: see 36.
35. **The big swings don't come from the grading.** 80 saved programs were graded again one at a time on a quiet PC: 80 of 80 got the same grade. Without the situation, 0 of 4 stock programs had a lock; with it, 4 of 4. Time-outs can still depend on the PC and the network.

36. **TASTE (one voter, blind, 13 pages): ours scored highest, but not by enough to pass our own mark against no skill.** The marks were fixed before the runs: 1 point above no skill, and 0.5 above the best GitHub skill.

    | Way | Cinema | Habits | Quiz | Average |
    |---|---|---|---|---|
    | Our bold skill | 4 | 3 | 4 | **3.67** |
    | No skill | 3 | 2 | 4 | 3.0 |
    | GitHub: uiux | 3 | 4 | 2 | 3.0 |
    | GitHub: frontend-ui-engineering | 4 | 2 | 3 | 3.0 |
    | One line of advice | no page | 3 | no page | 3.0 (one page) |

    Against no skill: +0.67, **mark missed**. Against GitHub: +0.67, **mark passed**, but on three pages, and uiux won the habit calendar. Scores and test results were unrelated again (correlation -0.09 over 13 pages).
37. **FACT (TASTE, one voter): over all three website votes, the bold style never lost to no skill.** The first two votes used the original Bold, the last one its longer successor (now in the library), so this is about a style, not one fixed skill. 11 projects scored both ways: 10 wins, 1 tie, average 4.4 against 2.6 (paired sign-flip test, p 0.002). The first five projects are also where we discovered it, out of ten options. Counting only the six later projects: 5 wins, 1 tie, 4.2 against 2.5 (p 0.06).
38. **HINT: the gain shrinks when the page is a working tool.** The gap was 1.8 on the first five projects, 2.7 on the three apps and 0.7 on the last three pages. We don't know why. No skill also scored its best there (3.0).

39. **HINT: without the question, the shop program also loses sales, not only refuses them.** We ran the 8 saved shop programs again, 12 sales at once, without the artificial slow disk of the first test. Without the question 27 of 48 sales were counted right, 9 crashed and 12 were sold but never counted. With the question it was 48 of 48. One run per program, one job, one PC. The slow disk had mostly hidden the lost sales. Evidence: `site/build/evidence/`.

40. **HINT: a small free model on a laptop can ask useful questions, but not reliably.** `qwen3:1.7b` ran on this PC through Ollama. It asked who uses the program or how often for 5 of 5 vague requests in the terminal and 4 of 5 through the web page, and left two complete requests alone. It asked nothing about "Write stock.py for our shop." in 2 of 10 tries, and named the wrong skill most of the time. We changed its instructions while looking at these same requests. Whether its questions lead to better programs is untested: the 7 of 8 result (28) used Claude Sonnet. Details: LOCAL_MODELS.md in the public repository.
41. **FACT: a good model with a short list picks skills far better than the router alone.** 60 new messages, written by another AI after the code was finished: 30 real jobs, 30 that need nothing.

    | Who chooses | Right skill | Needless skill |
    |---|---|---|
    | Router alone, before | 25 of 30 | 8 of 30 |
    | Router alone, with the new tiny-job check | 25 of 30 | 6 of 30 |
    | Sonnet, from the router's five best, first instructions | 29 of 30 | 0 of 30 |
    | The same with the instructions we published | **30 of 30** | **0 of 30** |

    The right skill was in the short list 30 of 30 times. The instructions changed because of a real chat (44), not because of these messages. Limits: simulated, one run each, ten messages for each call, messages and labels by a model.
42. **HINT: a small local model can choose between skills, but not whether one is needed.** `qwen3:1.7b`, choosing from all 32: 9 of 12 real jobs right, but it named a skill for 6 of 6 tiny ones. From the short list: 10 of 10 real jobs, and 5 of 8 needless ones. So with a local model, the router now decides whether, and the model only which.
43. **FACT: our tiny-job check looked better than it is.** On the messages we had seen while writing it, needless skills fell from 6 to 0 of 22. On unseen ones only from 8 to 6 of 30.
44. **HINT: Claude Code uses the MCP server by itself, once the instructions are clear.** Real sessions with Sonnet, one try each:

    - With our first instructions ("larger changes") it skipped SkillAsk for "our dashboard is slow, fix it". Now they say to call it first for any fix, build, test or review. Then it called it in 3 of 3 such requests, and left a question and a one-line edit alone.
    - The full path worked: questions in the chat, a GitHub search after the yes, six skills with stars and licence, the chosen one handed over. The first result was for mobile apps. Claude said so, so its judgement is still needed.
    - It wasn't always right: for "checkout charges people twice" it suggested our test-writing skill.
    - **Forms are off by default.** `claude -p` says it can show them and closes them at once. Driven by another program, it never answered and the call hung.
45. **HINT: the custom questions made one program better.** Fixed questions alone passed 18 of 32 hidden checks, with the custom ones 24, and the request alone 12. **No program passed all eight of its checks**, the best passed seven. Most of the gain is one fact, how long a loan lasts, which all four sessions asked for. The limit of three tools for a member was never asked, so no program has it. The eight programs that were not told made up 7 or 14 days. Five of the six extra checks come from the custom questions, the sixth depends on timing (graded twice more: 12, 19 and 24). One job, simulated person, Sonnet asked, Haiku built.

### What other people found
Their numbers, not ours.
- **Finding the skill matters more as libraries grow.** With 1,000 irrelevant skills added, agents loaded the right one 27% of the time instead of 74% (*Lost in Implicit Routing*, 2610.18522).
- **Skills help on average, but not everywhere.** Over 87 tasks the pass rate rose from 34% to 51%, but 13 tasks got worse. Natural science gained 29 points, software 12 (*SkillsBench*, 2602.12670).
- **Skills an AI wrote for itself scored 8 to 12 points below no skill** (same paper). This is a warning for our skill-maker idea.
- **Asking the model whether it needs the skill barely works:** it says yes over 91% of the time in 14 of 15 tests. Keeping records of results with and without the skill works better, and most of that gain is knowing which *kinds* of task benefit (*SkillDelta*, 2609.32274).
- **A skill helps when it tells the model something it doesn't know.** Where the task already named the place to look, it made no difference (*What Makes an Agent Skill Effective*, 2612.12725; most of its skills gave the answer away).
- **Whole text, not chunks.** *SkillRouter* (2603.22455) reads each skill as one text. Models trained on skills do better: 81 against 54 for the small one we use (*SkillRet*, 2605.05726).
- **GitHub projects mostly suggest instead of load.** `studiogo/skill-router`, `blencorp/claude-code-kit` and `garrytan/gstack` name one to three skills and let Claude decide. We saw no accuracy numbers, so this is a design idea, not evidence.

## Where SkillAsk is needed, and where it isn't

Updated after every test.

| Where | Needed? | Evidence |
|---|---|---|
| Getting an installed skill used at all | **Yes** | Claude alone 1 of 16 and 3 of 8. With SkillAsk 16 of 16 and 8 of 8 (7) |
| How websites look | **Yes, for people with your taste** | Three blind votes, one voter: 10 wins and 1 tie in 11 projects (37). Smaller gain in the last vote (36) |
| Large skill libraries | **Probably** | Outside paper: 74% falls to 27%. Our router holds up better than our first one, but we have not tested Claude alone with a big library |
| Everyday coding | **Not so far** | 208 of 208 without, 207 of 208 with (3) |
| Finding out how the result will be used | **Yes, the best new result** | One missing sentence broke 5 of 9 jobs; asking brought it back (26, 28) |
| Reliability, when the situation is told | **No** | 11 of 13 jobs good without a skill (25) |
| Facts about files that Claude can't see | **Probably** | 0 of 6 to 6 of 6 for the first result, at no cost (33) |
| Everyday data, tools and guides | **Not so far** | 60 runs, no gain in tests or votes (13, 15) |
| Hard tasks with the rules written down | **No** | 48 of 48 without help |
| Hard tasks with hidden traps | **Not so far** | The goal alone got 41 of 48, and nothing we added clearly beat it (20, 22) |
| Small questions and tiny jobs on a skill's own topic | **No** | A skill is loaded in 11 of 20 such messages (9). In 24 short test jobs that did no harm, only a little time and cost (19c) |
| Knowledge the model lacks, such as science or your company's own rules | **Unknown, best place to look next** | Outside paper: largest gains in science, smallest in software and maths |
| Speed or cost | **No** | Never shown |

## What holds as product

| Claim | Can we say it? | Why |
|---|---|---|
| "The right skill is loaded without you asking" | **Yes** | The clearest result we have (7) |
| "Your pages look better" | **Yes, for people with your taste** | One voter, three blind votes (37) |
| "Our design skill beats the ones on GitHub" | **Not yet** | Highest average in the last vote, but on three pages (36) |
| "Your code has fewer bugs" | **No** | Models already pass (3) |
| "It asks the one question that keeps your program from breaking" | **Soon** | Strong in our tests, but with pretend people and few jobs (26, 28). First try it with real people |
| "It saves you money on the model" | **Not yet** | Cheap Haiku did well once it knew the situation. We haven't compared it with a bigger model on these jobs |
| "It uses less context" | **Yes, with the numbers** | About 10,000 fewer input tokens per run in the main test |
| "It is faster or cheaper" | **No** | 12 seconds slower with Haiku, and no reliable cost difference |
| "It works with thousands of skills" | **Partly** | With 3,000 skills it loads the right one in 50 of 80 difficult cases (8). It also loads one in 23 of 80 messages that need none (9) |
| "We tested our skills and dropped the ones that don't help" | **Yes** | Skills are free on GitHub. Evidence about which ones work is not |

**What this suggests building**
- BET: sell taste and tested skills, not "better code".
- BET: a skill should only be loaded where the model has a gap. Finding those gaps is the real asset.
- BET: the product is the asking. It finds out what matters, passes on only your words, picks a skill if one has a good record, and lets a cheap model build.
- BET: people differ in taste, so letting each user score a few pages and then routing to their style could be the feature nobody else has.

## How LLMs behave, as far as these tests show

- **HINT: a written rule is easy, a missing one is harder.** On two hard tasks whose traps were spelled out, Haiku got 48 of 48 answers right. On two where it had to notice something nobody mentioned, 28 of 48 in a first look and 72 of 96 in the larger test (styles A and C).
- **It rarely follows bad steps blindly.** *Correction: a small first look suggested the opposite.* In the larger test it gave the answer the bad steps lead to in 2 of 36 trap cases, and 3 of 36 with no steps at all.
- **Not confirmed: that asking it to question the given steps works** (20). *Correction: this still said FACT after the repeat failed.*
- **HINT: it is a poor judge of difficulty.** Asked to rate a task first, it gave almost every task the same rating.
- **FACT: it does not go looking for skills** (7).
- **It solves the problem it is told about.** It knows how to lock a file and survive a crash, but does it only if it hears that this can happen (26).
- **It fills gaps silently.** Asked about the shop stock, the first brain wrote "one person at a time" among its guesses instead of asking.

## What we don't know yet

- **Would anyone pay?** Nobody outside this project has seen it. This is the biggest gap.
- Do other people like the bold look? There is one voter so far.
- Does any of this hold for bigger models? Nearly all tests used Haiku.
- Do real people answer the questions, or skip them? All tests used pretend ones.
- Do SkillAsk's own picks lead to better finished work? In the quality tests the skill was attached by hand.

## Where the evidence is

| Test | Files |
|---|---|
| Main evaluation | `benchmarks/FINAL_PROOF_REPORT.md` |
| Ten options, 58 votes | `evidence/frontend_pick/MORNING_REPORT.md` |
| Full apps, 12 votes | `evidence/triple/RESULTS.md` |
| Other kinds of tasks | `evidence/general/` |
| Hard tasks | `evidence/hard/` |
| Router's last step, and text against chunks | `benchmarks/` (`diagnose_gate.py`, `whatif_gate.py`, `ablate_chunks_noveto.py`) |
| The three improvements | `evidence/three/` |
| Naming against loading | `evidence/naming/` |
| The asking brain | `evidence/brain/` |
| Reliability, 13 jobs | `evidence/reliable/` and `evidence/reliable2/` |
| Pages, five ways | `evidence/pages2/` |

What we want outside views on: [paper/OPEN_QUESTIONS.md](../paper/OPEN_QUESTIONS.md).

## Diary

- **29 Dec:** Version b went into the real SkillAsk. All tests pass except one that already failed before.
- **29 Dec:** Second vote: Bold 4.7, version b 4.0, version d 4.0, no skill 2.0.
- **29 Dec:** First pilot on non-website tasks: with no skill, Haiku passed 22 of 23 hidden checks. The test was made harder once, before the counted runs.
- **29 Dec:** Router tested with and without chunks: no visible difference between chunks and one block of text.
- **29 Dec:** Everyday tasks: 60 runs finished, skills did not make them work better.
- **29 Dec:** Third vote, on everyday tasks: no skill 3.7, the other three 4.3 each. The first voting page was unreadable and showed two trackers wrongly, so it was rebuilt before scoring.
- **29 Dec:** Found why right skills are not loaded: one small model blocks them. Tried a fix on a test copy only.
- **29 Dec:** Hard tasks finished: 40 runs. Nothing clearly beat stating the goal, and our look-first skill did not help. The first grading page held a report with no answers, so it was drawn again before any vote.
- **29 Dec:** The router fix failed on 160 new messages and was undone. It was never in the real SkillAsk.
- **29 Dec:** One-line suggestions: right skill opened 20 of 20, wrong skill 0 of 20.
- **29 Dec:** The user graded 10 hard-task reports and guessed 9 of 10 exactly.
- **29 Dec:** The checking sentence was repeated on fresh data: 43 against 43 of 72. The earlier gain did not hold.
- **29 Dec:** Naming against loading, 144 runs: Claude opened the named skill 24 of 24 times for real jobs, 2 of 24 for tiny ones. The quality numbers were withdrawn: the user pointed out that Claude could see the rules, and the scoring marked correct work as wrong.
- **29 Dec:** New grader: it runs the work, stays hidden from Claude, and is proven on 91 hand-written answers. Saved runs graded again for free: 20 of 22 good with the skill loaded, 20 of 22 without.
- **29 Dec:** Studied where skills help, in three papers and our own runs, and planned the next test: 14 expert and reliability jobs and 3 apps.
- **29 Dec:** Built the asking brain. The long version tied with a plain one at twice the price, so it was cut down.
- **29 Dec:** Reliability: 13 jobs, no skill. Haiku was too good for the test once it knew the situation, so we tested leaving the situation out.
- **29 Dec:** The brain's own brief made work worse. Changed to the person's words only, then tested on two new jobs: 7 of 8 good, against 1 of 8.
- **29 Dec:** Mistakes found in our own tests, all saved runs graded again: a message that didn't say where the result file goes, a simulated power cut that fell exactly between two lines, and no one there to "press Enter".
- **29 Dec:** Pages: 30 planned, 23 finished in time. Voting page ready, 13 pages. File formats such as UTF-16 are a side issue for the product (the user's call), so no more work goes there.
- **29 Dec:** Fourth vote, 13 pages: ours 3.67, every other way 3.0. Better than GitHub by our mark, not better than no skill by our mark. Started the paper.
- **29 Dec:** Paper drafted by Antigravity from our records and corrected by Claude. Not compiled yet: this PC has no LaTeX.
- **29 Dec:** Website rebuilt in `site`. Its 3D scene replays a real recording of the shop programs (finding 39).
- **29 Dec:** Local models: the asking step now works with Ollama and other model servers, without a key (finding 40).
- **29 Dec:** Paper rewritten around one claim, every number checked, 23 references. Corrections listed at the top. Published with the code and the test records.
- **30 Dec:** SkillAsk became an MCP server: fixed questions held by code, GitHub search with crawl4ai after a yes, own key and model if wanted (41 to 44). crawl4ai 0.9.7 can't read plain text pages on Windows; we work around it.
- **30 Dec:** SkillAsk starts from a pasted JSON, without a clone. Tried with the published file: Claude Code connected and asked its questions. The first try failed, because the download took 47 seconds and Claude Code waits 30. The setup now downloads first. New README with logo, recording and limits.
- **30 Dec:** The project was renamed from SkillGate to SkillAsk. On PyPI the old name belongs to a security scanner, and about 20 other GitHub projects use it. One of our error messages told people to install that other package; this is fixed and tested. No test result changed.
- **30 Dec:** The MCP server now sends the agent back once if it wrote no question of its own for a build or a change. Tried on four new requests with Claude Sonnet: three custom questions each time, next to the fixed ones. Whether they lead to better programs is not measured.
- **30 Dec:** Custom questions tested on one new job, a tool library, four builds each. Hidden checks passed: 12 of 32 with the request alone, 18 with the fixed questions, 24 with the custom ones too (45).
- **30 Dec:** Paper, README and architecture page brought up to date with the MCP server and this test. The twelve programs were graded twice more, and one check changed (45).
