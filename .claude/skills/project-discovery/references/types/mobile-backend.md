# Mobile app and its backend

Matches the architecture skill: sysdesign-type-mobile-backend. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- An old app version stops working after a server update
- Changes made offline are lost or doubled
- A lost phone keeps access

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | sync and conflict rules; version comparison |
| api | the oldest supported app version still works: no removed or renamed fields; retry with the same key; small replies on weak networks |
| integration | offline changes sent later, conflict on two devices, half-finished upload, token renewal, push message for a signed-out user |
| ui-e2e | main journeys on the agreed devices: permission refused, app in the background, rotation, no network, update from the previous version |
| security | storage on the phone, sign-out on all devices, links that open the app |
| non-functional | oldest supported system, battery and data use if a target exists |

## Ask if the documents do not say

- Oldest supported iOS, Android and app version?
- Who wins when two devices changed the same thing?
- Which functions must work offline?

## Tools that fit

Suggestion: Maestro or Appium, emulators, contract tests with saved requests of older versions.

## Easy to get wrong

- iOS tests need a Mac; without one they are 'not run'.
- An emulator does not show camera, battery or push problems.
