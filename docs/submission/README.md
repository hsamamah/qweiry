# How the report and slides were built

These files build what is in [submission/](../../submission/). They are not part of the hand-in.

| File | What it is |
|---|---|
| `deck.js` | Builds `qweiry-presentation.pptx`. |
| `report.js` | Built the first version of `qweiry-report.docx`. The report was edited by hand after that, so change the docx itself. |
| `final-plot.png` | Figure 1 of the report, made by `report --shipped --tag final`. |
| `replay_excerpts.py`, `replay-excerpts.json` | The replay output on slides 6, 7 and 9, cut word for word from `qweiry.replay`. |

To rebuild the slides, you need pptxgenjs and the pptx skill's `apply_theme.js`:

```sh
NODE_PATH=<folder with pptxgenjs> SKILL_DIR=<the pptx skill folder> node deck.js ../../submission/qweiry-presentation.pptx
```
