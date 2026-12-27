import { importShared } from './__federation_fn_import-JrT3xvdd.js';

const root = "plugin/EpisodeStillFill";
const unwrap = (result) => result?.data ?? result;
function stamp(at, date = false) {
  const d = new Date(at * 1e3);
  const pad = (n) => String(n).padStart(2, "0");
  return (date ? pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " : "") + [d.getHours(), d.getMinutes(), d.getSeconds()].map(pad).join(":");
}
function duration(seconds) {
  const n = Math.max(0, seconds);
  if (n >= 3600) return Math.floor(n / 3600) + " 小时 " + Math.floor(n / 60) % 60 + " 分";
  return (n >= 60 ? Math.floor(n / 60) + " 分 " : "") + n % 60 + " 秒";
}

const {defineComponent:_defineComponent$1} = await importShared('vue');

const {createElementVNode:_createElementVNode$1,openBlock:_openBlock$1,createElementBlock:_createElementBlock$1} = await importShared('vue');

const _hoisted_1$1 = {
  width: "18",
  height: "18",
  viewBox: "0 0 24 24",
  fill: "none",
  "aria-hidden": "true",
  stroke: "currentColor",
  "stroke-width": "1.8",
  "stroke-linecap": "round",
  "stroke-linejoin": "round"
};
const _hoisted_2$1 = ["d"];
const _sfc_main$1 = /* @__PURE__ */ _defineComponent$1({
  __name: "Icon",
  props: {
    name: {}
  },
  setup(__props) {
    const shapes = {
      mark: "M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v8M3 5v14a2 2 0 0 0 2 2h6M7 3v18M17 3v7M3 8h4m-4 8h4M17 8h4M11 12l1.5-1.5M13 18l3 3 6-7",
      close: "M6 6l12 12M6 18 18 6",
      refresh: "M20 4v6h-6 M4 20v-6h6 M20 10a8.2 8.2 0 0 0-15-3 M4 14a8.2 8.2 0 0 0 15 3",
      settings: "M4 7h5m5 0h6M4 17h9m5 0h2M9 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
      panel: "M3 4h18v16H3zM3 10h18M10 10v10",
      search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
      play: "M6 4l13 8-13 8z",
      pulse: "M2 12h5l3-8 4 16 3-8h5",
      log: "M4 5h1m4 0h11M4 12h1m4 0h11M4 19h1m4 0h11",
      monitor: "M3 4h18v13H3zM8 21h8m-4-4v4M7 11h2l2-3 2 5 2-2h2"
    };
    return (_ctx, _cache) => {
      return _openBlock$1(), _createElementBlock$1("svg", _hoisted_1$1, [
        _createElementVNode$1("path", {
          d: shapes[__props.name]
        }, null, 8, _hoisted_2$1)
      ]);
    };
  }
});

const {computed: computed$1,onBeforeUnmount,onMounted,ref,shallowRef,watch} = await importShared('vue');
function useStatus(api, logs, allow = () => true) {
  const state = shallowRef();
  const fault = ref("");
  const loading = ref(false);
  const running = computed$1(() => !!state.value?.batch && !state.value.batch.finished);
  let disposed = false;
  let timer = 0;
  let repeat = false;
  function schedule(ms) {
    window.clearTimeout(timer);
    if (!disposed && !document.hidden && allow()) timer = window.setTimeout(refresh, ms);
  }
  async function refresh() {
    if (disposed || document.hidden) return;
    if (loading.value) {
      repeat = true;
      return;
    }
    loading.value = true;
    try {
      const result = unwrap(await api.get(root + "/status" + (logs ? "" : "?logs=false")));
      if (typeof result?.enabled !== "boolean" || !Array.isArray(result.logs)) throw Error();
      if (!disposed) {
        state.value = result;
        fault.value = "";
      }
    } catch {
      fault.value = "状态更新失败，请检查 MP 连接与管理员权限。";
    } finally {
      loading.value = false;
      schedule(repeat ? 150 : fault.value ? 15e3 : running.value ? 2e3 : logs ? 6e3 : 15e3);
      repeat = false;
    }
  }
  function visibility() {
    if (!document.hidden && allow()) void refresh();
    else window.clearTimeout(timer);
  }
  watch(allow, visibility);
  onMounted(() => {
    document.addEventListener("visibilitychange", visibility);
    void refresh();
  });
  onBeforeUnmount(() => {
    disposed = true;
    window.clearTimeout(timer);
    document.removeEventListener("visibilitychange", visibility);
  });
  return { state, fault, loading, running, refresh };
}

const {defineComponent:_defineComponent} = await importShared('vue');

const {toDisplayString:_toDisplayString,createElementVNode:_createElementVNode,unref:_unref,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,normalizeClass:_normalizeClass,createTextVNode:_createTextVNode,Fragment:_Fragment,normalizeStyle:_normalizeStyle,renderList:_renderList} = await importShared('vue');

const _hoisted_1 = { class: "esf-progress" };
const _hoisted_2 = { class: "esf-row esf-sub" };
const _hoisted_3 = { key: 0 };
const _hoisted_4 = { class: "esf-row esf-focus" };
const _hoisted_5 = {
  key: 0,
  class: "esf-tag"
};
const _hoisted_6 = { key: 0 };
const _hoisted_7 = ["title"];
const _hoisted_8 = ["aria-valuenow"];
const _hoisted_9 = { class: "esf-row esf-sub" };
const _hoisted_10 = { key: 0 };
const _hoisted_11 = { key: 1 };
const _hoisted_12 = { key: 2 };
const _hoisted_13 = {
  key: 0,
  class: "esf-counters"
};
const {computed} = await importShared('vue');
const _sfc_main = /* @__PURE__ */ _defineComponent({
  __name: "Progress",
  props: {
    state: {},
    compact: { type: Boolean }
  },
  setup(__props) {
    const props = __props;
    const batch = computed(() => props.state.batch);
    const running = computed(() => batch.value && !batch.value.finished);
    const percent = computed(() => {
      const b = batch.value;
      return b?.total && b.phase !== "discover" ? Math.floor(100 * b.processed / b.total) : 0;
    });
    const title = computed(() => {
      const b = batch.value;
      if (!props.state.enabled) return props.state.error ? "配置需要调整" : "插件未启用";
      if (!b) return props.state.queued ? "等待复查" : "等待首次任务";
      return { discover: "正在统计视频", scrape: "正在检查", refresh: "正在通知 Jellyfin", done: "上次任务已完成", error: "上次任务中断" }[b.phase];
    });
    const counters = computed(() => {
      const c = batch.value?.counts || {};
      return [
        { label: "无需补刮", value: (c.complete || 0) + (c.exists || 0) },
        {
          label: batch.value?.preview ?? props.state.preview ? "预览可补" : "已补文件",
          value: c.preview || c.saved || 0,
          color: "success"
        },
        { label: "源端暂缺", value: c.missing || 0, color: "warn" },
        { label: "跳过 / 失败", value: (c.skip || 0) + (c.error || 0), color: "error" }
      ];
    });
    return (_ctx, _cache) => {
      return _openBlock(), _createElementBlock("div", _hoisted_1, [
        _createElementVNode("div", _hoisted_2, [
          _createElementVNode("span", null, _toDisplayString(batch.value?.source || "目录补漏") + " · " + _toDisplayString(batch.value?.preview ?? __props.state.preview ? "仅预览" : "仅补缺失"), 1),
          batch.value ? (_openBlock(), _createElementBlock("span", _hoisted_3, _toDisplayString(batch.value.finished ? _unref(stamp)(batch.value.finished, true) : "已用 " + _unref(duration)(__props.state.time - batch.value.started)), 1)) : _createCommentVNode("", true)
        ]),
        _createElementVNode("div", _hoisted_4, [
          _createElementVNode("div", null, [
            _createElementVNode("strong", {
              class: _normalizeClass({ error: batch.value?.phase === "error" })
            }, _toDisplayString(title.value), 3),
            running.value && batch.value?.phase === "scrape" ? (_openBlock(), _createElementBlock("span", _hoisted_5, _toDisplayString(batch.value.action), 1)) : _createCommentVNode("", true)
          ]),
          batch.value?.total && batch.value.phase !== "discover" ? (_openBlock(), _createElementBlock("b", _hoisted_6, _toDisplayString(percent.value) + "%", 1)) : _createCommentVNode("", true)
        ]),
        _createElementVNode("div", {
          class: "esf-file",
          title: batch.value?.current || __props.state.next
        }, [
          running.value && batch.value ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
            _createTextVNode(_toDisplayString(batch.value.phase === "refresh" ? "等待受理 " + batch.value.pending + " 条变更路径" : batch.value.current || batch.value.action), 1)
          ], 64)) : !__props.state.enabled ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
            _createTextVNode(_toDisplayString(__props.state.error || "请在插件配置中选择媒体目录并启用。"), 1)
          ], 64)) : __props.state.next ? (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
            _createTextVNode("待复查 · " + _toDisplayString(__props.state.next), 1)
          ], 64)) : batch.value ? (_openBlock(), _createElementBlock(_Fragment, { key: 3 }, [
            _createTextVNode(_toDisplayString(batch.value.error || "用时 " + _unref(duration)((batch.value.finished || __props.state.time) - batch.value.started) + (batch.value.notified || batch.value.pending ? " · Jellyfin 已受理 " + batch.value.notified + "，待重试 " + batch.value.pending : "")), 1)
          ], 64)) : (_openBlock(), _createElementBlock(_Fragment, { key: 4 }, [
            _createTextVNode(_toDisplayString(__props.compact ? "暂无记录" : "等待媒体库变动，或手动检查已有文件。"), 1)
          ], 64))
        ], 8, _hoisted_7),
        _createElementVNode("div", {
          class: "esf-bar",
          role: "progressbar",
          "aria-label": "视频检查进度",
          "aria-valuenow": batch.value?.phase === "discover" ? void 0 : percent.value
        }, [
          _createElementVNode("i", {
            class: _normalizeClass({ discover: batch.value?.phase === "discover", stopped: batch.value?.phase === "error" }),
            style: _normalizeStyle({ width: percent.value + "%" })
          }, null, 6)
        ], 8, _hoisted_8),
        _createElementVNode("div", _hoisted_9, [
          _createElementVNode("span", null, _toDisplayString(batch.value?.phase === "discover" ? "已发现 " + batch.value.total : "已检查 " + (batch.value?.processed || 0) + " / " + (batch.value?.total || 0)) + " 个视频", 1),
          __props.compact ? (_openBlock(), _createElementBlock("span", _hoisted_10, "待复查 " + _toDisplayString(__props.state.queued), 1)) : batch.value?.counts.deferred ? (_openBlock(), _createElementBlock("span", _hoisted_11, "暂缓 " + _toDisplayString(batch.value.counts.deferred) + " 个", 1)) : batch.value?.phase === "scrape" ? (_openBlock(), _createElementBlock("span", _hoisted_12, "每 2 秒更新")) : _createCommentVNode("", true)
        ]),
        !__props.compact ? (_openBlock(), _createElementBlock("div", _hoisted_13, [
          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(counters.value, (c) => {
            return _openBlock(), _createElementBlock("div", {
              key: c.label
            }, [
              _createElementVNode("b", {
                class: _normalizeClass(c.value ? c.color : "")
              }, _toDisplayString(c.value), 3),
              _createElementVNode("span", null, _toDisplayString(c.label), 1)
            ]);
          }), 128))
        ])) : _createCommentVNode("", true)
      ]);
    };
  }
});

export { _sfc_main$1 as _, _sfc_main as a, unwrap as b, duration as d, root as r, stamp as s, useStatus as u };
