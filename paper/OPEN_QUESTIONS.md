# Open questions

Where outside views would help most. Each item names the weak point, the question, and a test that could settle it. "Main result" means Figure 1 in the paper.

## The three strongest objections

1. **The result may be true by construction.** The hidden tests check conditions that we removed from the request, and the simulated user gives the same words back.
   - *Question:* is "remove a fact about use, then inject that condition" a fair test, or does it only measure whether the text is there?
   - *What the paper answers:* four of nine jobs passed without the facts, and `invoices` still stated its goal. `transfer` lost a requirement too, so it is the weakest case.
   - *Test:* repeat with `transfer` keeping its last sentence. Have people who have not seen the tests write requests from a short scenario, and count how often the fact is missing.
2. **Too few independent units.** Two held-out jobs, four conversations, one builder, one computer.
   - *Question:* does it hold on jobs we did not write?
   - *Test:* at least 20 new jobs written by others, two or more builders (one larger), several conversations per job, one build per conversation, analysis by job.
3. **The baseline was chosen by its own result.** Jobs moved on because their four runs without the facts failed, and those runs are also the baseline.
   - *Test:* fresh runs without the facts for all five jobs, mixed in time with the other conditions. This is the cheapest useful experiment here.

## Asking

4. The asking instructions name several users, repeated runs and halfway stops, which are the held-out faults. Does a plain "ask if needed" find them too? *Test:* both wordings on the same new jobs.
5. Real people skip questions, answer wrongly, or don't know. How much of the gain is left? *Test:* a small study with real users, or simulated users who are vague, wrong or impatient.
6. Is asking better than telling the builder to assume the worst (several users, stops, repeats) every time? We tried only general advice, and only on development jobs. *Test:* a fixed line with these three assumptions, against asking. **If that line does as well, asking is not needed for this kind of fault.**
7. How many questions will people accept before a small script? We measured no effort or annoyance.
8. The builder could not run its own code and had 120 seconds. Would an agent with a shell find these faults alone? *Test:* the same nine jobs without the facts, shell allowed.

## Skills

9. Were the skills a fair opponent? They were picked from the short request. With the full `stock` request a model picked a public skill about race conditions. *Test:* build with that skill on the short request.
10. Which public skills should have been tried? Please name them with a link.
11. Ordinary coding was at its ceiling (208 of 208). Which public task set, with hidden tests and room to improve, would be right for this router?

## Routing

12. The router loads a skill for 13 to 23 of 80 messages that need none, mostly small jobs on the right topic. Is there a cheap signal for "needs help", as opposed to "is about this"? Naming a skill and leaving the choice to the agent looks promising, but its effect on quality is untested.
13. A plain word search over the full listing ranks the right skill first more often than our routers load it. Is a simpler design with a better way to decline enough?

## The current version

16. The agent's own questions helped on one job (Section 9 of the paper). Do they help on others? *Test:* the same plan on at least three new jobs, with facts written by someone else.
17. Three of four sessions wrote only two questions and missed the borrowing limit. Would asking for exactly three, or for "limits and exceptions", find it without adding needless questions? *Test:* both wordings on new jobs, counting needless questions too.
18. In real use the agent that asks also builds. Does it build better, because it knows why it asked? We tested only a separate builder.
19. Does the lock on the skill change anything? *Test:* the same questions, once held by code and once only requested in the instructions.

## Design votes

14. The one voter is the author. Would other people prefer the bold pages? *Test:* at least 10 voters who don't know the project, new projects, and a fixed main comparison.

## Statistics

15. Is there a better analysis for four runs in each of nine jobs than an exact test by job? A model with job effects seemed too much for this little data.

## How to help

Open an issue with the number of the question. Counterexamples are as welcome as fixes: a job where the facts are missing and a small model gets it right, or one where asking makes things worse.
