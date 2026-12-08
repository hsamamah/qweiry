# Submission (CSYE 7380, due Thu Dec 10, 5 pm PST)

This branch holds what we hand in. It is not meant to be merged into main.

| File | What it is |
|---|---|
| `qweiry-report.docx` | The two-page report |
| `qweiry-presentation.pptx` | The slides, with speaker notes |
| `final-plot.png` | Figure 1 of the report, made by `report --shipped --tag final` |
| `report.js`, `deck.js` | The scripts that first built the report and the slides |
| `replay_excerpts.py`, `replay-excerpts.json` | The replay output shown on slides 6, 9 and 11, cut word for word from `qweiry.replay` |

The report was edited by hand after `report.js` built it, so change `qweiry-report.docx` itself, not the script.

## What to check

- The report: still two pages, the numbers match the final run, and the Contributions section is right for both of us.
- The slides: 17 in all. New since Dec 6:
  - slide 6, one broken question as the agent sees it;
  - slide 9, the same question when it must answer and when it may refuse;
  - slide 11, one of the three times the agent asked;
  - slide 17, the demo commands.
- The demo commands on slide 17 run on a fresh clone:

```sh
uv run python -m qweiry.replay bird:100 --condition all --setting all
uv run python -m qweiry.pilot report --shipped --tag final
```

The replay shows the rows a query returned only when the BIRD data is downloaded. Without it, it shows how many rows there were.
