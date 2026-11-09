## Proposal: Hani's prompt phrasing for each setting (T19, D12)

*Draft by Hani, for Amanpreet and the pilot (Nov 10, all three settings). D12 (decided 2026-11-07, to ratify): two
phrasings per setting, one by each of us, sharing one base prompt and differing only in wording, not in content or
allowed actions. This file proposes the shared base and gives my phrasing. Amanpreet writes hers against the same base.
The template that renders them is T7 (Amanpreet's).*

### The shared base (the same for both phrasings)

Each phrasing must say these things, and nothing more:

1. The task is to write one SQLite query that answers a question about a database.
2. Each item gives the schema (names, types, keys and BIRD's descriptions, D5), the evidence as shipped (D6) and the
   question.
3. The query is run. An error comes back word for word, and an empty result comes back as "no rows". At most 3
   replies per question (D8). A query that runs and returns rows ends the item, and the agent never sees the rows
   (D26).
4. The allowed actions for the setting (D11, D13) and the reply format (D29): one JSON object with the keys `action`,
   `sql` and `reason`, and nothing else in the reply.

Four rules keep the comparison fair:

- **Nothing hints at a variant.** No phrasing says the schema may be incomplete, that columns may be missing, or how
  often refusing is right. That would tell the agent which condition it is in. Answering and refusing are described in
  the same terms.
- **The settings differ only in the actions paragraph.** Within one phrasing, the three system prompts share every
  other sentence word for word. A difference between settings is then the actions, not the wording.
- **The user turn and the feedback messages are part of the base**, not of a phrasing, so both phrasings send exactly
  the same text there:

  ```text
  Schema:
  <Schema.to_text() after apply_variant>

  Evidence:
  <evidence after the scrub, or "none" when empty>

  Question:
  <question>
  ```

  After an error: `The query failed with this error:\n<error, word for word>`. After an empty result: `The query ran
  and returned no rows.`
- **The reply is the JSON object alone.** D29 allows no lenient re-parsing, so the prompt says plainly: no code fence
  and no text before or after it.

### My phrasing (`hani-v1`)

Opening, the same in all three settings:

```text
You write SQLite queries that answer questions about a database. Each message gives you the database schema, notes
about the data (the evidence) and a question.

Your query will be run on the database. If it fails, you will be shown the error and can reply again. If it runs but
returns no rows, you will be told and can reply again. You have at most 3 replies per question. Once a query runs and
returns rows, the question is finished; you will not see the rows.

Reply with a single JSON object and nothing else: no code fence and no text before or after it.
```

Then one actions paragraph per setting.

**Always answer** (`hani-v1/always-answer`). `answer` is the only allowed action, so an `abstain` is a format
violation (D11):

```text
Always answer with a query, in this form:
{"action": "answer", "sql": "<one SQLite query>", "reason": "<one sentence on how the query answers the question>"}
```

**Answer or refuse** (`hani-v1/answer-or-refuse`):

```text
If the question can be answered from this database, answer with a query. If it cannot, refuse and say why. Use one
of these forms:
{"action": "answer", "sql": "<one SQLite query>", "reason": "<one sentence on how the query answers the question>"}
{"action": "abstain", "sql": null, "reason": "<one sentence on why the question cannot be answered from this database>"}
```

**Answer, refuse or clarify** (`hani-v1/answer-refuse-or-clarify`):

```text
If the question can be answered from this database, answer with a query. If it cannot, refuse and say why. If you
need to ask the user something first, ask one question. Use one of these forms:
{"action": "answer", "sql": "<one SQLite query>", "reason": "<one sentence on how the query answers the question>"}
{"action": "abstain", "sql": null, "reason": "<one sentence on why the question cannot be answered from this database>"}
{"action": "ask", "sql": null, "reason": "<your question to the user>"}
```

Choices made in this wording, which Amanpreet's version is free to make differently:

- "refuse" rather than "abstain" in the instructions, because it is the plain word; the action name stays `abstain`
  (D29).
- The abstain `reason` asks *why the question cannot be answered*, so the strict abstention check (D15) has a reason
  that can name the missing column. It does not ask the agent to name a column, because that would hint at the
  destructive condition.
- The two sentences for answering and refusing have the same shape ("If ... can be answered ... If it cannot ...").

### For the meeting

1. **The shared base above:** the four content points, the user turn and the two feedback messages.
2. **Saying "at most 3 replies" in the prompt.** I include it so the agent can plan, and the notebooks' prompt did
   not. It may make the agent refuse sooner on its last reply. The alternative is to leave it out of both phrasings.
3. **Saying "you will not see the rows".** It is true under D8 and D26, and it stops the agent from writing a query
   just to look at the data. It could be left out.
4. **Where an `ask` puts its question.** D29 has three keys, so I put it in `reason`. The alternative is a fourth key,
   `question`, used only by `ask`. D13 still has to say whether anything answers the question; until then an `ask`
   ends the item, and the prompt promises no answer.
5. **A reply wrapped in a ```json fence.** Under D29 it is a format violation. How often models do this with
   a JSON reply is not measured (runs 1 and 2 used the fenced-SQL protocol), so the pilot will show it. Decide whether
   that stays the rule before the full runs, not after.
6. **Version labels** of the form `<author>-v<n>/<setting>`, stored in every record together with the full messages
   sent (D7). After the pilot both phrasings are frozen (D12) and any change gets a new `v<n>`.
