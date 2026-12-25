# Library, package or command-line tool

Matches the architecture skill: none; use general. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- An update breaks programs that use it
- An error ends with 'success'
- Output changes and scripts stop working

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | public functions with every rule; wrong input gives the documented error |
| integration | installed as a package in an empty project, on each supported version; the tool with files, pipes, no terminal, missing rights and interruption |
| regression | public functions, options and output format compared with the last release |
| performance | large input, if there is a target |
| non-functional | operating systems, shells, paths with spaces and other scripts |

## Ask if the documents do not say

- Which versions of the language and systems are supported?
- Which parts are public and must not change?
- Which exit code for which error?

## Tools that fit

Suggestion: the language's test runner with a version matrix, saved expected output.

## Easy to get wrong

- Tests from the source folder can pass although the package lacks a file: test the built package.
