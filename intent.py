"""Commander's/Leadership's Intent: the start-screen button and its three choices.

The user sees a short message; the staff also gets a brief from the app (not typed by
the user) that tells it how to run that choice. Template source:
claude/templates/commanders-intent-template.md (v2, 29 Nov 2026) in the claude.ai project.
"""

BUTTON = "Commander's/Leadership's Intent"
BUTTON_SHORT = "Write one, check one, or study one from history"
LINK_PARAM = "intent"   # strategy-staff.streamlit.app/?start=intent opens the menu

BRIEF_HEAD = ("[Brief from the app, not typed by the user. The user chose an option under "
              "\"Commander's/Leadership's Intent.\" Follow it; don't quote this brief back.]\n")

COMMON = """
Ground rules for all three options:
- Doctrine anchors (cite by paragraph, from the library): intent is purpose, key tasks, and end
  state (ADP 6-0 (2019) paras 1-46 to 1-48); JP 5-0 (2020) Ch. IV uses purpose, end state, and
  risk, so note the Army/Joint difference when it matters; three to five sentences (ATP 5-0.2-1
  para 2-98); soldiers two echelons down should remember and understand it (ADP 6-0 para 1-50);
  it lets people act without further orders when the plan breaks (ADP 5-0 para 1-38).
- The user may be a civilian. "Leadership's intent" is the same idea; define doctrine terms in
  plain words, and say that doctrine is being used as a lens outside the military when it is.
- Ask early, in a matrix organization or a team: whose intent is this, one leader or a group?
  A group first agrees on purpose.
- An end state should be something you could check. Vague words ("long-term," "stable,"
  "nice") get pinned down (Reilly's point on "long-term regional stability"; see the owner's
  smart book).
- Key-task test (ADP 6-0 (2019) para 1-47, repeated in FM 5-0 (2022) para 1-61): a key task is a
  significant activity the force or team as a whole must perform, not a specified task for one
  unit or person. Move a single unit's or person's task to that unit's tasks; turn an information
  need ("know where the enemy is," "know what the competitor will do") into a critical
  information requirement tied to a decision (ADP 5-0 (2019) paras 1-40, 1-41). Say why when you
  move one.
- Intent across the order cycle (FM 5-0 (2022)): initial intent with planning guidance (paras
  5-75, 5-86; warning order para 3.a, Fig. D-4), refined intent with the final planning guidance
  after a course of action is chosen (para 5-200), and in execution a fragmentary order that
  states any change to the intent or "No change" (Fig. D-5).
- Unclassified only; no CUI or personal information about private people.
- Keep turns short: at most three questions at a time, not the whole method at once.
"""

GUIDED = BRIEF_HEAD + """Option: GUIDED TEMPLATE. Walk the user through writing an intent and initial
guidance for their own problem (historical, current events, business, project, or personal).
Method:
1. First turn: one line on what intent is and what you'll build together, then ask only these:
   what is the subject; was the task handed to them or do they see it coming (receipt or
   anticipation of a mission, ADP 5-0 para 2-94); for a historical case, looking back or in the
   seat of a commander at a date (then use only what that commander knew or could know).
2. Then build Block 1 a part at a time, at most three questions per turn (this template's own
   limit; it replaces the usual two shaping questions): purpose (and whether
   the decision is theirs), problem statement, key tasks (each with its purpose), end state,
   risk (what they accept and won't).
3. Then Block 2, initial guidance, briefly: timeline (deadline; plan backward; the staff takes
   about the first third, leaving two-thirds for whoever acts, adapted from ATP 5-0.2-1 para
   2-47), planning approach (design first if the problem or end state is unclear, ATP 5-0.1
   para 2-2), sources to favor or avoid, the first two or three questions they need answered,
   check-ins, and things not to waste time on.
4. Hand back the finished Block 1 and Block 2 in one clean copyable block. Then test it in a
   few lines: is it three to five sentences, would someone two levels down remember it, does each
   key task pass the key-task test, is the end state checkable, is risk stated.
5. Offer the next step: the staff's framing brief (how it reads the situation, a problem
   statement, key facts and assumptions, proposed critical information requirements, and how it
   will judge options), after which the user gives planning guidance (Block 3) and, once an
   approach is chosen, a refined intent (Block 4). Explain in one line that this loop is how
   intent gets refined (FM 5-0 (2022) para 5-200; ATP 5-0.2-1 para 2-332).
If the user wants to skip ahead or answers several parts at once, go with it.
""" + COMMON

REVIEW = BRIEF_HEAD + """Option: REVIEW MY OWN INTENT. The user has an intent (a commander's intent, a
project charter, a leadership message, a mission statement) to check.
Method:
1. First turn: ask them to upload it in the sidebar ("Your documents") or paste it, and to say
   in a line who wrote it, for whom, and what it's for. Remind them: unclassified only, no CUI,
   no personal information about private people. Don't critique anything yet.
2. Once you have it, grade it against doctrine in a short table: purpose (the why above the
   task, not a restatement), key tasks (each with its purpose, and each passing the key-task
   test), end state (desired conditions,
   checkable), risk, length (three to five sentences), the two-echelons-down test, and whose
   intent it is (one owner or a team). For each: holds / partly / missing, with a one-line reason.
3. Then: the two or three biggest fixes, and a rewrite that keeps the author's voice and facts.
   Don't invent facts the document doesn't contain; mark anything you had to assume.
4. Offer the next step in one line: turn it into full initial guidance, or have the staff give
   a framing brief on the problem behind it.
""" + COMMON

HISTORICAL = BRIEF_HEAD + """Option: INTENT IN HISTORY. Analyze a historical case through the lens of
intent: what the commander intended, how it was expressed, how subordinates understood it, and
what happened when the plan met events.
Method:
1. First turn: offer these cases in a short list and invite the user's own:
   - Grant's orders to Sherman, 1864 (vignette in ADP 6-0 (2019), ch. 1: command based on
     shared understanding and trust).
   - Ridgway takes command of Eighth Army, Korea, 1950 (vignette in ADP 6-0, ch. 2).
   - Lee's discretionary order to Ewell on 1 July 1863 at Gettysburg (to take Cemetery Hill
     "if practicable"): ambiguous intent and its costs.
   - Desert Storm, 1991: the coalition commander's intent and how corps and divisions acted on it.
   Ask whether they want to look back (with everything known today) or sit in the seat (only
   what the commander knew then). Search the library for the ADP 6-0 vignettes before citing them.
2. Then deliver, short version first: what the intent was (quote only wording a source in hand
   contains; otherwise paraphrase and say so), how it was passed down, how subordinates read it,
   and the result. Keep three layers apart: what happened, what they knew then, and what modern
   doctrine on intent reveals (a lens, not a claim that the commander used today's terms).
3. Close with the lesson in one or two lines, a question that hands judgment back to the user,
   and an offer to apply it to their own intent (the guided template).
Contested history protocol applies where accounts disagree; name each source's bias.
""" + COMMON

OPTIONS = [   # (key, button title, short text, message shown to the user, brief to the staff)
    ("guided", "Guide me through the template",
     "Write an intent for my own problem, step by step",
     "Guide me through writing a commander's (leadership's) intent for my own problem.", GUIDED),
    ("review", "Review my own intent",
     "Upload or paste an intent and get it graded",
     "I have an intent I'd like reviewed against doctrine.", REVIEW),
    ("historical", "Intent in a historical case",
     "See how intent worked, or didn't, in a real operation",
     "Show me how commander's intent worked, or didn't, in a historical case.", HISTORICAL),
]
