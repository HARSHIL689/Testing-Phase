# Search, storage or distributed data

Matches the architecture skill: sysdesign-type-distributed-storage-search. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Confirmed data is lost when a server fails
- Search does not find what exists, or shows what was deleted or is not allowed
- Rebuilding the index interrupts service

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | query parsing, ranking rules, splitting and hashing of keys |
| database | index and source agree after create, change and delete |
| integration | one server stopped during writing; network split; confirmed writes still there; index rebuilt while in use; delayed update; rights changed after indexing |
| api | empty search, special characters, other scripts, typos, filters, paging while data changes |
| regression | fixed set of searches with expected results |
| performance | size and speed from the targets, uneven load on one key |
| non-functional | restore, adding and removing a server |

## Ask if the documents do not say

- How old may a search result be?
- What may be lost if a server fails: nothing, or the last seconds?
- Which results must come first for which search?

## Tools that fit

Suggestion: the real engine in containers with several nodes, a fixed relevance set, k6.

## Easy to get wrong

- A single node on a laptop cannot show failures between servers.
