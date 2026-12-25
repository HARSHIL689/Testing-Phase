# Machine learning system

Matches the architecture skill: sysdesign-type-ml-system. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- The model sees different data in use than in training
- Information from the future leaks into training
- A worse model replaces a better one
- Nobody can repeat a result

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | feature calculations, missing values, unknown categories, input checks |
| database | feature tables: schema, value ranges, point in time |
| integration | training on a tiny set runs from start to end; same seed, same result; features in training equal features in use for the same record; saved model loads in the serving code |
| api | prediction format, wrong input, fallback without the model, model version in the reply |
| regression | quality on a fixed evaluation set against the target and against the current model, also per important group |
| performance | prediction time and volume |
| non-functional | alarm on drift, going back to the previous model |

## Ask if the documents do not say

- Which measure, which minimum, on which data?
- For which groups must quality be checked?
- What happens when the model is unavailable or unsure?

## Tools that fit

Suggestion: pytest, fixed seeds, Great Expectations or pandera for data, the project's experiment tracker.

## Easy to get wrong

- Do not test for one exact prediction: use a range or a measure from the requirements.
- A target invented by the tester is not a requirement: ask.
