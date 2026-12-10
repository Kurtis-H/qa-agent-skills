# A real run

[`pr-84/`](pr-84) is the skill run against [booking-web #84](https://github.com/Kurtis-H/booking-web/pull/84),
a practice pull request that turned on two of booking-web's planted bugs without saying which.
The plan came from the PR's text and the product's documented behavior.

- 8 cases: 7 automated on desktop Chrome and a phone, 1 for a person with a screen reader.
- 5 passed. 2 failed, each confirmed against `main` and filed:
  [#85](https://github.com/Kurtis-H/booking-web/issues/85) an 11th seat past the limit, and
  [#86](https://github.com/Kurtis-H/booking-web/issues/86) a countdown reading 9:5.
- Firefox is listed as not run, because the machine had none.
- [The comment it posted](https://github.com/Kurtis-H/booking-web/pull/84#issuecomment-7596130923).
- [Every video, screenshot and trace](https://github.com/Kurtis-H/booking-web/tree/qa-evidence/pr-84).

Before the real failures, the run turned up three bugs in its own tests:
- a helper that clicked the same seat ten times;
- a read of the seat map before it had loaded;
- a countdown check that depended on the machine's speed.

Each was caught by running the same cases on `main`, where they also failed, and fixed before any
bug was filed. Step 4 of the skill exists for this.
