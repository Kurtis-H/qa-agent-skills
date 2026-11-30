---
name: test-quality-review
description: Review automated tests for whether they would actually catch bugs - weak assertions, missing edge cases, flakiness risks and tests that can't fail. Use when asked to review, audit or improve tests, or to check test quality in a PR.
---

# Reviewing test quality

The question for every test: **if the feature broke, would this test go red?** Coverage
numbers can't answer that. A test can execute every line and assert nothing useful.

## 1. Problems to look for

| Problem | Looks like | Why it's bad |
|---|---|---|
| **Weak assertion** | only `toBeVisible()`, `status < 500`, `assert result`, `is not None` | passes when the value is wrong |
| **No assertion** | actions with no `expect`/`assert`, or only in a `try` that swallows errors | can't fail |
| **Fixed sleeps** | `waitForTimeout(3000)`, `time.sleep(2)` | slow AND flaky |
| **Retries hiding failures** | `retries: 3`, `@flaky(reruns=5)`, loops until it passes | turns real race conditions green |
| **Happy path only** | no invalid input, no boundary, no error case | misses most real bugs |
| **Missing boundaries** | a rule "at least 8" tested only with 12 | off-by-one bugs pass |
| **Shared or order-dependent state** | tests reuse the same user, or rely on running in order | flaky in parallel |
| **Testing the mock** | asserting the mock returned what it was told to return | proves nothing about the code |
| **Copied expected values** | the expected value computed with the same code under test | the bug is in both sides |
| **Brittle selectors** | long CSS/XPath chains, `nth-child(7)` | break on harmless changes |
| **Unclear name** | `test1`, `it works` | a failure says nothing |

## 2. How to judge "would it fail?"

For each important test, imagine a specific bug: change `>=` to `>`, drop the second
discount check, return an empty list, swap two fields, skip validation. If the test still
passes, it's not protecting that behavior. Real **mutation testing** tools do exactly this
automatically (mutmut for Python, Stryker for JavaScript/TypeScript), and their score is
a far better quality measure than coverage.

## 3. Go test by test

Take each test in turn and answer three questions before writing anything:

1. **What does it assert?** List its `expect`/`assert` lines.
   - None at all: **no assertion**, even if it also has other problems.
   - Only that something exists or shows (`toBeVisible()`, `is not None`, `status < 500`): **weak assertion**.
   - An exact expected value (`toHaveText('$12.40')`, `assert total == 4000`): fine. Don't
     report it. If your "fix" would be the same line that's already there, there's no problem.
2. **How does it wait?** A fixed sleep is a problem wherever it is.
3. **What wraps it?** Retries set for the test or its file.

One test can have several problems: a fixed sleep **and** no assertion are two findings,
both reported. A review that flags good tests teaches people to ignore it, so a test that
passes all three questions gets no finding.

## 4. Report

For each problem: file and line, the problem type from the table, why it matters, and the
fix, ideally the improved assertion itself.

**The line is the line of the statement that causes the problem**: the `retries: 3`
line, the `waitForTimeout` line, the weak `expect` line. Not the line of the test's name,
not a blank line next to it. When the code is shown with line numbers, use those numbers.
For a test with no assertion at all, give the line where the test starts.

```
cart.spec.ts:12 "cart works" - weak assertion
Only checks the total is visible, so a wrong total passes.
Fix: await expect(page.getByTestId('total')).toHaveText('$99.56');
```

Then list **missing tests**: the behaviors or edge cases nothing covers. These are often
more valuable than fixing existing tests. Don't flag style preferences as quality problems.
