# Document reading and OCR

Matches the architecture skill: sysdesign-type-document-ai-ocr. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- A wrong value is accepted without review
- A page is lost or read twice
- Values are put into the wrong field

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | parsing of dates, amounts, numbers and names; confidence exactly at the threshold; totals that must match |
| integration | upload to result: scanned, turned, skewed, blurred, handwritten, many pages, two languages, empty page, password protected, not a document; low confidence goes to a person; corrected value is kept |
| database | original file, reading and correction stay linked |
| api | file types, size limit, status of long jobs, same file twice |
| ui-e2e | the review screen: accept, correct, reject |
| regression | fixed set of synthetic documents with known values: accuracy per field |
| performance | pages per hour, very large files |

## Ask if the documents do not say

- Accuracy needed for each field?
- Confidence below which a person must check?
- How long are originals kept?

## Tools that fit

Suggestion: synthetic documents made by script, pytest, field-by-field comparison.

## Easy to get wrong

- One average accuracy hides a field that is often wrong.
- Real invoices, IDs or medical papers are never test data.
