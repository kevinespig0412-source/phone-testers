# The testers scored on known bugs

The [demo app](../../demo-app) has [11 deliberate bugs](../../demo-app/BUGS.md) and never changes, so the same personas on it say if the testers get better or worse. Three runs on 22 December 2026, Sonnet, 12 agents, $1.86 of model usage in all. Each number is in the public log of its run.

| Run | Agents | Cost | Bugs reported by at least one agent |
|---|---|---|---|
| [51037231844](https://github.com/pierridotite/mobile-agent-testers/actions/runs/51037231844) | 3 Android, 2 iOS | $0.72 | 8 of 11 (not 3, 5, 8) |
| [51043285297](https://github.com/pierridotite/mobile-agent-testers/actions/runs/51043285297) | 3 Android | $0.48 | 10 of 11 (not 3) |
| [51052330072](https://github.com/pierridotite/mobile-agent-testers/actions/runs/51052330072) | 2 Android, 2 iOS, after the iOS fix | $0.66 | 10 of 11 (not 3) |

By agent, bugs reported out of 11:

| Persona | Phone | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| anna | Small phone, Android 11 | 7 | 7 | 6 |
| grace | Pixel 7, 200% font | 7 | 6 | |
| malik | Pixel 7, dark theme | 8 | 8 | 7 |
| clara | iPhone SE | 0 | | 6 |
| jonas | iPad Air, dark theme, large text | 3 | | 10 |

- **One agent finds 6 to 10 of the 11, and not the same ones each time.** Search with a capital letter (5) and "1 tasks" (8) were reported only by malik in run 2 and jonas in run 3. The password rule (3) was never counted: the app hides it behind the same vague message as bug 2.
- **The iOS testers were broken, and the score showed it.** In run 1, clara took 6 screenshots of the same screen: AXe 2.3.0, the tool that taps on the Simulator, refused the taps. The workflow installed its latest version. It now installs 2.2.0, and jonas went from 3 bugs to 10.
- **Replays.** In run 2 the path of each agent was replayed with no model: 1 of 3 replayed to the end, the others stopped at step 12 of 45 and 28 of 32.
- No agent looped, reached its spending limit or crashed the app.

## What this does not say

- The count reads the words of the titles ([scripts/score_demo.py](../../scripts/score_demo.py)). It has not been checked against the reports by hand yet. Bug 4 is described for small iPhones, and any report about a keyboard that hides something counts for it, on Android too.
- Two or three runs per persona are few: a difference of one or two bugs is noise.
- A two-screen demo app is easy. It does not predict what the testers find in a real app.

## Run it again

```bash
gh workflow run agent-testers.yml -f android_personas=anna,malik,grace -f ios_personas=clara,jonas
```

Each tester prints a line such as `demo score: malik: 8 of 11 (...)`. After `bash scripts/collect.sh <run id>`, `python3 scripts/score_demo.py runs/<run id>` gives the same for the whole run.
