# What this copy changes

Made from the template github.com/pierridotite/mobile-agent-testers for phone-browser test runs
of one website. Differences from the template:

- `briefs/site.md`: our own brief. Testers stay signed out and send nothing.
- `scripts/web/browser.py` and `scripts/web/site_rules.json`: the browser itself refuses requests
  that would sign in, create an account, send a form or a chat message, or change a record; it
  marks itself as an internal device; service workers are off; one persona gets large text.
- Large text is an approximation: every text's font size is multiplied (`text_scale` in
  `personas.json`). It is not a phone's own text-size setting.
- More analytics, advertising and error-report hosts are blocked by default. On the web job
  they are blocked by name only, not by address.
- US$1 per tester by default (`scripts/llm_env.sh`, and the repository variable `MAX_BUDGET_USD`).
- Actions are pinned to commits and Claude Code to version 2.1.357.
- The three workflows that publish a release, an APK or a demo page are removed.
- Eight web personas added to `personas.json`.
