# User study: Unmochon against Google (about 25 minutes per person)

The first report promised a user study: SUS score of at least 68, at least 80% of the tasks solved, 30 participants.

**How many people:** 12, 16, 20, ... (steps of 4). Fewer than 12 says little; 30 was promised, so go as far as you can and report the
real number. Take people who did not work on Unmochon, of different ages, not only students.

## Before
1. `python benchmarks/user_study.py --make 20` writes `results/human/study_tasks.csv` (6 rows per person) and `study_sus.csv` (1 row per person).
2. Start the app with `start_laptop.bat`. Open one tab with Unmochon and one private window with google.com.
3. Check the answers in the column `correct_answer` yourselves in the documents, before the first person comes. Do not change the questions
   after the first person.

## With each person
1. Read this aloud and go on only after a yes:
   > আমরা একটি সার্চ সিস্টেম পরীক্ষা করছি, আপনাকে নয়। ৬টি প্রশ্নের উত্তর খুঁজবেন, তারপর ১০টি ছোট প্রশ্নের উত্তর দেবেন। নাম, ফোন নম্বর
   > বা ই-মেইল নেওয়া হবে না। যেকোনো সময় থামতে পারবেন। আপনি কি রাজি?
2. Show both tools for one minute with a question that is not on the list: "ই-নামজারির ফি কত টাকা?"
   Open Unmochon in a new browser tab for every person: the example questions follow what was asked in the tab.
3. Go through the 6 rows of this person **in the order of the sheet**, with the tool written in the row. Show the question on paper.
   Start a stopwatch. Maximum 3 minutes. Do not help, do not point, do not show the column `correct_answer`.
4. `DONE` = `Y` if the person says the correct answer within 3 minutes (for A3 and B3 the line must also be on the screen), otherwise `N`.
   With Google the answer may come from any page or from its AI summary; for A3 and B3 the line must be in an official document or website.
   `SECONDS` = the time, 180 if not solved.
5. Give the ten statements below. The person writes a number from 1 to 5 for **Unmochon** only. Leave none empty.

## The ten statements (System Usability Scale, Brooke 1996)
১ = একদম একমত নই, ২ = একমত নই, ৩ = মাঝামাঝি, ৪ = একমত, ৫ = পুরোপুরি একমত

| | Bangla (our translation) | Original |
|---|---|---|
| S1 | আমার মনে হয়, আমি এই সিস্টেমটি প্রায়ই ব্যবহার করতে চাইব। | I think that I would like to use this system frequently. |
| S2 | সিস্টেমটি আমার কাছে অপ্রয়োজনীয়ভাবে জটিল মনে হয়েছে। | I found the system unnecessarily complex. |
| S3 | সিস্টেমটি ব্যবহার করা সহজ মনে হয়েছে। | I thought the system was easy to use. |
| S4 | সিস্টেমটি ব্যবহার করতে আমার প্রযুক্তি জানা কারও সাহায্য লাগবে বলে মনে হয়। | I think that I would need the support of a technical person to be able to use this system. |
| S5 | সিস্টেমটির বিভিন্ন সুবিধা একসঙ্গে ভালোভাবে কাজ করে বলে মনে হয়েছে। | I found the various functions in this system were well integrated. |
| S6 | সিস্টেমটিতে অমিল বা অসামঞ্জস্য খুব বেশি মনে হয়েছে। | I thought there was too much inconsistency in this system. |
| S7 | আমার ধারণা, বেশির ভাগ মানুষ খুব দ্রুত এটি ব্যবহার করা শিখে ফেলবে। | I would imagine that most people would learn to use this system very quickly. |
| S8 | সিস্টেমটি ব্যবহার করা খুব ঝামেলার মনে হয়েছে। | I found the system very cumbersome to use. |
| S9 | সিস্টেমটি ব্যবহার করার সময় আমি আত্মবিশ্বাসী ছিলাম। | I felt very confident using the system. |
| S10 | সিস্টেমটি ব্যবহার শুরু করার আগে আমাকে অনেক কিছু শিখতে হয়েছে। | I needed to learn a lot of things before I could get going with this system. |

## After
Save both files as **CSV UTF-8**, then `python benchmarks/user_study.py`. It prints the tasks solved and the time with each tool, a sign test
over the people, and the SUS mean with its 95% interval.

## To write in the report
- The questions come from the three ministries that Unmochon covers, and the team wrote them. Google searches everything.
- The Bangla statements are our own translation; we found no tested Bangla version of the scale. Report the interval, not only the mean.
- Report the result as it is, also if Google wins at some tasks.
