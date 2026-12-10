import { expect, test } from "@playwright/test";
import { checkpoint } from "../evidence";
import { field } from "./_flow";
import { openEvent, pickSeats } from "./_seats";
test("TC-06 held seats can still be bought", async ({ page }) => {
  await openEvent(page);
  await pickSeats(page, 1);
  await page.getByRole("button", { name: "Hold for 10 minutes" }).click();
  await field(page, "Card number").pressSequentially("4242424242424242");
  await field(page, "Expiry (MM/YY)").pressSequentially("1230");
  await field(page, "Security code").pressSequentially("123");
  await checkpoint(page, "held and card filled");
  await page.getByRole("button", { name: /^Buy 1 seat/ }).click();
  await expect(page.getByTestId("order-confirmation")).toContainText("confirmed");
});
