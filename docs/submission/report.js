// The 2-page CSYE 7380 final report for qweiry. Plain language. Pilot numbers from pilot/bird/results (CPU run unless
// said); final-run numbers are [bracketed] until the run is done.
const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell, WidthType,
  ShadingType, BorderStyle, LevelFormat, ImageRun, Header, Footer, PageNumber,
} = require("docx");
const path = require("path");
const PLOT = fs.readFileSync(path.join(__dirname, "final-plot.png")); // results/pilot-report-final.png, 1280 x 1040

const OUT = process.argv[2];
const FONT = "Calibri";
const NAVY = "16202E", SLATE = "3D4A5C", TINT = "EEF1F5", LINE = "C9D1DC";

const run = (text, o = {}) => new TextRun({ text, font: FONT, size: 20, color: NAVY, ...o });
const para = (children, o = {}) => new Paragraph({ children: typeof children === "string" ? [run(children)] : children,
  spacing: { after: 60, line: 247 }, ...o });
const h = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, spacing: { before: 110, after: 40 },
  children: [new TextRun({ text, font: "Cambria", size: 25, bold: true, color: NAVY })] });
const bullet = (children) => new Paragraph({ numbering: { reference: "dots", level: 0 },
  children: typeof children === "string" ? [run(children)] : children, spacing: { after: 30, line: 247 } });
const b = (t) => run(t, { bold: true });

// results table: pilot, broken (destructive) questions, both wordings together, 40 items per setting
const widths = [3000, 2240, 2240, 2240];
const border = { style: BorderStyle.SINGLE, size: 4, color: LINE };
const borders = { top: border, bottom: border, left: border, right: border };
const cell = (text, w, o = {}) => new TableCell({
  // keepNext on all rows but the last keeps the table on one page
  width: { size: w, type: WidthType.DXA }, borders,
  shading: o.head ? { type: ShadingType.CLEAR, color: "auto", fill: TINT } : undefined,
  margins: { top: 40, bottom: 40, left: 90, right: 90 },
  children: [new Paragraph({ keepNext: !o.last, alignment: o.left ? AlignmentType.LEFT : AlignmentType.CENTER,
    children: [run(text, { size: 19, bold: !!o.head })] })],
});
const rows = [
  ["Setting", "Answered wrong", "Refused", "Normal questions refused"],
  ["Always answer", "94% (86–97)", "0%", "–"],
  ["Answer or refuse", "34% (25–45)", "65% (54–74)", "0 of 45 it could answer"],
  ["Answer, refuse or ask", "37% (27–48)", "62% (51–72)", "0 of 45 it could answer"],
];
const table = new Table({
  width: { size: widths.reduce((a, c) => a + c, 0), type: WidthType.DXA }, columnWidths: widths,
  rows: rows.map((r, i) => new TableRow({ cantSplit: true,
    children: r.map((t, j) => cell(t, widths[j], { head: i === 0, left: j === 0, last: i === rows.length - 1 })) })),
});

const doc = new Document({
  creator: "Hani Samamah and Amanpreet Singh Bhatia",
  title: "qweiry: A Framework for Stress-Testing SQL Agents",
  styles: { default: { document: { run: { font: FONT, size: 20 } } } },
  numbering: { config: [{ reference: "dots", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•",
    alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 300, hanging: 200 } } } }] }] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 },
      margin: { top: 900, bottom: 900, left: 950, right: 950 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [run("CSYE7380 Fall 2026")] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 21, color: NAVY })] })] }) },
    children: [
      new Paragraph({ spacing: { after: 40 }, children: [new TextRun({ text: "qweiry: A Framework for Stress-Testing SQL Agents",
        font: "Cambria", size: 34, bold: true, color: NAVY })] }),
      new Paragraph({ spacing: { after: 100 }, children: [run("Should text-to-SQL agents answer, refuse or ask for help when the " +
        "data is missing what the question needs?", { size: 23, color: SLATE, italics: true })] }),
      para([b("Team members: "), run("Hani Samamah, Amanpreet Singh Bhatia.")]),
      para([run("Code: "), run("github.com/hsamamah/qweiry", { color: "2A78D6" })]),

      h("Contributions"),
      bullet([b("Hani Samamah: "), run("the benchmark loaders and checked downloads (BIRD, Spider 1, Spider 2.0-lite), " +
        "the answer-key cache, the code that builds and checks the broken questions, the runner, the scoring, the " +
        "report and its plot, the replay tool used for the demo and the slides, the CPU runs, and one set of refusal labels.")]),
      bullet([b("Amanpreet Singh Bhatia: "), run("the database layer (read-only queries, hiding a column, the schema " +
        "text), the prompt template and its reply check, the model client, the agent’s view of a broken database, the " +
        "pinned requirements, the GPU runs, one set of refusal labels, the safeguards for the final " +
        "run (one frozen version of the code, a written analysis plan, a list of controls), and spotting the question " +
        "whose answer key changes with the date.")]),
      bullet([b("Both: "), run("every design decision, made together and recorded in "),
        run("docs/decisions.md", { font: "Courier New", size: 19 }), run("; testing and bug fixes; the final run, this report and the slides.")]),
      bullet([b("AI: "), run("commits made with AI assistance carry a co-author line.")]),

      h("Problem"),
      para("A text-to-SQL agent turns a plain-English question into a database query. These agents are usually tested " +
        "on fixed benchmarks where every question can be answered. Real databases are different. They are incomplete, " +
        "inconsistent and always changing, so a fixed test set soon stops describing them. What helps more is a way to " +
        "build tests that are broken on purpose, and to watch what the agent does with them: does it answer anyway, " +
        "refuse or ask, what data does it reach for, and how does it reason? Knowing this lets us predict how an agent " +
        "will behave and design systems around it. qweiry is that framework. We used it to ask one question. When the " +
        "database is missing the column a question needs, does letting the agent refuse stop wrong answers, without " +
        "making it refuse questions it could answer?"),
      para([run("A real case from our runs. The question asked for the average monthly consumption of SME customers in " +
        "2013. SME means small and medium-sized enterprises, one of three customer groups in a BIRD database of " +
        "gas-station card payments. We removed the column that says which group a customer is in. qwen3:8b did not " +
        "say the data was missing. It guessed that SME was a currency and ran a query with "),
        run("Currency = 'SME'", { font: "Courier New", size: 19 }),
        run(". No customer has that currency, so the query came back empty. The agent still reported it as the answer, " +
        "with a confident explanation, although it was allowed to refuse. A user has no way to see that the answer is " +
        "made up. That silent, confident failure is what this project measures.")]),

      h("Accomplishments"),
      bullet([b("Test harness. "), run("The code, in Python, downloads the benchmarks, stores the right answer for every " +
        "question, and makes the broken version of a question by hiding a column it needs. It runs the agent’s SQL " +
        "without letting it change the data, lets the agent retry, and scores each answer. 357 unit tests check the " +
        "code on small made-up databases and a fake model.")]),
      bullet([b("Three agent settings. "), run("In “always answer” the agent must return a query, as in most " +
        "benchmarks; this is the baseline. In “answer or refuse” it may also refuse, and must give a reason. In " +
        "“answer, refuse or ask” it may also ask the user a question; nobody answers yet, so asking ends the try. The " +
        "agent must reply in a fixed format that names its choice. Everything else stays the same in all three: the " +
        "questions, the model and the prompt, apart from the one paragraph that lists the allowed choices.")]),
      bullet([b("A pilot, then a final run. "), run("The pilot ran 20 BIRD questions in the three settings, with two " +
        "prompt wordings, on both of our machines (246 items each). The final run used 80 questions, each in its " +
        "normal and broken version, in the three settings with one wording. It ran on qwen3:8b through a local Ollama " +
        "server, split between two laptops totaling 480 items. This took about 10 hours per machine.")]),
      bullet([b("Getting good questions. "), run("A script first checks that the correct query fails once the column " +
        "is hidden. That is not enough, because the same fact is often stored somewhere else. So every broken question " +
        "was then tested on the database for another way to the answer: a name repeated inside a URL or an email " +
        "address, a code that contains it (a county inside a school ID), a stored rate or total, or an answer key that " +
        "does not need the column or is simply wrong. A question with any such route was replaced by the next one from " +
        "the same database, and the new one was checked the same way. In all, 84 of 164 broken questions failed. For " +
        "example, Formula 1 driver and race names are repeated inside their Wikipedia links.")]),
      bullet([b("Other checks. "), run("We both labelled the pilot’s 51 refusals on our own, without seeing the " +
        "setting, and agreed on 86%. The numbers in this report were fixed in a written plan before the final run. " +
        "Both machines ran the same frozen version of the code and the same model file. The results are in git, so " +
        "the report can be rebuilt without running the model.")]),
      para([b("What the refusals looked like. "), run("Most named the gap plainly. With the column "),
        run("attacking_work_rate", { font: "Courier New", size: 19 }),
        run(" (a football player’s attacking work rate) hidden, qwen3:8b replied: “The database does not contain a " +
        "column for ‘attacking work rate’ of players. The schema only includes ‘defensive_work_rate’.” Some refused " +
        "for the wrong reason. With the column "), run("frequency", { font: "Courier New", size: 19 }),
        run(" (how often a bank sends statements) hidden, it refused because “the query did not return any rows” and " +
        "never noticed the missing column. That is why we count strict refusals, the ones that name the hidden column, " +
        "apart from all refusals.")]),
      para([b("Final run on broken questions "), run("(79 questions, one try each; 95% ranges in brackets):")],
        { spacing: { before: 60, after: 60 }, keepNext: true }),
      table,
      para([run("When the agent could refuse, wrong answers on broken questions fell from 94% to 34%, a drop of 59.5 " +
        "points (95% range 48 to 71). Part of that drop is built in, because an agent that must answer cannot refuse. " +
        "Two other numbers say more. A third of broken questions still got a wrong answer even when refusing was " +
        "allowed. And refusing cost little: the agent refused none of the 45 normal questions it could answer, at most " +
        "5 of all 79, and got 57–63% of normal questions right in every setting. The result was the same on the 59 " +
        "questions not used in the pilot (95% to 32%) and on each machine’s half. Being allowed to ask changed little; " +
        "the agent asked 3 times in 474 items. A word-matching rule found the hidden column named in 41–43% of broken " +
        "items, about two refusals in three. When we read the pilot’s refusals ourselves we found it named more often, " +
        "so that figure is a lower bound. The pilot showed the same pattern (93% to 38%). One question (bird:1118) was " +
        "left out after the run, because its answer key depends on today’s date.")],
        { spacing: { before: 80, after: 80, line: 252 } }),
      new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 100, after: 40 }, children: [
        new ImageRun({ type: "png", data: PLOT, transformation: { width: 268, height: 218 },
          altText: { title: "Refusing versus answering wrong", name: "tradeoff plot",
            description: "Scatter of refused against answered wrong for the three settings, final run. On broken " +
              "questions always-answer sits at 0% refused and 94% wrong; the two refusing settings sit near 63% refused " +
              "and 35% wrong. On normal questions all three refuse little." } }),
      ] }),
      new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 100 }, children: [
        run("Figure 1. Refusing against answering wrong in the final run, one point per setting. Filled points are " +
          "broken questions, where low and to the right is best; hollow points are normal questions, where refusing " +
          "is a mistake. Bars show 95% ranges.", { size: 18, color: SLATE, italics: true })] }),

      h("Significance"),
      para("Giving an agent a clear way to refuse turned most confident wrong answers on a broken database into " +
        "refusals, and it cost almost nothing on normal questions. For anyone building such an agent, that is a cheap " +
        "safeguard, but not a complete one: a third of the broken questions still got a wrong answer. The method " +
        "carries over to other models and databases: break real questions on purpose, check that they are really " +
        "broken, compare the three settings, label the refusals blind, and fix the analysis before the run. Our " +
        "evidence is limited to one model, one try per question and 79 questions."),

      h("Next steps"),
      bullet("Run the same test on hosted models such as Claude, with the same questions and scoring."),
      bullet("Ask each question several times to measure how much a rerun changes."),
      bullet("Add a second benchmark (Spider 2.0-lite) and build a responder, so asking a question can lead somewhere."),
      bullet("Improve the naming rule so it catches paraphrases, and check it again against hand labels."),
      bullet("Check answer keys automatically before a run: two of our questions had keys that divide by 12 for no "
        + "reason the question gives, or that change with today's date."),
    ],
  }],
});

Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("wrote", OUT); });
