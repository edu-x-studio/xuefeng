import { test, expect, Page } from "@playwright/test";

// S7：查专业 Tab 补盲 + S1 演示模式 POST 缺口回归。
// 演示模式此前只覆盖 GET，POST /api/verify、/api/verify/batch 未覆盖，
// 导致主 Tab「查专业」的核心核验在离线时直接抛「演示模式暂未覆盖该功能」。
// 单测与 typecheck 都发现不了，只有真实浏览器点一遍才能守住。
async function seed(page: Page) {
  await page.addInitScript(() => {
    localStorage.setItem("zhiyuan_demo_on", "1");
    localStorage.setItem("zhiyuan_profile_v1", JSON.stringify({
      type: "object",
      data: { province: "河南", subject: "物理类", rank: "40000", major: "计算机科学与技术" },
    }));
    localStorage.setItem("zhiyuan_intro_done", "1");
  });
}

test("查专业：演示模式下核心核验可用，无「暂未覆盖」报错", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await seed(page);
  await page.goto("/");

  // 切到「查专业」tab
  await page.getByText("查专业", { exact: true }).last().click();
  await expect(page.getByText("查专业 · 你能上哪档").first()).toBeVisible({ timeout: 10_000 });

  // 档案已预置河南/物理类/40000/计算机科学与技术，直接点核验
  await page.locator("uni-button:has-text('开始交叉核验')").first().click();

  // 关键断言：结果卡片出现（S1 之前这里会抛「演示模式暂未覆盖」）
  await expect(page.getByText("计算机科学与技术").first()).toBeVisible({ timeout: 10_000 });
  await expect(page.locator("text=演示模式：这是按位次生成的示意结论").first()).toBeVisible({ timeout: 10_000 });
  // 绝不出现演示缺口报错
  await expect(page.getByText("演示模式暂未覆盖", { exact: false })).toHaveCount(0);

  // S12：证据详情默认收起，点「为什么这么判」展开，再点收起
  const toggle = page.locator("text=为什么这么判？展开判定依据与证据").first();
  await expect(toggle).toBeVisible({ timeout: 10_000 });
  // 展开前依据不可见
  await expect(page.locator("text=判定依据：该省/科类").first()).toHaveCount(0);
  await toggle.click();
  await expect(page.locator("text=判定依据：该省/科类").first()).toBeVisible({ timeout: 5_000 });
  await page.locator("text=收起判定依据与证据").first().click();
  await expect(page.locator("text=判定依据：该省/科类").first()).toHaveCount(0);

  expect(errors, `运行时异常：${errors.join(" | ")}`).toEqual([]);
});

test("查专业：批量核验与等位分 Tab 在演示模式下不报错", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await seed(page);
  await page.goto("/");
  await page.getByText("查专业", { exact: true }).last().click();
  await expect(page.getByText("查专业 · 你能上哪档").first()).toBeVisible({ timeout: 10_000 });

  // 等位分 Tab：用 .segbar-item 精确定位分段导航，避免 text= 命中正文描述
  await page.locator(".segbar-item", { hasText: "等位分" }).click();
  await expect(page.locator("uni-button:has-text('换算等位分')").first()).toBeVisible({ timeout: 8_000 });
  await page.locator("uni-button:has-text('换算等位分')").first().click();
  await page.waitForTimeout(300);
  await expect(page.getByText("演示模式暂未覆盖", { exact: false })).toHaveCount(0);

  // 批量核验 Tab：进入后自动填充候选，点批量核验
  await page.locator(".segbar-item", { hasText: "批量核验" }).click();
  await expect(page.locator("uni-button:has-text('批量核验')").first()).toBeVisible({ timeout: 10_000 });
  await page.locator("uni-button:has-text('批量核验')").first().click();
  await page.waitForTimeout(300);
  await expect(page.getByText("演示模式暂未覆盖", { exact: false })).toHaveCount(0);
  expect(errors, `运行时异常：${errors.join(" | ")}`).toEqual([]);
});

test("重算保留手填专业（S2 回归）", async ({ page }) => {
  // 该场景的核心逻辑（mergePlanWithMajors）已在 plan.test.mjs 单测覆盖。
  // 这里只验证志愿表页在演示模式下能正常渲染，不因合并逻辑引入运行时异常。
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await seed(page);
  await page.goto("/");
  await page.locator("text=志愿表").first().click();
  await page.waitForTimeout(400);
  expect(errors, `运行时异常：${errors.join(" | ")}`).toEqual([]);
});
