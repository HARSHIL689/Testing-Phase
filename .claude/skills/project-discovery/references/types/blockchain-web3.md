# Smart contracts and web3

Matches the architecture skill: sysdesign-type-blockchain-web3. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Funds can be taken or are locked forever
- A transaction is shown as final and disappears
- Anyone can call an administrator function

## What to look at, by suite

| Suite | Look at |
|---|---|
| static | compiler warnings, contract analysis |
| unit | every function with allowed and refused callers, zero, maximum, repeated call; events |
| integration | complete flows on a local chain; call from another contract that calls back; transaction replaced, stuck or undone by a chain reorganization; index in the database follows |
| api | signature for another chain or used twice is refused |
| ui-e2e | wallet refused, wrong network, transaction pending, failed |
| security | reentrancy, rights, price source manipulation, upgrade path; an outside audit is a separate step |
| performance | fees per action against the target |

## Ask if the documents do not say

- After how many blocks is something final?
- Who may pause or upgrade, and how?
- What happens to funds in an emergency?

## Tools that fit

Suggestion: Foundry or Hardhat with a local chain, invariant tests, Slither.

## Easy to get wrong

- Local chain or test network only, never a wallet with real value.
- Deployed contracts are hard to change: treat open findings as reasons to stop.
