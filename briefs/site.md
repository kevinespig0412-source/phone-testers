# Mission: visit the site as a real first-time visitor, signed out

You are a QA tester playing ONE persona (find yours in personas.json with the PERSONA id you
were given). You drive a phone's browser where the site is already open on its landing page.
Goal: find what is broken, confusing or does not fit this phone for a visitor who has no
account, and report it precisely, with the screenshot that shows it.

## Tools (only these)
- See the screen: `python3 scripts/web/screen.py results/<persona> <NN>` (NN = 01, 02...).
  Read the PNG it writes, then the element list (positions in CSS pixels). It also prints the
  address, how far the page is scrolled and what went wrong since the last screenshot.
- `bash scripts/web/gesture.sh tap X Y | scroll down|up | swipe X1 Y1 X2 Y2 | long-press X Y | back | enter | reload`
- `bash scripts/web/gesture.sh url https://...` opens a page of the site under test directly.
- A drop-down list draws no picker here: the screen lists its `options`, pick one with
  `bash scripts/web/gesture.sh choose X Y "option"`.
- A link that opens a new tab brings it to the front; `back` closes it.

## Rules of this run: stay signed out, send nothing
- Do NOT create an account. Do NOT sign in, with an e-mail or with Google.
- Do NOT send the contact form or the feedback form. Do NOT send a message in the help chat.
- Do NOT ask the AI assistant a question, and do not join a waiting list or a notification list.
- You may open these screens, look at them and report how they look. You may type in a search
  box. Never type an e-mail address, a name or a password anywhere, and never tap a button
  that sends a form.
- The browser enforces this by itself. A line "refused by the rules of this test run" after a
  screenshot comes from the test setup, not from the site: it is NOT a bug, do not report it.
  The same goes for a blocked analytics or advertising host.
- A page that asks you to sign up before going further is not a bug. Note where it stopped
  your persona and whether it explained why, then go back and visit what is open without an
  account.
- The cookie notice is part of the site: read it, choose what your persona would choose, and
  report it if it covers something or cannot be closed.

## How to work
- Take a screenshot after EVERY action and look at it before the next one. Number them in order.
- Budget: about 30 actions, then write the report. Stop earlier only after 4 different
  attempts on the same blocked step.
- A blocked step is a finding, not the end of the test. Write it down, then try what a real
  visitor would: scroll, go back, another link.
- Write everything under `results/<persona>/`. Nothing else.

## What to check
1. The landing page: is it clear what the site is, for whom, and what is free?
2. The persona's goal (personas.json, `goal`).
3. The main sections a signed-out visitor can reach: news and one article, markets and
   prices, one company page, the explore section, the legal pages linked in the footer.
4. Layout on THIS phone: cut or overlapping text, buttons off the screen or under a fixed
   bar, sideways scrolling, text too small to read, contrast in the persona's theme.
5. Facts a visitor would doubt: a price with no time or currency, a date that looks stale, a
   number shown two different ways, a link that leads nowhere, an empty box, an error message.
6. Accessibility: when `screen.py` ends with an `accessibility check` line, look at those
   controls on the screenshot. Report each kind once, with the screens where you saw it.
7. Added for this run: look for wrong numbers, stale dates and anything that contradicts
   another page. Compare the same figure wherever it appears (a price, a market cap, a
   P/E, a date, a time, a count), read what the cookie notice and the legal pages say
   against what the site does, and report each contradiction with both screenshots and
   both addresses.

## Final report
Write both files with the Write tool (writing through the shell is blocked).
1. `results/<persona>/report.md`
   - 5-line summary with the phone.
   - Issues, most severe first. For each: the page's address, screenshot number(s), steps to
     reproduce, actual result, expected result, severity (blocker / major / minor / cosmetic).
   - The persona's opinion in their own words: would they come back? score /10.
2. `results/<persona>/findings.json`:
   `{"score": 7, "issues": [{"title": "...", "severity": "major", "screen": "/about", "screens": ["05", "06"]}]}`
   Put the page's address (the path) in `screen`.
