# Desktop application

Matches the architecture skill: sysdesign-type-desktop-app. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- An update destroys the user's files or settings
- Unsaved work is lost after a crash
- A damaged or foreign file crashes the app or runs code

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | file reading and writing, settings, version comparison |
| integration | open files of older versions, damaged files, read-only folder, full disk, two windows on one file; connection lost during sync |
| ui-e2e | main journeys on each operating system; keyboard, zoom, several screens; crash and recovery |
| security | update with a wrong signature refused; files and links from others; stored passwords |
| non-functional | install, update from the oldest supported version, go back, uninstall keeps or removes data as documented |
| performance | start time, large file, memory over hours |

## Ask if the documents do not say

- Which operating systems and versions?
- How far back must files stay readable?
- What happens to data when the app is removed?

## Tools that fit

Suggestion: Playwright for Electron, Appium or the framework's own driver, virtual machines for install tests.

## Easy to get wrong

- Windows results say nothing about macOS: list each system separately.
