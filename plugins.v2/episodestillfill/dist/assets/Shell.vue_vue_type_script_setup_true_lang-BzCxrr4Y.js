import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _sfc_main$2, s as stamp, r as root, b as unwrap, u as useStatus, a as _sfc_main$3, d as duration } from './panel-wQWAPsjp.js';

const _export_sfc = (sfc, props) => {
  const target = sfc.__vccOpts || sfc;
  for (const [key, val] of props) {
    target[key] = val;
  }
  return target;
};

const {defineComponent:_defineComponent$1} = await importShared('vue');

const {toDisplayString:_toDisplayString$1,createElementVNode:_createElementVNode$1,createVNode:_createVNode$1,createTextVNode:_createTextVNode$1,openBlock:_openBlock$1,createElementBlock:_createElementBlock$1,createCommentVNode:_createCommentVNode$1,unref:_unref$1,normalizeClass:_normalizeClass$1,vModelText:_vModelText$1,withDirectives:_withDirectives$1,renderList:_renderList$1,Fragment:_Fragment$1,vModelSelect:_vModelSelect,vModelCheckbox:_vModelCheckbox} = await importShared('vue');

const _hoisted_1$1 = {
  class: "esf-box results",
  "aria-label": "扫描结果"
};
const _hoisted_2$1 = {
  key: 0,
  class: "esf-empty"
};
const _hoisted_3$1 = { class: "esf-row intro" };
const _hoisted_4$1 = { class: "counts" };
const _hoisted_5$1 = { class: "actions" };
const _hoisted_6$1 = ["disabled"];
const _hoisted_7$1 = ["disabled"];
const _hoisted_8$1 = {
  key: 0,
  class: "esf-alert",
  role: "alert"
};
const _hoisted_9$1 = {
  key: 1,
  class: "esf-alert",
  role: "alert"
};
const _hoisted_10$1 = {
  key: 2,
  class: "esf-now",
  role: "status"
};
const _hoisted_11$1 = { class: "esf-row toolbar" };
const _hoisted_12$1 = { class: "selection" };
const _hoisted_13$1 = ["disabled", "checked", "indeterminate"];
const _hoisted_14$1 = { class: "filters" };
const _hoisted_15$1 = { class: "esf-search" };
const _hoisted_16$1 = ["value"];
const _hoisted_17$1 = ["aria-busy"];
const _hoisted_18$1 = { class: "media" };
const _hoisted_19$1 = ["value", "disabled", "aria-label"];
const _hoisted_20$1 = { key: 0 };
const _hoisted_21$1 = { key: 0 };
const _hoisted_22$1 = { key: 0 };
const _hoisted_23$1 = ["disabled", "title", "onClick"];
const _hoisted_24$1 = {
  key: 4,
  class: "esf-empty"
};
const _hoisted_25$1 = {
  key: 5,
  class: "esf-row"
};
const _hoisted_26$1 = ["disabled"];
const _hoisted_27$1 = ["disabled"];
const {computed: computed$1,onBeforeUnmount,ref: ref$1,shallowRef,watch: watch$1} = await importShared('vue');
const _sfc_main$1 = /* @__PURE__ */ _defineComponent$1({
  __name: "Results",
  props: {
    api: {},
    summary: {},
    active: { type: Boolean },
    busy: { type: Boolean },
    enabled: { type: Boolean }
  },
  emits: ["scan", "fill"],
  setup(__props, { emit: __emit }) {
    const props = __props;
    const emit = __emit;
    const labels = {
      ready: "可补",
      saved: "已补",
      exists: "已存在",
      missing: "源端暂无",
      skip: "跳过",
      failed: "失败"
    };
    const result = shallowRef();
    const selected = ref$1(/* @__PURE__ */ new Set());
    const state = ref$1("");
    const query = ref$1("");
    const term = ref$1("");
    const page = ref$1(1);
    const loading = ref$1(false);
    const fault = ref$1("");
    const list = ref$1();
    let ticket = 0;
    let timer = 0;
    const ready = computed$1(() => result.value?.rows.filter((r) => r.state === "ready") || []);
    const checked = computed$1(() => ready.value.filter((r) => selected.value.has(r.id)).length);
    const syncing = computed$1(() => loading.value || term.value !== query.value.trim());
    const locked = computed$1(() => !props.enabled || props.busy || syncing.value || !!fault.value || !props.summary?.complete || result.value?.summary?.scan_id !== props.summary.scan_id || result.value.summary.revision !== props.summary.revision);
    async function load() {
      const current = ++ticket;
      loading.value = false;
      fault.value = "";
      if (!props.active || !props.summary) return;
      loading.value = true;
      try {
        const url = root + "/results?page=" + page.value + "&size=30&state=" + state.value + "&q=" + encodeURIComponent(term.value);
        const data = unwrap(await props.api.get(url));
        if (current !== ticket) return;
        if (!Array.isArray(data?.rows)) throw Error();
        if (data.summary?.scan_id !== props.summary?.scan_id) {
          fault.value = "扫描结果已更换，请刷新面板。";
          return;
        }
        for (const row of data.rows) if (row.state !== "ready") selected.value.delete(row.id);
        result.value = data;
      } catch {
        if (current === ticket) fault.value = "读取扫描结果失败，请重试。";
      } finally {
        if (current === ticket) loading.value = false;
      }
    }
    watch$1(query, (value) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        term.value = value.trim();
      }, 250);
    });
    watch$1(() => props.summary?.scan_id, () => {
      selected.value.clear();
      result.value = void 0;
      state.value = query.value = term.value = "";
      page.value = 1;
    });
    watch$1([term, state], () => {
      page.value = 1;
    });
    watch$1([term, state, page], () => {
      if (list.value) list.value.scrollTop = 0;
    });
    watch$1([
      () => props.active,
      () => props.summary?.scan_id,
      () => props.summary?.complete,
      () => props.summary?.revision,
      term,
      state,
      page
    ], load, { immediate: true });
    onBeforeUnmount(() => {
      ++ticket;
      window.clearTimeout(timer);
    });
    function togglePage() {
      if (locked.value) return;
      const remove = checked.value === ready.value.length;
      for (const row of ready.value) {
        if (remove) selected.value.delete(row.id);
        else selected.value.add(row.id);
      }
    }
    function fill(mode) {
      if (locked.value || !props.summary?.ready) return;
      const { scan_id, ready: count } = props.summary;
      let text;
      let request;
      if (mode === "all") {
        text = "补刮本次扫描的全部 " + count + " 个可补项？包含其他页和筛选外的项目。";
        request = { scan_id, all: true };
      } else if (mode === "selected") {
        if (!selected.value.size) return;
        text = "补刮已勾选的 " + selected.value.size + " 项？包含跨页和筛选前的选择。";
        request = { scan_id, ids: [...selected.value] };
      } else {
        if (mode.state !== "ready") return;
        text = "只补刮这一个项目？\n" + mode.video + "\n" + mode.item + " · " + mode.file;
        request = { scan_id, ids: [mode.id] };
      }
      if (!window.confirm(text + "\n将实际写入缺失文件，已有文件不覆盖。")) return;
      emit("fill", request);
      if (typeof mode === "string") selected.value.clear();
      else selected.value.delete(mode.id);
    }
    return (_ctx, _cache) => {
      return _openBlock$1(), _createElementBlock$1("section", _hoisted_1$1, [
        !__props.summary ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_2$1, [
          _createElementVNode$1("p", null, _toDisplayString$1(__props.busy ? "等待扫描结果…" : __props.enabled ? "尚无扫描结果。扫描只检查缺失项，不写入媒体文件。" : "请先启用插件并选择媒体目录。"), 1),
          __props.enabled && !__props.busy ? (_openBlock$1(), _createElementBlock$1("button", {
            key: 0,
            type: "button",
            class: "esf-btn primary",
            onClick: _cache[0] || (_cache[0] = ($event) => emit("scan"))
          }, [
            _createVNode$1(_sfc_main$2, { name: "search" }),
            _cache[9] || (_cache[9] = _createTextVNode$1("开始扫描 ", -1))
          ])) : _createCommentVNode$1("", true)
        ])) : (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 1 }, [
          _createElementVNode$1("div", _hoisted_3$1, [
            _createElementVNode$1("div", null, [
              _createElementVNode$1("h3", null, [
                _createVNode$1(_sfc_main$2, { name: "log" }),
                _cache[10] || (_cache[10] = _createTextVNode$1("扫描明细 ", -1)),
                _createElementVNode$1("small", null, _toDisplayString$1(_unref$1(stamp)(__props.summary.created, true)), 1)
              ]),
              _createElementVNode$1("div", _hoisted_4$1, [
                _createTextVNode$1("共 " + _toDisplayString$1(__props.summary.total) + " 项 ", 1),
                _createElementVNode$1("b", null, "可补 " + _toDisplayString$1(__props.summary.ready), 1),
                _createTextVNode$1(" 已补 " + _toDisplayString$1(__props.summary.saved), 1)
              ])
            ]),
            _createElementVNode$1("div", _hoisted_5$1, [
              _createElementVNode$1("button", {
                type: "button",
                class: _normalizeClass$1(["esf-btn", { primary: selected.value.size }]),
                disabled: locked.value || !selected.value.size,
                onClick: _cache[1] || (_cache[1] = ($event) => fill("selected"))
              }, "补刮所选（" + _toDisplayString$1(selected.value.size) + "）", 11, _hoisted_6$1),
              _createElementVNode$1("button", {
                type: "button",
                class: _normalizeClass$1(["esf-btn", { primary: !selected.value.size }]),
                disabled: locked.value || !__props.summary.ready,
                title: "补刮本次扫描全部可补项，不限当前页或筛选条件",
                onClick: _cache[2] || (_cache[2] = ($event) => fill("all"))
              }, "全部补刮（" + _toDisplayString$1(__props.summary.ready) + "）", 11, _hoisted_7$1)
            ])
          ]),
          __props.summary.error ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_8$1, _toDisplayString$1(__props.summary.error), 1)) : _createCommentVNode$1("", true),
          fault.value ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_9$1, [
            _createTextVNode$1(_toDisplayString$1(fault.value) + " ", 1),
            _createElementVNode$1("button", {
              type: "button",
              class: "esf-btn",
              onClick: load
            }, "重试")
          ])) : !__props.summary.complete || __props.busy ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_10$1, _toDisplayString$1(!__props.summary.complete ? "扫描中，结果陆续更新。扫描结束后可选择补刮。" : "任务进行中，请等待任务结束后再补刮。"), 1)) : _createCommentVNode$1("", true),
          _createElementVNode$1("div", _hoisted_11$1, [
            _createElementVNode$1("div", _hoisted_12$1, [
              _createElementVNode$1("label", null, [
                _createElementVNode$1("input", {
                  type: "checkbox",
                  disabled: locked.value || !ready.value.length,
                  checked: !!ready.value.length && checked.value === ready.value.length,
                  indeterminate: checked.value > 0 && checked.value < ready.value.length,
                  onChange: togglePage
                }, null, 40, _hoisted_13$1),
                _cache[11] || (_cache[11] = _createTextVNode$1(" 本页全选 ", -1))
              ]),
              selected.value.size ? (_openBlock$1(), _createElementBlock$1("button", {
                key: 0,
                type: "button",
                class: "clear",
                onClick: _cache[3] || (_cache[3] = ($event) => selected.value.clear())
              }, "清空选择")) : _createCommentVNode$1("", true)
            ]),
            _createElementVNode$1("div", _hoisted_14$1, [
              _createElementVNode$1("label", _hoisted_15$1, [
                _createVNode$1(_sfc_main$2, { name: "search" }),
                _withDirectives$1(_createElementVNode$1("input", {
                  "onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => query.value = $event),
                  type: "search",
                  "aria-label": "搜索扫描结果",
                  placeholder: "搜索片名或文件"
                }, null, 512), [
                  [_vModelText$1, query.value]
                ])
              ]),
              _withDirectives$1(_createElementVNode$1("select", {
                "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => state.value = $event),
                "aria-label": "筛选结果状态"
              }, [
                _cache[12] || (_cache[12] = _createElementVNode$1("option", { value: "" }, "全部状态", -1)),
                (_openBlock$1(), _createElementBlock$1(_Fragment$1, null, _renderList$1(labels, (title, value) => {
                  return _createElementVNode$1("option", {
                    key: value,
                    value
                  }, _toDisplayString$1(title), 9, _hoisted_16$1);
                }), 64))
              ], 512), [
                [_vModelSelect, state.value]
              ])
            ])
          ]),
          result.value?.rows.length ? (_openBlock$1(), _createElementBlock$1("div", {
            key: 3,
            ref_key: "list",
            ref: list,
            class: "list",
            "aria-busy": loading.value
          }, [
            _createElementVNode$1("table", null, [
              _cache[13] || (_cache[13] = _createElementVNode$1("thead", null, [
                _createElementVNode$1("tr", null, [
                  _createElementVNode$1("th", { scope: "col" }, "视频 / 目录"),
                  _createElementVNode$1("th", { scope: "col" }, "补刮项目 / 目标文件"),
                  _createElementVNode$1("th", { scope: "col" }, "状态 / 原因"),
                  _createElementVNode$1("th", { scope: "col" }, "操作")
                ])
              ], -1)),
              _createElementVNode$1("tbody", null, [
                (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(result.value.rows, (row) => {
                  return _openBlock$1(), _createElementBlock$1("tr", {
                    key: row.id,
                    class: _normalizeClass$1({ picked: selected.value.has(row.id) })
                  }, [
                    _createElementVNode$1("td", null, [
                      _createElementVNode$1("label", _hoisted_18$1, [
                        _withDirectives$1(_createElementVNode$1("input", {
                          type: "checkbox",
                          "onUpdate:modelValue": _cache[6] || (_cache[6] = ($event) => selected.value = $event),
                          value: row.id,
                          disabled: locked.value || row.state !== "ready",
                          "aria-label": "选择 " + row.video + " 的" + row.item
                        }, null, 8, _hoisted_19$1), [
                          [_vModelCheckbox, selected.value]
                        ]),
                        _createElementVNode$1("span", null, [
                          _createTextVNode$1(_toDisplayString$1(row.video), 1),
                          row.folder ? (_openBlock$1(), _createElementBlock$1("small", _hoisted_20$1, _toDisplayString$1(row.folder), 1)) : _createCommentVNode$1("", true)
                        ])
                      ])
                    ]),
                    _createElementVNode$1("td", null, [
                      _createTextVNode$1(_toDisplayString$1(row.item), 1),
                      row.file ? (_openBlock$1(), _createElementBlock$1("small", _hoisted_21$1, _toDisplayString$1(row.file), 1)) : _createCommentVNode$1("", true)
                    ]),
                    _createElementVNode$1("td", null, [
                      _createElementVNode$1("span", {
                        class: _normalizeClass$1(["esf-kind", row.state])
                      }, _toDisplayString$1(labels[row.state] || row.state), 3),
                      row.message ? (_openBlock$1(), _createElementBlock$1("small", _hoisted_22$1, _toDisplayString$1(row.message), 1)) : _createCommentVNode$1("", true)
                    ]),
                    _createElementVNode$1("td", null, [
                      row.state === "ready" ? (_openBlock$1(), _createElementBlock$1("button", {
                        key: 0,
                        type: "button",
                        class: "esf-btn",
                        disabled: locked.value,
                        title: "只补刮此项：" + row.item,
                        onClick: ($event) => fill(row)
                      }, "补刮", 8, _hoisted_23$1)) : _createCommentVNode$1("", true)
                    ])
                  ], 2);
                }), 128))
              ])
            ])
          ], 8, _hoisted_17$1)) : !fault.value ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_24$1, _toDisplayString$1(syncing.value ? "读取中…" : term.value || state.value ? "没有匹配的项目" : !__props.summary.complete ? "等待发现缺失项…" : __props.summary.error ? "暂无可展示的结果" : "本次扫描未发现缺失项"), 1)) : _createCommentVNode$1("", true),
          result.value && result.value.matched > 0 ? (_openBlock$1(), _createElementBlock$1("footer", _hoisted_25$1, [
            _createElementVNode$1("span", null, "共 " + _toDisplayString$1(result.value.matched) + " 项", 1),
            _createElementVNode$1("div", null, [
              _createElementVNode$1("button", {
                type: "button",
                class: "esf-btn",
                disabled: syncing.value || result.value.page <= 1,
                onClick: _cache[7] || (_cache[7] = ($event) => page.value = result.value.page - 1)
              }, "上一页", 8, _hoisted_26$1),
              _createTextVNode$1(" " + _toDisplayString$1(result.value.page) + " / " + _toDisplayString$1(result.value.pages) + " ", 1),
              _createElementVNode$1("button", {
                type: "button",
                class: "esf-btn",
                disabled: syncing.value || result.value.page >= result.value.pages,
                onClick: _cache[8] || (_cache[8] = ($event) => page.value = result.value.page + 1)
              }, "下一页", 8, _hoisted_27$1)
            ])
          ])) : _createCommentVNode$1("", true)
        ], 64))
      ]);
    };
  }
});

const Results = /* @__PURE__ */ _export_sfc(_sfc_main$1, [["__scopeId", "data-v-e7c1bce7"]]);

const {defineComponent:_defineComponent} = await importShared('vue');

const {createVNode:_createVNode,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,unref:_unref,normalizeClass:_normalizeClass,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,createTextVNode:_createTextVNode,renderSlot:_renderSlot,Fragment:_Fragment,vShow:_vShow,withDirectives:_withDirectives,vModelText:_vModelText,renderList:_renderList} = await importShared('vue');

const _hoisted_1 = { class: "esf-row esf-head" };
const _hoisted_2 = { class: "esf-logo" };
const _hoisted_3 = { class: "esf-title" };
const _hoisted_4 = ["disabled"];
const _hoisted_5 = ["aria-label"];
const _hoisted_6 = {
  key: 0,
  role: "alert",
  class: "esf-alert"
};
const _hoisted_7 = {
  key: 0,
  class: "esf-now"
};
const _hoisted_8 = {
  class: "esf-pages esf-row",
  "aria-label": "补刮面板"
};
const _hoisted_9 = { class: "esf-tabs" };
const _hoisted_10 = ["aria-pressed"];
const _hoisted_11 = ["aria-pressed"];
const _hoisted_12 = { key: 0 };
const _hoisted_13 = {
  key: 0,
  class: "esf-start"
};
const _hoisted_14 = ["disabled"];
const _hoisted_15 = {
  key: 0,
  class: "esf-now",
  role: "status"
};
const _hoisted_16 = { key: 0 };
const _hoisted_17 = { class: "esf-grid" };
const _hoisted_18 = { class: "esf-box" };
const _hoisted_19 = { class: "esf-row esf-heading" };
const _hoisted_20 = { class: "esf-box" };
const _hoisted_21 = { class: "esf-row esf-heading" };
const _hoisted_22 = { class: "esf-tag" };
const _hoisted_23 = { class: "esf-facts" };
const _hoisted_24 = { class: "esf-queue" };
const _hoisted_25 = { class: "esf-row" };
const _hoisted_26 = {
  key: 0,
  class: "esf-next"
};
const _hoisted_27 = { class: "esf-box esf-log" };
const _hoisted_28 = { class: "esf-row esf-heading" };
const _hoisted_29 = { class: "esf-search" };
const _hoisted_30 = { class: "esf-row esf-filters" };
const _hoisted_31 = ["aria-pressed", "onClick"];
const _hoisted_32 = {
  key: 0,
  class: "esf-entries",
  tabindex: "0",
  "aria-label": "最近 120 条插件日志，最新在前"
};
const _hoisted_33 = ["title"];
const _hoisted_34 = {
  key: 1,
  class: "esf-empty"
};
const _hoisted_35 = {
  key: 3,
  class: "esf-empty"
};
const {computed,ref,watch} = await importShared('vue');
const _sfc_main = /* @__PURE__ */ _defineComponent({
  __name: "Shell",
  props: {
    api: {},
    settings: { type: Boolean },
    showSwitch: { type: Boolean }
  },
  emits: ["switch", "close"],
  setup(__props) {
    const props = __props;
    const { state: s, running, loading, fault, refresh } = useStatus(props.api, !props.settings);
    const filter = ref("全部");
    const query = ref("");
    const starting = ref(false);
    const notice = ref("");
    const body = ref();
    const showResults = ref(false);
    const pendingScan = ref("");
    const busy = computed(() => starting.value || running.value || !!fault.value);
    function selectPage(results) {
      showResults.value = results;
      notice.value = "";
      if (body.value) body.value.scrollTop = 0;
    }
    watch([pendingScan, () => s.value?.results], ([id, summary]) => {
      if (id && summary?.scan_id === id && summary.complete) {
        pendingScan.value = "";
        selectPage(true);
      }
    });
    const scope = { episode: "仅单集补图", images: "仅图片", all: "图片与 NFO" };
    const health = computed(() => fault.value ? "连接失败" : !s.value ? "连接中" : !s.value.enabled ? s.value.error ? "配置异常" : "未启用" : running.value ? "运行中" : s.value.queued ? "等待复查" : "待机中");
    const logs = computed(() => {
      const term = query.value.trim().toLowerCase();
      return (s.value?.logs || []).map((row) => row.kind === "预览" ? { ...row, kind: "可补" } : row).filter((row) => {
        if (filter.value === "需关注" ? ["success", "info"].includes(row.level) : filter.value !== "全部" && filter.value !== row.kind) return false;
        return !term || (row.kind + " " + row.message).toLowerCase().includes(term);
      }).reverse();
    });
    function scan() {
      if (s.value?.results?.ready && !window.confirm("重新扫描将替换当前清单和勾选记录。扫描只检查，不写入媒体文件。继续吗？")) return;
      void start();
    }
    async function start(fill) {
      if (busy.value || !s.value?.enabled) return;
      starting.value = true;
      notice.value = "";
      try {
        const result = unwrap(
          await props.api.post(root + (fill ? "/fill" : "/scan"), fill || {})
        );
        if (!result?.success) notice.value = result?.message || "任务未启动，请刷新状态。";
        else if (!fill) {
          pendingScan.value = result.scan_id || "";
          selectPage(false);
        }
      } catch {
        notice.value = "未收到任务响应，请先刷新查看运行状态。";
      } finally {
        if (body.value) body.value.scrollTop = 0;
        await refresh();
        starting.value = false;
      }
    }
    return (_ctx, _cache) => {
      return _openBlock(), _createElementBlock("section", {
        class: _normalizeClass(["esf", { "esf-config": __props.settings }]),
        "aria-label": "TMDB 智能补刮"
      }, [
        _createElementVNode("header", _hoisted_1, [
          _createElementVNode("div", _hoisted_2, [
            _createVNode(_sfc_main$2, { name: "mark" })
          ]),
          _createElementVNode("div", _hoisted_3, [
            _cache[9] || (_cache[9] = _createElementVNode("h2", null, "TMDB 智能补刮", -1)),
            _createElementVNode("span", null, _toDisplayString(__props.settings ? "插件配置" : "运行面板") + _toDisplayString(_unref(s) ? " · v" + _unref(s).version : ""), 1)
          ]),
          _createElementVNode("span", {
            class: _normalizeClass(["esf-life", { online: _unref(s)?.enabled && !_unref(fault) }]),
            role: "status"
          }, _toDisplayString(health.value), 3),
          _createElementVNode("button", {
            type: "button",
            class: "esf-btn icon",
            "aria-label": "刷新状态",
            title: "刷新状态",
            onClick: _cache[0] || (_cache[0] = //@ts-ignore
            (...args) => _unref(refresh) && _unref(refresh)(...args)),
            disabled: _unref(loading)
          }, [
            _createVNode(_sfc_main$2, {
              name: "refresh",
              class: _normalizeClass({ "esf-spin": _unref(loading) })
            }, null, 8, ["class"])
          ], 8, _hoisted_4),
          __props.showSwitch !== false ? (_openBlock(), _createElementBlock("button", {
            key: 0,
            type: "button",
            class: "esf-btn",
            "aria-label": __props.settings ? "运行面板" : "插件配置",
            onClick: _cache[1] || (_cache[1] = ($event) => _ctx.$emit("switch"))
          }, [
            _createVNode(_sfc_main$2, {
              name: __props.settings ? "panel" : "settings"
            }, null, 8, ["name"]),
            _createElementVNode("span", null, _toDisplayString(__props.settings ? "运行面板" : "配置"), 1)
          ], 8, _hoisted_5)) : _createCommentVNode("", true),
          _createElementVNode("button", {
            type: "button",
            class: "esf-btn icon",
            "aria-label": "关闭",
            onClick: _cache[2] || (_cache[2] = ($event) => _ctx.$emit("close"))
          }, [
            _createVNode(_sfc_main$2, { name: "close" })
          ])
        ]),
        _createElementVNode("div", {
          ref_key: "body",
          ref: body,
          class: "esf-body"
        }, [
          _unref(fault) || notice.value || __props.settings && _unref(s)?.error ? (_openBlock(), _createElementBlock("div", _hoisted_6, [
            _createTextVNode(_toDisplayString(_unref(fault) || notice.value || _unref(s)?.error) + " ", 1),
            notice.value && !_unref(fault) ? (_openBlock(), _createElementBlock("button", {
              key: 0,
              type: "button",
              class: "esf-btn icon",
              "aria-label": "关闭提醒",
              onClick: _cache[3] || (_cache[3] = ($event) => notice.value = "")
            }, [
              _createVNode(_sfc_main$2, { name: "close" })
            ])) : _createCommentVNode("", true)
          ])) : _createCommentVNode("", true),
          __props.settings ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
            _unref(s)?.batch && _unref(running) ? (_openBlock(), _createElementBlock("div", _hoisted_7, _toDisplayString(_unref(s).batch.source) + " · " + _toDisplayString(_unref(s).batch.action) + "　" + _toDisplayString(_unref(s).batch.current) + "（" + _toDisplayString(_unref(s).batch.processed) + "/" + _toDisplayString(_unref(s).batch.total) + "）", 1)) : _createCommentVNode("", true),
            _renderSlot(_ctx.$slots, "default")
          ], 64)) : _unref(s) ? (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
            _createElementVNode("nav", _hoisted_8, [
              _createElementVNode("div", _hoisted_9, [
                _createElementVNode("button", {
                  type: "button",
                  "aria-pressed": !showResults.value,
                  onClick: _cache[4] || (_cache[4] = ($event) => selectPage(false))
                }, "运行概览", 8, _hoisted_10),
                _createElementVNode("button", {
                  type: "button",
                  "aria-pressed": showResults.value,
                  onClick: _cache[5] || (_cache[5] = ($event) => selectPage(true))
                }, [
                  _cache[10] || (_cache[10] = _createTextVNode(" 扫描结果 ", -1)),
                  _unref(s).results ? (_openBlock(), _createElementBlock("b", _hoisted_12, _toDisplayString(_unref(s).results.ready), 1)) : _createCommentVNode("", true)
                ], 8, _hoisted_11)
              ]),
              _unref(s).enabled && (!showResults.value || _unref(s).results) ? (_openBlock(), _createElementBlock("div", _hoisted_13, [
                _cache[11] || (_cache[11] = _createElementVNode("small", null, "扫描只检查，不写文件", -1)),
                _createElementVNode("button", {
                  type: "button",
                  class: "esf-btn primary",
                  disabled: busy.value,
                  onClick: scan
                }, [
                  _createVNode(_sfc_main$2, { name: "search" }),
                  _createTextVNode(_toDisplayString(_unref(running) || starting.value ? "任务进行中" : _unref(s).results ? "重新扫描" : "开始扫描"), 1)
                ], 8, _hoisted_14)
              ])) : _createCommentVNode("", true)
            ]),
            _withDirectives(_createElementVNode("div", null, [
              _unref(running) && _unref(s).batch ? (_openBlock(), _createElementBlock("div", _hoisted_15, [
                _createElementVNode("span", null, _toDisplayString(_unref(s).batch.source) + " · " + _toDisplayString(_unref(s).batch.action) + "　" + _toDisplayString(_unref(s).batch.current), 1),
                _createElementVNode("b", null, _toDisplayString(_unref(s).batch.processed) + " / " + _toDisplayString(_unref(s).batch.total), 1)
              ])) : _unref(s).batch?.source === "按结果补刮" && _unref(s).results ? (_openBlock(), _createElementBlock("div", {
                key: 1,
                class: _normalizeClass(_unref(s).batch.error ? "esf-alert" : "esf-now"),
                role: "status"
              }, [
                _createTextVNode(_toDisplayString(_unref(s).batch.error || "本次补刮完成") + " · 已补 " + _toDisplayString(_unref(s).batch.counts.saved || 0) + " 项 ", 1),
                _unref(s).batch.notified || _unref(s).batch.pending ? (_openBlock(), _createElementBlock("span", _hoisted_16, "Jellyfin 已受理 " + _toDisplayString(_unref(s).batch.notified) + "，待重试 " + _toDisplayString(_unref(s).batch.pending), 1)) : _createCommentVNode("", true)
              ], 2)) : _createCommentVNode("", true),
              _createVNode(Results, {
                api: __props.api,
                active: showResults.value,
                enabled: _unref(s).enabled,
                busy: busy.value,
                summary: _unref(s).results,
                onScan: scan,
                onFill: start
              }, null, 8, ["api", "active", "enabled", "busy", "summary"])
            ], 512), [
              [_vShow, showResults.value]
            ]),
            _withDirectives(_createElementVNode("div", null, [
              _createElementVNode("div", _hoisted_17, [
                _createElementVNode("section", _hoisted_18, [
                  _createElementVNode("div", _hoisted_19, [
                    _createElementVNode("h3", null, [
                      _createVNode(_sfc_main$2, { name: "pulse" }),
                      _cache[12] || (_cache[12] = _createTextVNode("任务进度", -1))
                    ]),
                    _unref(s).enabled && _unref(s).results ? (_openBlock(), _createElementBlock("button", {
                      key: 0,
                      type: "button",
                      class: "esf-btn",
                      onClick: _cache[6] || (_cache[6] = ($event) => selectPage(true))
                    }, "查看结果 · " + _toDisplayString(_unref(s).results.ready) + " 项可补", 1)) : !_unref(s).enabled && __props.showSwitch !== false ? (_openBlock(), _createElementBlock("button", {
                      key: 1,
                      type: "button",
                      class: "esf-btn primary",
                      onClick: _cache[7] || (_cache[7] = ($event) => _ctx.$emit("switch"))
                    }, "打开配置")) : _createCommentVNode("", true)
                  ]),
                  _createVNode(_sfc_main$3, { state: _unref(s) }, null, 8, ["state"])
                ]),
                _createElementVNode("section", _hoisted_20, [
                  _createElementVNode("div", _hoisted_21, [
                    _createElementVNode("h3", null, [
                      _createVNode(_sfc_main$2, { name: "monitor" }),
                      _cache[13] || (_cache[13] = _createTextVNode("监控与队列", -1))
                    ]),
                    _createElementVNode("span", _hoisted_22, _toDisplayString(!_unref(s).enabled ? "未启用" : _unref(s).preview ? "自动补刮已关" : "自动补刮已开"), 1)
                  ]),
                  _createElementVNode("dl", _hoisted_23, [
                    _createElementVNode("div", null, [
                      _cache[14] || (_cache[14] = _createElementVNode("dt", null, "目录监控", -1)),
                      _createElementVNode("dd", {
                        class: _normalizeClass({ warn: /失败|不可用|缺少/.test(_unref(s).watcher) })
                      }, _toDisplayString(_unref(s).watcher), 3)
                    ]),
                    _createElementVNode("div", null, [
                      _cache[15] || (_cache[15] = _createElementVNode("dt", null, "补刮范围", -1)),
                      _createElementVNode("dd", null, _toDisplayString(scope[_unref(s).scope] || "—") + _toDisplayString(_unref(s).roots ? " · " + _unref(s).roots + " 个目标" : ""), 1)
                    ]),
                    _createElementVNode("div", null, [
                      _cache[16] || (_cache[16] = _createElementVNode("dt", null, "MP 事件", -1)),
                      _createElementVNode("dd", null, _toDisplayString(_unref(s).auto ? "已开启" : "关闭") + _toDisplayString(_unref(s).delay ? " · 等待 " + _unref(s).delay + " 秒" : ""), 1)
                    ]),
                    _createElementVNode("div", null, [
                      _cache[17] || (_cache[17] = _createElementVNode("dt", null, "定时检查", -1)),
                      _createElementVNode("dd", null, _toDisplayString(_unref(s).hours ? "每 " + _unref(s).hours + " 小时" : "—"), 1)
                    ]),
                    _createElementVNode("div", null, [
                      _cache[18] || (_cache[18] = _createElementVNode("dt", null, "Jellyfin", -1)),
                      _createElementVNode("dd", null, _toDisplayString(_unref(s).server || "未配置"), 1)
                    ])
                  ]),
                  _createElementVNode("div", _hoisted_24, [
                    _createElementVNode("div", _hoisted_25, [
                      _createElementVNode("b", null, "待复查 " + _toDisplayString(_unref(s).queued), 1),
                      _createElementVNode("span", null, "其中重试 " + _toDisplayString(_unref(s).retries), 1)
                    ]),
                    _unref(s).next ? (_openBlock(), _createElementBlock("div", _hoisted_26, _toDisplayString(_unref(s).wait ? _unref(duration)(_unref(s).wait) + "后到期" : "已到期，等待调度") + " · " + _toDisplayString(_unref(s).next), 1)) : _createCommentVNode("", true)
                  ])
                ])
              ]),
              _createElementVNode("section", _hoisted_27, [
                _createElementVNode("div", _hoisted_28, [
                  _createElementVNode("h3", null, [
                    _createVNode(_sfc_main$2, { name: "log" }),
                    _cache[19] || (_cache[19] = _createTextVNode("运行日志 ", -1)),
                    _createElementVNode("small", null, _toDisplayString(logs.value.length), 1)
                  ]),
                  _createElementVNode("label", _hoisted_29, [
                    _createVNode(_sfc_main$2, { name: "search" }),
                    _withDirectives(_createElementVNode("input", {
                      type: "search",
                      "aria-label": "搜索日志",
                      placeholder: "搜索片名或日志",
                      "onUpdate:modelValue": _cache[8] || (_cache[8] = ($event) => query.value = $event)
                    }, null, 512), [
                      [_vModelText, query.value]
                    ])
                  ])
                ]),
                _createElementVNode("div", _hoisted_30, [
                  _createElementVNode("div", null, [
                    (_openBlock(), _createElementBlock(_Fragment, null, _renderList(["全部", "已补", "可补", "需关注", "Jellyfin"], (tab) => {
                      return _createElementVNode("button", {
                        type: "button",
                        key: tab,
                        "aria-pressed": filter.value === tab,
                        onClick: ($event) => filter.value = tab
                      }, _toDisplayString(tab), 9, _hoisted_31);
                    }), 64))
                  ]),
                  _createElementVNode("span", null, _toDisplayString(_unref(fault) ? "上次同步" : "更新于") + " " + _toDisplayString(_unref(stamp)(_unref(s).time)), 1)
                ]),
                logs.value.length ? (_openBlock(), _createElementBlock("ol", _hoisted_32, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(logs.value, (row) => {
                    return _openBlock(), _createElementBlock("li", {
                      key: row.id
                    }, [
                      _createElementVNode("time", {
                        title: _unref(stamp)(row.at, true)
                      }, _toDisplayString(_unref(stamp)(row.at, true).slice(0, 5) === _unref(stamp)(_unref(s).time, true).slice(0, 5) ? _unref(stamp)(row.at) : _unref(stamp)(row.at, true)), 9, _hoisted_33),
                      _createElementVNode("span", {
                        class: _normalizeClass(["esf-kind", row.level])
                      }, _toDisplayString(row.kind), 3),
                      _createElementVNode("span", null, _toDisplayString(row.message), 1)
                    ]);
                  }), 128))
                ])) : (_openBlock(), _createElementBlock("div", _hoisted_34, _toDisplayString(_unref(s).logs.length ? "没有匹配的运行记录" : "暂无运行记录"), 1))
              ])
            ], 512), [
              [_vShow, !showResults.value]
            ])
          ], 64)) : !_unref(fault) ? (_openBlock(), _createElementBlock("p", _hoisted_35, "正在读取运行状态…")) : _createCommentVNode("", true)
        ], 512)
      ], 2);
    };
  }
});

export { _sfc_main as _, _export_sfc as a };
