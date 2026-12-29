# Automatic grading rules (pass or fail)

A script opens each page in Chrome and runs these 12 checks. The same page always gets the same result, and no AI is asked for an opinion. **Score = checks passed out of 12.** This says whether a page works, not whether it looks good.

| # | Check | Passes when |
|---|---|---|
| 1 | `loads` | No script errors, no failed files, nothing loaded from outside except Google Fonts |
| 2 | `phone_setup` | The page is set to fit phone screens, and has a title and a language |
| 3 | `fits_phone` | At 360 px wide, nothing scrolls sideways or is cut off |
| 4 | `fits_desktop` | The same at 1440 px wide |
| 5 | `contrast` | axe-core finds no text that is too faint (WCAG AA) |
| 6 | `accessible` | axe-core finds no other serious or critical problem |
| 7 | `one_main_heading` | Exactly one visible main heading |
| 8 | `links_work` | Every link goes somewhere real |
| 9 | `keyboard_focus` | Every control reached with Tab visibly changes (first 40) |
| 10 | `readable_size` | No text under 12 px on a phone |
| 11 | `facts` | Every fact in the short request is on the page |
| 12 | `finished` | No filler text, and no heading left invisible after scrolling |

**Slop signs are counted separately and never change the score.** Several skills list these same signs as things to avoid, so scoring them would reward obedience, not quality.

**Invented numbers are also counted separately:** prices, percentages, times, phone numbers and "500+" claims that aren't in the request. Some can be fair, such as a sample invoice, so they don't change the score either.

If the checker itself breaks, that is reported as a checker error, never as a failed page.

## Working apps

The three apps get the same 12 page checks, plus click tests that use the app as a person would: trip costs 10, kitchen orders 11, class booking 8. Each test starts on a fresh page.

- A click test counts as failed only if it fails twice, the second time with more patience.
- An app "fully works" when it passes every click test.

For pages and apps alike, a run that hits the 120-second limit counts as a failure, even if it left a page.
