# How to fill these sheets

People must fill these sheets; the numbers in our report come from here.

**Rules for everyone**
- Open in Excel. Save as **CSV UTF-8 (Comma delimited)**. Any other format breaks the Bangla text.
- Write only `Y`, `N` (or `P` where the column says so). Put your name in the name column.
- Fill only the empty columns. Do not change, sort or delete anything else.
- Not sure? Write why in `NOTE`. Never guess, and never change an answer to make Unmochon look better.
- One sheet = one person at a time, so nobody overwrites another person's work.

## 1. gold_check.csv (53 rows): is our answer key right?
Do NOT open the app for this sheet.
1. Read `question`, then `clause_text`.
2. Does the clause answer the question? `GOLD_OK` = `Y` or `N`.
3. If `N`: open `data/dataset300/review_SW.csv`, `review_AG.csv` or `review_DM.csv`, find the same question id, and look for
   a clause that does answer. Copy its `clause_id` into `CORRECT_CLAUSE_ID`. If none answers, leave it empty.

Example: the question asks the age limit. The clause says "minimum age 18" -> `Y`. It only says how to apply -> `N`.

## 2. citation_audit.csv (35 rows): does the PDF open in the right place?
1. Ask the `question` in the app. Find the result from the same `document` and `page`, and open its PDF.
2. `RIGHT_PAGE`: the PDF opened on the page that has the clause -> `Y`, otherwise `N`.
3. `HIGHLIGHT`: the whole answer is highlighted -> `Y`; only part of it -> `P`; wrong place or nothing -> `N`.

## 3. engine_compare.csv (30 rows): Unmochon against other search engines
Use a private (Incognito) window. Look only at the first 5 results of each tool; skip advertisements.
1. Google, Bing, Yahoo: click the links in the row. sai.bd and Unmochon: paste the `question`.
2. `..._RIGHT_DOC` = `Y` if the `correct_document` is one of the 5 results (or is opened by one of them).
3. `..._ANSWER` = `Y` if one of the 5 results, or the page it opens, gives the same answer as `correct_answer_says`.
4. Use exactly the same strictness for Unmochon. If a tool cannot be opened, leave its cells empty and say so in `NOTE`.

## 4. home_land_questions.csv (30 rows): new Home and Land Ministry questions
Do NOT try the question in the app before writing it.
1. `service` is already chosen: land = khatian, namjari, land tax; passport; police = clearance, GD; fire_service;
   home_ministry = citizenship, arms licence, other ministry services.
2. `question`: write what a normal citizen would ask. Mix Bangla, English and Banglish.
3. `correct_answer`: the short answer from an official `.gov.bd` page. `official_link`: that page.

## 5. rule_changes_to_check.csv: did this rule really change?
`python -m unmochon_live.history` makes this sheet. Write only in the second column, `Y or N`. The `Question` column says what is asked:
- `Is NEW a newer edition of the same policy?` Read `OLD text` and `NEW text` (the titles). The same policy, only newer -> `Y`.
- `Same rule, and both numbers right?` Read both texts. They talk about the same rule, and `OLD number` and `NEW number` are the numbers
  in the texts -> `Y`. Two different rules, or a wrong number -> `N`. Text hard to read: open the PDF (file and page are in the row).
- `Are these monthly amounts right?` Open the file at that page and compare the list with the table -> `Y` or `N`.
Save the file, close Excel, then run `python -m unmochon_live.history --read --by YOURNAME`. The app shows only the `Y` rows.

## 6. study_tasks.csv and study_sus.csv: the user study
`python benchmarks/user_study.py --make 20` makes them. How to run it: `docs/USER_STUDY.md`.

## Two people for one sheet (kappa)
The first report promised how well two people agree. Copy a blank sheet (`gold_check.csv` -> `gold_check_2.csv`,
`rule_changes_to_check.csv` -> `rule_changes_to_check_2.csv`), let a second person fill the copy **without talking about it**, then:
`python benchmarks/dataset300/show_results.py --agree results/human/gold_check.csv results/human/gold_check_2.csv`
Afterwards talk about the rows where you differ and correct the first sheet; that one counts.
