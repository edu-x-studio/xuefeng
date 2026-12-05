import { test, expect, Page } from "@playwright/test";

// C3 核心链路冒烟（对齐施工图阶段三）：
//   输入位次 → 判断 → 推荐 → 下钻 → 志愿表
// 全程演示模式 + 预设档案，离线可跑，不依赖后端。
// 这类问题（any is not defined / wd-collapse value must be Array / picker 无选项）
// 单测与 typecheck 都放过，只有真实浏览器点一遍才能发现——本测试就是守这条底线。

async function seed(page: Page) {
  await page.addInitScript(() => {
    // 演示模式：内置样例数据，无需后端
    localStorage.setItem("zhiyuan_demo_on", "1");
    // uni-app H5 的 setStorageSync 对对象存的是 {type:'object', data:{...}} 包装格式，
    // getStorageSync 会按此解包；手存裸 JSON 会被当成字符串导致档案读不出来。
    localStorage.setItem("zhiyuan_profile_v1", JSON.stringify({
      type: "object",
      data: { province: "河南", subject: "物理类", rank: "40000", major: "计算机科学与技术" },
    }));
    // 跳过首启引导，避免遮挡点击
    localStorage.setItem("zhiyuan_intro_done", "1");
  });
}

test("首屏 + 我的页渲染无运行时崩溃", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await seed(page);
  await page.goto("/");
  // verdict 自动 run：条件条 + 演示数据徽章出现
  await expect(page.locator("text=河南 · 物理类 · 40000 名").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("text=演示数据").first()).toBeVisible();
  // 切到「我的」tab（exact 匹配，避免命中正文里的「我的档案」等）：档案摘要/演示开关/内容可溯
  await page.getByText("我的", { exact: true }).last().click();
  await expect(page.locator(".pf-rank").first()).toHaveText("40000", { timeout: 10_000 });
  await expect(page.getByText("内容可溯", { exact: true }).first()).toBeVisible();
  expect(errors, `运行时异常：${errors.join(" | ")}`).toEqual([]);
});

test("核心链路：判断 → 推荐冲稳保 → 志愿表", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await seed(page);
  await page.goto("/");
  // 1) 判断：verdict 自动 run 出结论
  await expect(page.locator("text=河南 · 物理类 · 40000 名").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("text=演示数据").first()).toBeVisible();

  // 2) 切到「院校池」tab → 点外层 wd-button（内层 button__text 会被外层拦截 pointer events）
  await page.locator("text=院校池").first().click();
  await expect(page.locator("text=能上哪些学校").first()).toBeVisible({ timeout: 10_000 });
  await page.locator("uni-button:has-text('生成院校推荐')").first().click();
  // 演示模式 tiers 有数据：冲/稳/保档位标签出现
  await expect(page.locator("text=冲").first()).toBeVisible({ timeout: 10_000 });
  await expect(page.locator("text=稳").first()).toBeVisible();

  // 3) 切到「志愿表」tab → 页面可渲染
  await page.locator("text=志愿表").first().click();
  await expect(page.locator("uni-view").filter({ hasText: "志愿表" }).first()).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(400);

  expect(errors, `运行时异常：${errors.join(" | ")}`).toEqual([]);
});
