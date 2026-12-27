import { test, expect } from "@playwright/test";

// Synthetic inputs only. Run against the local API with trusted models and OCR installed.
for (const width of [1440, 375]) {
  test("local dashboard " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 960 });
    const external: string[] = [];
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.hostname === "127.0.0.1") return route.continue();
      external.push(url.hostname);
      return route.abort();
    });
    const button = (name: string) =>
      page.getByRole("button", { name, exact: true });
    const fits = async () =>
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
    await page.goto("/");
    await expect(page.getByText("API connected")).toBeVisible();
    await fits();
    await page.screenshot({
      path: "test-results/overview-" + width + ".png",
      fullPage: true,
    });
    await page.locator("nav").getByText("New scan").press("Enter");
    await page
      .getByLabel("Message text")
      .fill(
        "Urgent! Share your OTP at https://example.org/a?x=1&y=2 or https://example.com/pay <img src=x>",
      );
    await button("Analyze Message").click();
    await expect(page.locator("code")).toHaveCount(2);
    await expect(page.locator("code").first()).toContainText("x=1&y=2");
    await expect(page.locator("article a, article img")).toHaveCount(0);
    await expect(page.locator("mark").first()).toBeVisible();
    await fits();
    await button("Clear & start over").click();
    await button("Email").click();
    await page.getByLabel("Subject", { exact: true }).fill("Meeting");
    await page.getByLabel("Email body").fill("The meeting starts at noon.");
    await button("Analyze Email").click();
    await expect(page.getByText(/Text model email-v1/)).toBeVisible();
    await button("New scan").click();
    await button("URL").click();
    await page.getByLabel("Website address").fill("invalid address");
    await button("Analyze URL").click();
    await expect(page.getByRole("alert")).toBeVisible();
    await page.getByLabel("Website address").fill("https://example.org/");
    await button("Analyze URL").click();
    await expect(page.locator("code")).toHaveText("https://example.org/");
    for (const text of ["Meeting starts at noon", ""]) {
      await button("New scan").click();
      await button("Screenshot").click();
      const png = await page.evaluate((t) => {
        const c = document.createElement("canvas");
        c.width = 900;
        c.height = 160;
        const ctx = c.getContext("2d")!;
        ctx.fillStyle = "white";
        ctx.fillRect(0, 0, 900, 160);
        ctx.fillStyle = "black";
        ctx.font = "52px Arial";
        ctx.fillText(t, 35, 98);
        return c.toDataURL().split(",")[1];
      }, text);
      await page
        .getByLabel("Upload screenshot")
        .setInputFiles({
          name: "synthetic.png",
          mimeType: "image/png",
          buffer: Buffer.from(png, "base64"),
        });
      await button("Analyze Screenshot").click();
      const edit = page.getByLabel("Corrected message text");
      await expect(edit).toBeVisible();
      if (text) await expect(edit).toHaveValue(/Meeting/);
      else await expect(page.locator(".score")).toHaveText("Unavailable");
      await edit.fill("The meeting is at noon.");
      await button("Rescan as message").click();
      await expect(edit).toHaveCount(0);
      await expect(page.getByText(/Text model sms-v1/)).toBeVisible();
    }
    await button("Model insights").click();
    await expect(page.locator("table")).toHaveCount(6);
    // Frozen v1 reports in artifacts/metrics. No model evaluation runs here.
    for (const [version, f1] of [
      ["sms-v1", "0.8929"],
      ["email-v1", "0.9889"],
      ["url-v1", "0.7457"],
    ]) {
      const panel = page.locator("section").filter({ hasText: version });
      await expect(panel).toContainText("Macro F1 " + f1);
    }
    await fits();
    expect(external).toEqual([]);
  });
}
