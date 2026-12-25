# AI assistant, RAG or agent

Matches the architecture skill: sysdesign-type-ai-llm-app. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- It states something wrong with confidence
- Text in a document or web page gives it orders
- It shows a document the user may not read
- A tool action happens without the user's yes
- Costs run away

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | prompt building, splitting text, parsing replies, limits, cost counting, with a fake model |
| integration | search returns only documents this user may read; sources in the answer exist and support it; tool actions with wrong or missing input; model slow, unavailable or replying with nonsense |
| api | streaming, stopping, too long input, rate limit |
| regression | approved question set with grading rules, run several times; compare with the last version |
| security | planted orders in documents, pages and file names; secrets and other users' data stay out; actions need confirmation |
| performance | time to the first word, cost per question |

## Ask if the documents do not say

- What counts as a good answer, and which share must be good?
- What must it refuse?
- Which actions need the user's confirmation?
- Which model and version, and what is the budget for tests?

## Tools that fit

Suggestion: a fake model for unit tests, a fixed evaluation set, promptfoo or DeepEval if the project agrees, provider test keys by variable name.

## Easy to get wrong

- Answers vary: test facts, format and rules, not exact wording.
- A model that grades another model makes mistakes: check a sample by hand.
- Real model calls cost money and send data out: that needs the user's yes.
