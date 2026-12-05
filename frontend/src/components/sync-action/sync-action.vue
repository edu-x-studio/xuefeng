<template>
  <view class="sync-action" v-if="visible">
    <wd-button
      size="small"
      type="primary"
      plain
      :loading="busy"
      :disabled="busy"
      custom-style="border-radius:0;font-size:24rpx;padding:0 24rpx"
      @click="onSync"
    >{{ busy ? "同步中…" : label }}</wd-button>
    <text v-if="tip" class="sync-tip">{{ tip }}</text>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { api } from "@/utils/api";
import { syncGradeTip } from "@/utils/theme";

// 前端按需同步按钮：点击 → 调受控同步 API → 成功 emit done 让父页重查。
// 服务端开关关闭（403）或不支持时，visible=false 自动隐藏，优雅降级。
const props = withDefaults(defineProps<{
  target: string;            // rank_table / school_lines / admission
  province?: string;
  year?: number;
  label?: string;
}>(), { label: "立即同步" });

const emit = defineEmits<{
  (e: "done"): void;
  (e: "fail", err: string): void;
}>();

const busy = ref(false);
const visible = ref(true);
const tip = ref("");

async function onSync() {
  if (busy.value) return;
  busy.value = true;
  tip.value = "";
  try {
    const r: any = await api.clientSync({
      target: props.target,
      province: props.province,
      year: props.year,
    });
    if (r && r.ok) {
      // A1 / 纪律 6：同步只提升可用性，不改权威等级——提示必须带档位说明，
      // 禁止「官方数据已同步」一类误读（按 target 固定映射，与四档口径同源）。
      tip.value = syncGradeTip(props.target);
      emit("done");
    } else {
      tip.value = (r && r.message) || "未同步到数据";
    }
  } catch (e: any) {
    const msg = String((e && e.message) || "同步失败");
    // 服务端未开启 / 不支持 → 隐藏按钮，避免反复点一个永远失败的操作
    if (msg.indexOf("未开启") >= 0 || msg.indexOf("不支持") >= 0) {
      visible.value = false;
    } else {
      tip.value = msg;
      emit("fail", msg);
    }
  } finally {
    busy.value = false;
  }
}
</script>

<style scoped>
.sync-action { display: flex; align-items: center; gap: 16rpx; margin-top: 16rpx; flex-wrap: wrap; }
.sync-tip { font-size: 22rpx; color: var(--xf-text-3, #8f96a2); }
</style>
