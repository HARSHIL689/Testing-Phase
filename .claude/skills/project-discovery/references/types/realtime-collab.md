# Chat, live updates or shared editing

Matches the architecture skill: sysdesign-type-realtime-collab. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Two people edit and one change disappears
- Messages are lost, doubled or in the wrong order after a reconnect
- Someone who was removed still receives updates

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | merging of changes in both orders gives the same result; order and duplicate rules |
| api | connection with a missing, expired and withdrawn token; message format; size limit |
| integration | two and three clients at once; connection lost during sending; return after a long time offline; server restart; member removed while connected |
| ui-e2e | two browser windows: both show the same end state; online status and typing sign disappear |
| performance | many connections; everyone reconnecting at the same time; one very busy room |

## Ask if the documents do not say

- Which change wins, or are both kept?
- How long are missed messages kept?
- How fast must an update arrive?

## Tools that fit

Suggestion: two or more real clients in one test, Playwright with several contexts, k6 WebSocket.

## Easy to get wrong

- Wait for the state, not for a number of seconds.
- A test with one client proves almost nothing here.
