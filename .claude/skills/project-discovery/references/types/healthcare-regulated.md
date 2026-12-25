# Health or other strictly regulated data

Matches the architecture skill: sysdesign-type-healthcare-regulated. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- A person without the right sees health data
- Data of two patients is mixed
- Personal data ends up in logs
- There is no record of who looked at what

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | rules for doses, limits, units and dates; consent rules |
| database | audit entries cannot be changed; retention; correct patient links |
| api | each role with each kind of record; emergency access is recorded; standard formats such as FHIR if used |
| integration | consent withdrawn: access stops everywhere; merging of double patient records; export and deletion |
| ui-e2e | the right patient is always visible; automatic sign-out |
| security | access table from L7, encryption, no health data in logs, URLs, notifications or error reports |
| non-functional | restore from backup, evidence for the rules named in the requirements |

## Ask if the documents do not say

- Which law or standard applies, and who confirms it?
- Who may use emergency access?
- How long must records be kept?

## Tools that fit

Suggestion: invented patients (for example Synthea), log scan for personal data.

## Easy to get wrong

- Data called 'anonymous' can still identify a person: only invented data.
- Tests do not prove legal compliance: a responsible person decides.
