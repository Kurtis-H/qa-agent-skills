import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { openEvent, pickSeats } from "./_seats";
test("TC-01 an order can hold 10 seats", async ({ page }) => {
  await openEvent(page);
  await pickSeats(page, 10);
  await expect(page.getByRole("button", { name: "Buy 10 seats" })).toBeVisible();
  await checkpoint(page, "10 seats");
});
