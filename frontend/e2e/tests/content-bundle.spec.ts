import { test, expect, Page } from "@playwright/test";

// L8：联机模式内容从后端聚合接口 /api/content/bundle 加载（行级表为权威源）。
// 用 page.route 拦截并返回一个带唯一标记的 bundle，验证 about 页专业数来自接口，
// 而不是打包的本地 JSON（演示模式仍走本地 JSON，由既有 E2E 覆盖）。

const MOCK_BUNDLE = {
  ok: true,
  APP_VERSION: "9.9.9-BUNDLE-E2E",
  DATA_DATE: "2099-01-01",
  QUESTIONS: [{ id: "q1", label: "联机测试题", type: "single", options: ["A", "B"], hint: "" }],
  MAJORS: [
    { name: "联机专业甲", cat: "工学", view: "recommend", tags: [], reason: "来自接口", bias: "", verify: "", source_year: 2099, source_note: "", view_source: "", evidence_grade: "A", source_url: "", reviewed_at: "", expires_at: "" },
    { name: "联机专业乙", cat: "医学", view: "caution", tags: [], reason: "来自接口", bias: "", verify: "", source_year: 2099, source_note: "", view_source: "", evidence_grade: "B", source_url: "", reviewed_at: "", expires_at: "" },
  ],
  RESOURCES: [{ name: "联机资源", cat: "tool", lic: "MIT", meta: "", desc: "", links: [] }],
  CONTENT_SOURCE: { compiled_year: "2099", compiled_date: "2099-01-01" },
  SCHOOL_GRAPH: { meta: {}, tiers: [], leagues: [], provinces: [], schools: [{ name: "联机大学", province: "北京" }] },
  GLOSSARY: { meta: {}, nodes: [], edges: [] },
};

async function seedOnline(page: Page) {
  await page.addInitScript(() => {
    // 关闭演示模式：删除键（isDemo 用 !!getStorageSync，字符串 "0" 仍为 true）
    localStorage.removeItem("zhiyuan_demo_on");
    localStorage.setItem("zhiyuan_intro_done", "1");
    (window as any).__XUEFENG_API__ = "http://bundle.test";
  });
}

test("联机模式：content 从 /api/content/bundle 加载，专业数来自接口", async ({ page }) => {
  let bundleHits = 0;
  await page.route("**/api/content/bundle", async (route) => {
    bundleHits++;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(MOCK_BUNDLE),
    });
  });
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await seedOnline(page);
  await page.goto("/");

  // 进入「我的」页（about），触发 ensureContent()
  await page.getByText("我的", { exact: true }).last().click();
  // 版本号来自接口 mock（唯一标记），证明数据来自 bundle 而非本地 JSON
  await expect(page.getByText("v9.9.9-BUNDLE-E2E", { exact: false }).first()).toBeVisible({ timeout: 10_000 });

  expect(bundleHits).toBeGreaterThan(0);
  expect(errors).toEqual([]);
});
