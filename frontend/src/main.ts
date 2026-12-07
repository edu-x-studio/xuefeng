import { createSSRApp } from "vue";
import App from "./App.vue";
import themePlugin from "./plugins/theme.ts";
import { themeState } from "./utils/theme.ts";

export function createApp() {
  const app = createSSRApp(App);
  // S8：移除 Pinia——stores/composables 均为零引用空壳，页面统一走 utils/* + @/api
  // 启动时按端侧持久化初始化主题
  app.use(themePlugin);
  // 兼容保留：页面模板仍可用 $theme 直接绑定 mode/style
  app.config.globalProperties.$theme = themeState;
  return { app };
}
