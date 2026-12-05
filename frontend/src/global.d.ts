// Vue 全局属性类型扩充（模块扩充，非模块声明）
// ---------------------------------------------------------------------------
// main.ts 用 app.config.globalProperties.$theme = themeState 注入主题状态，
// 各页模板以 $theme.mode / $theme.style / $theme.id 直接绑定。
// 必须带 export {} 让本文件成为「模块」，declare module "vue" 才会被 TS 当作
// 对既有 vue 模块的「扩充」（augmentation）；否则会变成覆盖 vue 全部导出的
// 「模块声明」，导致 computed/ref/reactive 等所有导出报错。
export {};

declare module "vue" {
  interface ComponentCustomProperties {
    $theme: { id: string; mode: string; style: string };
  }
}
