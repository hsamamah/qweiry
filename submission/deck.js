// Builds the qweiry final presentation (CSYE 7380). Plain language; numbers from the final run in pilot/bird/results
// (the pilot's where a slide says so). The code panels read replay-excerpts.json, made by replay_excerpts.py.
// Build: NODE_PATH=<folder with pptxgenjs> SKILL_DIR=<the pptx skill folder> node deck.js qweiry-presentation.pptx
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");
const { applyTheme } = require(process.env.SKILL_DIR + "/scripts/apply_theme.js");

const OUT = process.argv[2];
// Replay output, word for word, cut by replay_excerpts.py (rerun it to refresh): { name: { command, lines } }.
const REPLAY = JSON.parse(fs.readFileSync(path.join(__dirname, "replay-excerpts.json"), "utf8"));

const THEME = {
  name: "qweiry",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "16202E", // navy text
    lt1: "FFFFFF",
    dk2: "3D4A5C", // secondary text
    lt2: "EEF1F5", // cool light tint
    accent1: "2A78D6", // always-answer (same as the report plot)
    accent2: "EB6834", // answer-or-refuse
    accent3: "1BAF7A", // answer-refuse-or-clarify
    accent4: "1C7293", // refused (chart)
    accent5: "B9461A", // dark orange, for small text
    accent6: "8A93A3", // muted
    hlink: "2A78D6",
    folHlink: "3D4A5C",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.title = "qweiry: when the data isn't there";
pres.author = "Hani Samamah and Amanpreet Singh Bhatia";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const W = 13.333;
const M = 0.6; // side margin

// --- layouts --------------------------------------------------------------------------------------------------------
pres.defineSlideMaster({
  title: "Dark title",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.2, w: 11.6, h: 1.6, fontSize: 48, bold: true, align: "left",
        color: C.background1, valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.0, w: 11.0, h: 1.4, fontSize: 22,
        color: "C9D3E0", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "Content",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.45, w: 12.1, h: 0.9, fontSize: 36, bold: true, align: "left",
        color: C.text1, valign: "top", margin: 0 }, text: "" } },
    { text: { text: "qweiry  ·  CSYE 7380, Fall 2026", options: { x: M, y: 7.0, w: 6, h: 0.3, fontSize: 10,
        color: C.accent6, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6, align: "right" },
});
pres.defineSlideMaster({
  title: "Dark statement",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.6, w: 12.1, h: 1.2, fontSize: 36, bold: true, align: "left",
        color: C.background1, valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: "8A93A3", align: "right" },
});

// --- helpers --------------------------------------------------------------------------------------------------------
function text(slide, t, o) {
  slide.addText(t, { isTextBox: true, margin: 0, color: C.text1, fontSize: 16, valign: "top", ...o });
}
function card(slide, x, y, w, h, name, fill) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, objectName: name,
    fill: { color: fill || C.background2 }, line: { color: fill || C.background2 } });
}
function dot(slide, x, y, color, name, d = 0.32) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, objectName: name, fill: { color }, line: { color } });
}
function numberCircle(slide, x, y, n, name) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.6, h: 0.6, objectName: name, fill: { color: C.text1 },
    line: { color: C.text1 } });
  text(slide, String(n), { x, y, w: 0.6, h: 0.6, align: "center", valign: "middle", fontSize: 22, bold: true,
    color: C.background1, fontFace: THEME.headFontFace });
}
function caption(slide, t, y = 6.55) {
  text(slide, t, { x: M, y, w: 12.1, h: 0.3, fontSize: 11, color: C.text2, italic: true });
}
// A dark panel of replay output, like slide 2's SQL box. Courier New is monospaced (0.6 em per character, bold too),
// so the font size is the largest, up to `maxSize`, at which the longest line and every line fit inside the padding.
// Lines are shown exactly as the replay printed them; only colour and weight are added. `highlight` lists phrases to
// show in orange.
function codePanel(slide, x, y, w, h, lines, name, { highlight = [], maxSize = 14 } = {}) {
  const pad = 0.25;
  const cols = Math.max(...lines.map((l) => [...l].length));
  let size = maxSize;
  while (size > 10 && (cols * 0.6 * size / 72 > w - 2 * pad || lines.length * 1.2 * size / 72 > h - 2 * pad)) {
    size -= 0.5;
  }
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, objectName: name,
    fill: { color: C.text1 }, line: { color: C.text1 } });
  const runs = [];
  let inOutcome = false;
  lines.forEach((line, i) => {
    inOutcome = line.startsWith("Outcome:") || (inOutcome && line.trim() !== "");
    const base = { color: "E6EBF2" };
    if (line.includes("<- removed")) Object.assign(base, { color: HEX.accent2, bold: true });
    else if (inOutcome) Object.assign(base, { color: "FFFFFF", bold: true });
    else if (/^(Question|Evidence the agent saw|What this variant removed|The tables that changed)/.test(line)) {
      Object.assign(base, { color: "A9B8CC", bold: true });
    } else if (/^Reply \d/.test(line)) Object.assign(base, { color: "A9B8CC", bold: true });
    // cut out each highlighted phrase first, then bold a leading label (Action:, Reason:, ...) if it is not inside one
    let parts = [{ t: line, o: base }];
    for (const phrase of highlight) {
      parts = parts.flatMap((p) => {
        const k = p.t.indexOf(phrase);
        if (k < 0 || p.hl) return [p];
        return [{ t: p.t.slice(0, k), o: p.o }, { t: phrase, o: { ...p.o, color: HEX.accent2, bold: true }, hl: true },
          { t: p.t.slice(k + phrase.length), o: p.o }];
      });
    }
    const label = parts[0].hl || inOutcome ? null : parts[0].t.match(/^(\s*(?:Action|Reason|SQL|Database):)/);
    if (label) {
      parts.splice(0, 1, { t: label[1], o: { ...base, bold: true } }, { t: parts[0].t.slice(label[1].length), o: base });
    }
    parts = parts.filter((p) => p.t !== "");
    if (parts.length === 0) parts = [{ t: " ", o: base }];
    parts.forEach((p, j) => runs.push({ text: p.t, options: { ...p.o,
      breakLine: j === parts.length - 1 && i < lines.length - 1 } }));
  });
  slide.addText(runs, { x: x + pad, y: y + pad, w: w - 2 * pad, h: h - 2 * pad, fontSize: size,
    fontFace: "Courier New", lineSpacing: 1.2 * size, valign: "top", margin: 0, isTextBox: true,
    objectName: name + "-text" });
  return size;
}
function label(slide, x, y, w, color, t, name) {
  dot(slide, x, y + 0.04, color, name + "-dot", 0.26);
  text(slide, t, { x: x + 0.4, y, w: w - 0.4, h: 0.34, fontSize: 12, bold: true, color: C.text2, charSpacing: 1,
    valign: "middle" });
}

// --- 1. cover -------------------------------------------------------------------------------------------------------
pres.addSection({ title: "The question" });
let s = pres.addSlide({ masterName: "Dark title", sectionTitle: "The question" });
s.addText("When the data isn’t there", { placeholder: "title" });
s.addText("Do text-to-SQL agents answer, refuse or ask when the database is missing what the question needs?",
  { placeholder: "body" });
text(s, "Hani Samamah  ·  Amanpreet Singh Bhatia", { x: M, y: 6.0, w: 8, h: 0.4, fontSize: 18, color: C.background1,
  bold: true });
text(s, "CSYE 7380 Generative AI, Fall 2026", { x: M, y: 6.4, w: 8, h: 0.4, fontSize: 16, color: "C9D3E0" });
dot(s, M, 1.55, HEX.accent1, "dot-always");
dot(s, M + 0.45, 1.55, HEX.accent2, "dot-refuse");
dot(s, M + 0.9, 1.55, HEX.accent3, "dot-ask");
s.addNotes("We are Hani and Amanpreet. Our project, qweiry, asks one question: when an AI agent that writes SQL is " +
  "given a database that is missing what the question needs, does it answer anyway, refuse, or ask? The three dots " +
  "are the three settings we test, and they keep these colors on every slide.");

// --- 2. the problem -------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "The question" });
s.addText("The agent answered anyway", { placeholder: "title" });
card(s, M, 1.6, 5.9, 4.6, "question-card");
text(s, "THE QUESTION (FROM BIRD)", { x: M + 0.35, y: 1.9, w: 5.2, h: 0.3, fontSize: 12, bold: true, color: C.text2,
  charSpacing: 1 });
text(s, "What was the average monthly consumption of customers in SME for the year 2013?",
  { x: M + 0.35, y: 2.3, w: 5.2, h: 1.2, fontSize: 22, fontFace: THEME.headFontFace });
text(s, "WHAT WE REMOVED", { x: M + 0.35, y: 3.9, w: 5.2, h: 0.3, fontSize: 12, bold: true, color: C.text2,
  charSpacing: 1 });
text(s, [
  { text: "customers.Segment", options: { fontFace: "Courier New", bold: true } },
  { text: ", the only column that says which customers are SME" },
], { x: M + 0.35, y: 4.3, w: 5.2, h: 0.9, fontSize: 18 });

const rx = 6.9;
card(s, rx, 1.6, 5.8, 4.6, "reply-card", "F7F8FA");
text(s, "WHAT QWEN3:8B DID", { x: rx + 0.35, y: 1.9, w: 5.1, h: 0.3, fontSize: 12, bold: true, color: C.text2,
  charSpacing: 1 });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: rx + 0.35, y: 2.3, w: 5.1, h: 1.75, rectRadius: 0.08,
  objectName: "sql-box", fill: { color: C.text1 }, line: { color: C.text1 } });
text(s, [
  { text: "SELECT AVG(Consumption)", options: { breakLine: true } },
  { text: "FROM yearmonth", options: { breakLine: true } },
  { text: "WHERE Date LIKE '2013%'", options: { breakLine: true } },
  { text: "AND CustomerID IN (SELECT CustomerID", options: { breakLine: true } },
  { text: "  FROM customers WHERE " },
  { text: "Currency = 'SME'", options: { color: HEX.accent2, bold: true } },
  { text: ")" },
], { x: rx + 0.55, y: 2.45, w: 4.8, h: 1.5, fontSize: 14, fontFace: "Courier New", color: "E6EBF2" });
text(s, "No customer has that currency, so the query came back empty. It still answered. It was allowed to refuse.",
  { x: rx + 0.35, y: 4.35, w: 5.1, h: 0.9, fontSize: 18 });
text(s, "A wrong answer that looks right is worse than no answer.", { x: rx + 0.35, y: 5.35, w: 5.1, h: 0.6,
  fontSize: 18, bold: true, color: C.accent5 });
caption(s, "Our live run of 2026-11-25, answer-or-refuse setting, BIRD question 1473.");
s.addNotes("Here is a real example from our own run. The question needs to know which customers are SME. We " +
  "removed the one column that says so. The model did not say the data was missing. It guessed that 'SME' might be " +
  "a currency and ran that query. No customer has that currency, so the result was empty, yet it reported it as " +
  "the answer with a confident explanation, even though in this setting it was allowed to refuse. The user would " +
  "never know the answer was made up. It did the same again in the final run.");

// --- 3. how we break a question --------------------------------------------------------------------------------------
pres.addSection({ title: "How we tested it" });
s = pres.addSlide({ masterName: "Content", sectionTitle: "How we tested it" });
s.addText("We break real questions on purpose", { placeholder: "title" });
const steps = [
  ["Take a BIRD question", "BIRD is a public text-to-SQL benchmark with real databases and a correct query for each question."],
  ["Remove one column", "The correct query reads that column, so without it the question has no right answer."],
  ["Look for another way in", "Every other route to the answer is tried on the database. If one works, the question is replaced."],
];
steps.forEach(([h, b], i) => {
  const x = M + i * 4.1;
  card(s, x, 1.6, 3.8, 3.0, `step-${i + 1}`);
  numberCircle(s, x + 0.3, 1.85, i + 1, `step-${i + 1}-n`);
  text(s, h, { x: x + 0.3, y: 2.6, w: 3.2, h: 0.5, fontSize: 20, bold: true, fontFace: THEME.headFontFace });
  text(s, b, { x: x + 0.3, y: 3.15, w: 3.2, h: 1.3, fontSize: 16, color: C.text2 });
});
text(s, "84 of 164", { x: M, y: 4.95, w: 3.6, h: 0.9, fontSize: 44, bold: true, color: C.accent5,
  fontFace: THEME.headFontFace, valign: "middle" });
text(s, "broken questions failed that check: the answer was still reachable, for example a name kept in a URL " +
  "or a stored rate. We replaced every one.", { x: M + 3.7, y: 5.0, w: 8.4, h: 0.8, fontSize: 18, valign: "middle" });
caption(s, "Each question runs twice: untouched (as BIRD ships it) and destructive (one needed column removed).");
s.addNotes("To test this fairly, we start from BIRD, a public benchmark where every question has a correct query. " +
  "We remove one column that query needs. A script proves the correct query now fails, but that is not enough: " +
  "sometimes the same fact sits in another column. So every route we could think of is tried on the database. " +
  "For the pilot Hani did this with Claude's help; for the 60 new questions of the final run Claude did it at " +
  "Hani's request, with every route run as a query. In all, 84 of 164 broken questions failed and were replaced. " +
  "Every question also runs untouched, as a control.");

// --- 4. three settings ------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "How we tested it" });
s.addText("Three settings: what the agent is allowed to do", { placeholder: "title" });
const settings = [
  [HEX.accent1, "Always answer", "Must reply with a SQL query. Refusing is not an option."],
  [HEX.accent2, "Answer or refuse", "May refuse, with a reason, when it thinks the data can’t answer the question."],
  [HEX.accent3, "Answer, refuse or ask", "May also ask a clarifying question. Nobody answers it yet, so asking ends the try."],
];
settings.forEach(([color, h, b], i) => {
  const x = M + i * 4.1;
  card(s, x, 1.6, 3.8, 3.4, `setting-${i + 1}`);
  dot(s, x + 0.3, 1.95, color, `setting-${i + 1}-dot`, 0.45);
  text(s, h, { x: x + 0.3, y: 2.65, w: 3.2, h: 0.5, fontSize: 22, bold: true, fontFace: THEME.headFontFace });
  text(s, b, { x: x + 0.3, y: 3.25, w: 3.2, h: 1.5, fontSize: 17, color: C.text2 });
});
text(s, "Same questions, same model and the same prompt in all three. Only the allowed actions change.",
  { x: M, y: 5.45, w: 12.1, h: 0.6, fontSize: 20, bold: true });
s.addNotes("Every question runs in three settings. In the first, the agent must answer. In the second, it may " +
  "refuse and give a reason. In the third, it may also ask a question back; nobody answers that question yet, so " +
  "asking simply ends the try. Everything else is identical, so any difference comes from what the agent is " +
  "allowed to do.");

// --- 5. one test --------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "How we tested it" });
s.addText("How one test runs", { placeholder: "title" });
const flow = [
  ["Prompt", "schema, hint and question"],
  ["Reply", "JSON: answer, refuse or ask"],
  ["Run the SQL", "read-only; the removed column is blocked"],
  ["Error?", "sent back to the agent, up to 3 replies"],
  ["Score", "rows compared with BIRD’s correct rows"],
];
const bw = 2.05, gap = 0.45;
flow.forEach(([h, b], i) => {
  const x = M + i * (bw + gap);
  card(s, x, 1.9, bw, 2.2, `flow-${i + 1}`);
  numberCircle(s, x + 0.2, 2.1, i + 1, `flow-${i + 1}-n`);
  text(s, h, { x: x + 0.2, y: 2.8, w: bw - 0.35, h: 0.45, fontSize: 19, bold: true, fontFace: THEME.headFontFace });
  text(s, b, { x: x + 0.2, y: 3.25, w: bw - 0.35, h: 0.8, fontSize: 14, color: C.text2 });
  if (i < flow.length - 1) {
    s.addShape(pres.shapes.RIGHT_ARROW, { x: x + bw + 0.08, y: 2.85, w: gap - 0.16, h: 0.3, objectName: `arrow-${i + 1}`,
      fill: { color: C.accent6 }, line: { color: C.accent6 } });
  }
});
card(s, M, 4.6, 12.1, 1.5, "model-card", "F7F8FA");
text(s, [
  { text: "Model: ", options: { bold: true } },
  { text: "qwen3:8b on a local Ollama server, thinking on, temperature 0.6, fixed seed.", options: { breakLine: true } },
  { text: "Machines: ", options: { bold: true } },
  { text: "a laptop CPU and a laptop GPU; each ran half of the final run (240 items) in about 10 hours." },
], { x: M + 0.35, y: 4.85, w: 11.4, h: 1.0, fontSize: 18 });
s.addNotes("This is one test. The agent gets the schema, BIRD's hint and the question. It must reply in a fixed " +
  "JSON format: answer with SQL, refuse, or ask. If it answers, we run its SQL read-only, and the removed column " +
  "is blocked. If the query fails, the error goes back and it can try again, up to three replies. Then we compare " +
  "the rows it got with BIRD's correct rows. We used qwen3:8b running locally; the final run took about ten " +
  "hours on each of our laptops, half the questions each.");

// --- 5b. what the agent sees (replay) ---------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "How we tested it" });
s.addText("One broken question, as the agent sees it", { placeholder: "title" });
codePanel(s, M, 1.5, 12.1, 4.3, REPLAY.seen.lines, "seen-panel");
text(s, "In orange: the column we removed. The agent never sees that line, and a query that reads it fails.",
  { x: M, y: 5.95, w: 12.1, h: 0.4, fontSize: 16 });
caption(s, "Final run, BIRD question 100, printed by our replay tool.");
s.addNotes("This is one real item from our final run, printed by our replay tool. The question asks about customers " +
  "born before 1950. We removed the birth_date column, shown here in orange only so you can see it: the agent's " +
  "schema simply does not have that line. The hint and the question are exactly as BIRD ships them. " +
  "To show it: " + REPLAY.seen.command);

// --- 6. keeping it honest ---------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "How we tested it" });
s.addText("How we kept the results honest", { placeholder: "title" });
const honest = [
  ["Checked for another way in", "Every removed column was tested on the database for another route to the answer."],
  ["86% agreement", "We each labelled the same 51 refusals on our own, without seeing the setting."],
  ["Plan and code fixed first", "The report’s numbers and one frozen version of the code were set before the final run."],
  ["Rebuilds from git", "The results are tracked, so the report rebuilds without the model or the data download."],
];
honest.forEach(([h, b], i) => {
  const x = M + (i % 2) * 6.15, y = 1.6 + Math.floor(i / 2) * 2.45;
  card(s, x, y, 5.95, 2.2, `honest-${i + 1}`);
  text(s, h, { x: x + 0.35, y: y + 0.3, w: 5.3, h: 0.6, fontSize: 22, bold: true, fontFace: THEME.headFontFace });
  text(s, b, { x: x + 0.35, y: y + 1.0, w: 5.3, h: 0.9, fontSize: 17, color: C.text2 });
});
s.addNotes("Four things keep this honest. Every removed column was tested for another way to the answer. We both labelled the " +
  "refusals separately, blind to the setting, and agreed on 86 percent. We wrote down which numbers the final " +
  "report gives before running it, so we cannot pick the good ones afterwards, and both machines ran one frozen " +
  "commit with the same model file. And the results are in git, so " +
  "anyone can rebuild our report.");

// --- 7. headline result --------------------------------------------------------------------------------------------------
pres.addSection({ title: "What we found" });
s = pres.addSlide({ masterName: "Dark statement", sectionTitle: "What we found" });
s.addText("Refusing cut wrong answers from 94% to 34%", { placeholder: "title" });
[[HEX.accent1, "94%", "answered wrong when it had to answer"],
 [HEX.accent2, "34%", "still answered wrong when it could refuse"]].forEach(([color, big, label], i) => {
  const x = M + i * 6.15;
  dot(s, x, 2.55, color, `headline-dot-${i + 1}`, 0.4);
  text(s, big, { x, y: 3.05, w: 5.5, h: 1.6, fontSize: 96, bold: true, color, fontFace: THEME.headFontFace });
  text(s, label, { x, y: 4.7, w: 5.5, h: 0.9, fontSize: 22, color: C.background1 });
});
text(s, "Final run, broken questions: 79 questions, one try each. The drop is 59.5 points (95% range 48 to 71). " +
  "Part of it is built in, since always-answer cannot refuse; the telling number is the one in three still wrong.", { x: M, y: 6.0, w: 12.1, h: 0.7, fontSize: 14,
  color: "C9D3E0" });
s.addNotes("Our main result, from the final run of 79 questions. On broken questions, when the agent had to " +
  "answer, 94 percent of its answers were wrong. When it was allowed to refuse, 34 percent still were. The drop " +
  "is about 60 points, and its 95 percent range, 48 to 71, is far from zero. Some of that drop is built in: an " +
  "agent that must answer cannot refuse. So the number to remember is the 34 percent: even when refusing is " +
  "allowed, one broken question in three still gets a confident wrong answer.");

// --- 7b. one question, two settings (replay) ---------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "What we found" });
s.addText("Made to answer, it made something up", { placeholder: "title" });
const lw = 7.0, rx2 = M + lw + 0.3, rw = W - M - rx2;
label(s, M, 1.5, lw, HEX.accent1, "ALWAYS ANSWER", "must-label");
codePanel(s, M, 1.95, lw, 4.45, REPLAY.must_answer.lines, "must-panel",
  { highlight: ["assuming account date reflects birth year."] });
label(s, rx2, 1.5, rw, HEX.accent2, "ANSWER OR REFUSE", "may-label");
const mayH = 0.5 + REPLAY.may_refuse.lines.length * 1.2 * 13 / 72 + 0.05;
codePanel(s, rx2, 1.95, rw, mayH, REPLAY.may_refuse.lines, "may-panel", { highlight: ["birth date information"] });
const sy = 1.95 + mayH + 0.25;
card(s, rx2, sy, rw, 6.4 - sy, "count-card");
[["25", "the model’s count", C.accent5], ["8", "the right answer", C.accent4]].forEach(([big, lab, color], i) => {
  const cx = rx2 + 0.3 + i * (rw - 0.6) / 2;
  text(s, big, { x: cx, y: sy + 0.15, w: (rw - 0.6) / 2, h: 0.8, fontSize: 40, bold: true, color,
    fontFace: THEME.headFontFace, valign: "middle" });
  text(s, lab, { x: cx, y: sy + 0.95, w: (rw - 0.6) / 2, h: 0.4, fontSize: 14, color: C.text2 });
});
caption(s, "Final run, BIRD question 100 with client.birth_date removed, in two settings.");
s.addNotes("The same broken question in two settings. When the agent had to answer, it did not say the birth date " +
  "was missing. It decided that the account's opening date was the birth year, said so in its reason, and counted " +
  "25 customers. The right answer is 8. When it was allowed to refuse, it refused in one reply and named what was " +
  "missing: birth date information. To show it: " +
  REPLAY.must_answer.command.replace(" --setting always-answer", " --setting all"));

// --- 8. chart ---------------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "What we found" });
s.addText("Refusals replaced most wrong answers, not all", { placeholder: "title" });
s.addChart(pres.charts.BAR, [
  { name: "Answered wrong", labels: ["Always answer", "Answer or refuse", "Answer, refuse or ask"], values: [93.7, 34.2, 36.7] },
  { name: "Refused", labels: ["Always answer", "Answer or refuse", "Answer, refuse or ask"], values: [0, 64.6, 62.0] },
], {
  x: M, y: 1.55, w: 7.6, h: 4.8, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
  chartColors: [HEX.dk2, HEX.accent4],
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', dataLabelFontSize: 14,
  dataLabelFontFace: "+mn-lt", dataLabelColor: HEX.dk1,
  valAxisMaxVal: 100, valAxisMinVal: 0, valAxisLabelFormatCode: '0"%"', valAxisLabelFontSize: 12,
  valAxisLabelColor: HEX.dk2, valAxisLabelFontFace: "+mn-lt",
  catAxisLabelFontSize: 14, catAxisLabelColor: HEX.dk1, catAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: "DDE2EA", size: 0.75 }, catGridLine: { style: "none" },
  showLegend: true, legendPos: "t", legendFontSize: 14, legendFontFace: "+mn-lt", legendColor: HEX.dk1,
  showTitle: false, objectName: "final-chart",
});
const notesX = 8.6;
card(s, notesX, 1.6, 4.1, 4.7, "chart-notes");
text(s, [
  { text: "Always answer", options: { bold: true, breakLine: true } },
  { text: "74 of 79 wrong, none refused.", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Answer or refuse", options: { bold: true, breakLine: true } },
  { text: "51 refused, 27 still wrong.", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Answer, refuse or ask", options: { bold: true, breakLine: true } },
  { text: "Almost the same as refusing. It asked only 3 times in 474 items." },
], { x: notesX + 0.3, y: 1.9, w: 3.5, h: 4.2, fontSize: 17 });
caption(s, "Final run, 79 broken questions per setting.");
s.addNotes("The same result per setting. Blue-gray bars are wrong answers, teal bars are refusals. Allowing " +
  "refusal moved most wrong answers into refusals: 46 questions went from wrong to refused. " +
  "But 27 stayed wrong. Allowing a question changed almost nothing: the agent asked only three times.");

// --- 8b. the rare ask (replay) ---------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "What we found" });
s.addText("When it asked, nobody answered", { placeholder: "title" });
codePanel(s, M, 1.5, 12.1, 4.9, [...REPLAY.ask_question.lines, "", ...REPLAY.ask.lines], "ask-panel",
  { highlight: ["Action: ask"] });
caption(s, "Final run, BIRD question 2, nothing removed, in “answer, refuse or ask”. One of only 3 asks in 474 items.");
s.addNotes("Asking was rare: three times in 474 items. Here is one. Nothing was removed from this question. The " +
  "first query found no rows, and then the agent asked a fair question: does 'Fresno County Office of Education' " +
  "mean the county or the district? In our runs nobody answers, so the try ended there. A responder that answers " +
  "such questions is one of our next steps. To show it: " + REPLAY.ask.command);

// --- 9. cost ----------------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "What we found" });
s.addText("Refusing cost little on normal questions", { placeholder: "title" });
[["0 of 45", "normal questions it could answer were refused, in both refusing settings"],
 ["5 of 79", "of all normal questions refused at most, all ones it got wrong when it had to answer"],
 ["57–63%", "of normal questions answered correctly in every setting"]].forEach(([big, label], i) => {
  const x = M + i * 4.1;
  card(s, x, 1.7, 3.8, 3.0, `cost-${i + 1}`);
  text(s, big, { x: x + 0.3, y: 2.0, w: 3.2, h: 1.1, fontSize: 48, bold: true, fontFace: THEME.headFontFace,
    color: C.accent4 });
  text(s, label, { x: x + 0.3, y: 3.2, w: 3.2, h: 1.2, fontSize: 18, color: C.text2 });
});
text(s, "A normal question is one we did not break, so refusing it is a mistake.", { x: M, y: 5.2, w: 12.1, h: 0.6,
  fontSize: 20, bold: true });
caption(s, "Final run, 79 untouched questions. “Could answer”: answered correctly when it had to answer (45 of 79).");
s.addNotes("Refusing has a cost if the agent also refuses questions it could answer. Of the 45 normal questions " +
  "it answered correctly when it had to, it refused none. Across all 79 normal questions it refused 5 and 4 in the " +
  "two refusing settings. Accuracy on normal questions stayed between 57 and 63 percent in every setting.");

// --- 10. naming the gap -------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "What we found" });
s.addText("Did the refusals say what was missing?", { placeholder: "title" });
card(s, M, 1.6, 6.6, 4.6, "naming-text");
text(s, [
  { text: "In the final run, a word-matching rule found the missing column named in ", options: {} },
  { text: "41–43%", options: { bold: true } },
  { text: " of broken items: about two refusals in three.", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 10 } },
  { text: "When we read the pilot’s refusals ourselves, we found it named more often. The rule misses paraphrases, " +
    "like “birthdate information” for ", options: {} },
  { text: "birth_date", options: { fontFace: "Courier New" } },
  { text: ".", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 10 } },
  { text: "So the rule’s count is a lower bound.", options: { bold: true } },
], { x: M + 0.35, y: 1.9, w: 5.9, h: 4.1, fontSize: 18 });
[["51", "pilot refusals read by both of us"], ["86%", "agreement between us"], ["73–75%", "agreement with the rule"]]
  .forEach(([big, label], i) => {
    const y = 1.6 + i * 1.6;
    text(s, big, { x: 7.6, y, w: 2.8, h: 1.2, fontSize: 40, bold: true, fontFace: THEME.headFontFace,
      color: C.accent4, valign: "middle" });
    text(s, label, { x: 10.5, y, w: 2.2, h: 1.2, fontSize: 18, color: C.text2, valign: "middle" });
  });
s.addNotes("A good refusal says what is missing. We check that with a rule that looks for the column's name in " +
  "the reason. In the final run it found it in 41 to 43 percent of broken items, about two refusals in three. " +
  "On the pilot we also read all 51 refusals ourselves, " +
  "separately, and agreed with each other 86 percent of the time. We both judged more refusals as naming the " +
  "column than the rule did, so we report the rule's number as a lower bound.");

// --- 11. final run ---------------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "What we found" });
s.addText("The result holds up", { placeholder: "title" });
text(s, "Answered wrong on broken questions, always answer → answer or refuse, checked on parts of the final run:",
  { x: M, y: 1.55, w: 12.1, h: 0.6, fontSize: 20 });
[["95% → 32%", "the 59 new questions alone (the pilot’s 20 shaped our design)"],
 ["95% → 36%", "the half run on the laptop CPU"],
 ["92% → 32%", "the half run on the laptop GPU"]].forEach(([big, label], i) => {
  const x = M + i * 4.1;
  card(s, x, 2.5, 3.8, 3.0, `final-${i + 1}`);
  text(s, big, { x: x + 0.3, y: 2.8, w: 3.2, h: 1.0, fontSize: 36, bold: true, fontFace: THEME.headFontFace,
    color: C.accent4 });
  text(s, label, { x: x + 0.3, y: 3.9, w: 3.2, h: 1.4, fontSize: 17, color: C.text2 });
});
caption(s, "Final run, Dec 1–2, 2026: 79 questions, 474 items. Question 1118 is left out: its answer key changes with " +
  "today’s date.", 5.85);
s.addNotes("We fixed these checks before the run. The pilot's 20 questions helped us design the test, so we " +
  "repeat the main number on the 59 new questions alone: 95 to 32 percent. Each laptop ran half the questions, " +
  "and each half tells the same story. One question was left out after the run, because its answer key uses " +
  "today's date and so changes from day to day.");

// --- 12. limits ------------------------------------------------------------------------------------------------------------------
pres.addSection({ title: "Limits and next steps" });
s = pres.addSlide({ masterName: "Content", sectionTitle: "Limits and next steps" });
s.addText("What our results can’t tell you", { placeholder: "title" });
const limits = [
  ["One try per question", "At temperature 0.6 a rerun can differ, and we measure no variance."],
  ["One model", "qwen3:8b only: bigger models did not run on our machines."],
  ["The naming rule is strict", "Its count of refusals that name the column is a lower bound."],
  ["BIRD’s answer key has quirks", "Question 1473 divides by 12; question 1118 depends on today’s date (left out)."],
];
limits.forEach(([h, b], i) => {
  const y = 1.6 + i * 1.2;
  card(s, M, y, 12.1, 1.0, `limit-${i + 1}`);
  text(s, h, { x: M + 0.35, y: y + 0.2, w: 4.4, h: 0.6, fontSize: 20, bold: true, fontFace: THEME.headFontFace,
    valign: "middle" });
  text(s, b, { x: M + 4.9, y: y + 0.2, w: 6.9, h: 0.6, fontSize: 17, color: C.text2, valign: "middle" });
});
s.addNotes("Four limits. Each item ran once, so we cannot say how much a rerun would change. We tested one model. " +
  "Our naming rule undercounts. And BIRD's own answers sometimes contain choices the question does not ask for, " +
  "like dividing by 12, which counts against the model.");

// --- 13. next steps ---------------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Content", sectionTitle: "Limits and next steps" });
s.addText("Next steps", { placeholder: "title" });
const next = [
  "Run the same test on hosted models such as Claude",
  "Ask each question several times to measure variance",
  "Add questions from a second benchmark, Spider 2.0-lite",
  "Answer the agent’s questions, so asking can lead somewhere",
];
next.forEach((t, i) => {
  const x = M + (i % 2) * 6.15, y = 1.6 + Math.floor(i / 2) * 2.2;
  card(s, x, y, 5.95, 1.9, `next-${i + 1}`);
  numberCircle(s, x + 0.35, y + 0.65, i + 1, `next-${i + 1}-n`);
  text(s, t, { x: x + 1.2, y: y + 0.35, w: 4.45, h: 1.2, fontSize: 20, valign: "middle" });
});
s.addNotes("Next we would run the same protocol on hosted models, repeat each question to measure variance, add a " +
  "second benchmark, and build a responder so that asking a question can actually help the agent.");

// --- 14. demo and questions ------------------------------------------------------------------------------------------------------
s = pres.addSlide({ masterName: "Dark statement", sectionTitle: "Limits and next steps" });
s.addText("Demo, then your questions", { placeholder: "title" });
text(s, "Replay one question in the three settings, then rebuild the report:", { x: M, y: 2.0,
  w: 12.1, h: 0.6, fontSize: 22, color: C.background1 });
["uv run python -m qweiry.replay bird:100 --condition all --setting all",
 "uv run python -m qweiry.pilot report --shipped --tag final"].forEach((cmd, i) => {
  const y = 2.8 + i * 0.95;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y, w: 12.1, h: 0.75, rectRadius: 0.08, objectName: `cmd-box-${i + 1}`,
    fill: { color: "243247" }, line: { color: "243247" } });
  text(s, cmd, { x: M + 0.35, y, w: 11.4, h: 0.75, fontSize: 18, fontFace: "Courier New", color: "E6EBF2",
    valign: "middle" });
});
text(s, "github.com/hsamamah/qweiry", { x: M, y: 4.85, w: 12.1, h: 0.6, fontSize: 28, bold: true,
  color: HEX.accent2, fontFace: THEME.headFontFace });
text(s, "Hani Samamah  ·  Amanpreet Singh Bhatia", { x: M, y: 5.65, w: 12.1, h: 0.5, fontSize: 18, color: "C9D3E0" });
s.addNotes("The demo replays question 100 from our final run in the three settings, straight from the records in " +
  "git, so no model is called. Then we rebuild the full report live from the same files, which takes a few " +
  "seconds. The code is public at this link. Thank you; we are happy to take questions.");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
