# Online shop or marketplace

Matches the architecture skill: sysdesign-type-ecommerce-marketplace. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- The last item is sold twice
- A customer is charged twice, or charged without an order
- The price at checkout differs from the price that was shown
- A seller is paid the wrong amount

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | price, discount, tax, shipping and rounding, order of discounts; allowed order states |
| database | stock never below zero with simultaneous buyers; reservation that expires |
| api | checkout repeated with the same key gives one order; price is taken from the server |
| integration | cart, stock, payment and order together; payment succeeds but the order fails, and the reverse; refund returns stock |
| ui-e2e | search, cart, checkout, confirmation, cancel, return |
| performance | sale day: many buyers for one item |

## Ask if the documents do not say

- When is stock reserved, and for how long?
- Can discounts be combined, and in which order?
- Who bears fees on a refund?

## Tools that fit

Suggestion: payment provider's test mode, two database connections for stock races, k6 for sale days.

## Easy to get wrong

- A payment can succeed after the customer closed the page.
- Test with an item that has exactly 1 left.
