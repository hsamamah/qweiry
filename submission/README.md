# qweiry: When the data isn't there

CSYE 7380 Generative AI, Fall 2026, final project.

Team: Hani Samamah and Amanpreet Singh Bhatia.

Code: https://github.com/hsamamah/qweiry

## In this folder

| File | What it is |
|---|---|
| `qweiry-report.docx` | The two-page report. |
| `qweiry-presentation.pptx` | The slides. The speaker notes are under each slide. |

## Running the code

The repository README covers setup, how to run everything, and the full list of dependencies. You need Python 3.14
and uv. The package itself uses only the standard library. matplotlib draws the plot, and pytest runs the tests. A
model (qwen3:8b through Ollama) is needed only for new runs, not for the demo below.

```sh
git clone https://github.com/hsamamah/qweiry
cd qweiry
uv sync
uv run pytest
```

These two commands are the demo from the last slide. Neither one calls a model.

```sh
uv run python -m qweiry.replay bird:100 --condition all --setting all
uv run python -m qweiry.pilot report --shipped --tag final
```

The first command replays one question from our final run in all three settings. The second rebuilds the report's
numbers and plot from the results stored in the repository. The replay shows the rows a query returned only if the BIRD
data has been downloaded. Without the data, it shows how many rows there were.
