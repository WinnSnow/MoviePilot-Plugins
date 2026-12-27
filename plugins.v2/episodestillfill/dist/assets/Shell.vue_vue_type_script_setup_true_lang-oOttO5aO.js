import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { u as useStatus, _ as _sfc_main$1, a as _sfc_main$2, d as duration, s as stamp, b as unwrap, r as root } from './panel-C7HuKUyk.js';

const {defineComponent:_defineComponent} = await importShared('vue');

const {createVNode:_createVNode,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,unref:_unref,normalizeClass:_normalizeClass,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,createTextVNode:_createTextVNode,renderSlot:_renderSlot,Fragment:_Fragment,vModelText:_vModelText,withDirectives:_withDirectives,renderList:_renderList} = await importShared('vue');

const _hoisted_1 = { class: "esf-row esf-head" };
const _hoisted_2 = { class: "esf-logo" };
const _hoisted_3 = { class: "esf-title" };
const _hoisted_4 = ["disabled"];
const _hoisted_5 = ["aria-label"];
const _hoisted_6 = { class: "esf-body" };
const _hoisted_7 = {
  key: 0,
  role: "alert",
  class: "esf-alert"
};
const _hoisted_8 = {
  key: 0,
  class: "esf-now"
};
const _hoisted_9 = { class: "esf-grid" };
const _hoisted_10 = { class: "esf-box" };
const _hoisted_11 = { class: "esf-row esf-heading" };
const _hoisted_12 = ["disabled"];
const _hoisted_13 = { class: "esf-box" };
const _hoisted_14 = { class: "esf-row esf-heading" };
const _hoisted_15 = { class: "esf-tag" };
const _hoisted_16 = { class: "esf-facts" };
const _hoisted_17 = { class: "esf-queue" };
const _hoisted_18 = { class: "esf-row" };
const _hoisted_19 = {
  key: 0,
  class: "esf-next"
};
const _hoisted_20 = { class: "esf-box esf-log" };
const _hoisted_21 = { class: "esf-row esf-heading" };
const _hoisted_22 = { class: "esf-search" };
const _hoisted_23 = { class: "esf-row esf-filters" };
const _hoisted_24 = ["aria-pressed", "onClick"];
const _hoisted_25 = {
  key: 0,
  class: "esf-entries",
  tabindex: "0",
  "aria-label": "最近 120 条插件日志，最新在前"
};
const _hoisted_26 = ["title"];
const _hoisted_27 = {
  key: 1,
  class: "esf-empty"
};
const _hoisted_28 = {
  key: 3,
  class: "esf-empty"
};
const {computed,ref} = await importShared('vue');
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
    const scope = { episode: "仅单集补图", images: "仅图片", all: "图片与 NFO" };
    const health = computed(() => fault.value ? "连接失败" : !s.value ? "连接中" : !s.value.enabled ? s.value.error ? "配置异常" : "未启用" : running.value ? "运行中" : s.value.queued ? "等待复查" : "待机中");
    const logs = computed(() => {
      const term = query.value.trim().toLowerCase();
      return (s.value?.logs || []).filter((row) => {
        if (filter.value === "需关注" ? ["success", "info"].includes(row.level) : filter.value !== "全部" && filter.value !== row.kind) return false;
        return !term || (row.kind + " " + row.message).toLowerCase().includes(term);
      }).reverse();
    });
    async function scan() {
      if (starting.value || running.value || !s.value?.enabled || fault.value) return;
      const preview = s.value.preview;
      if (!preview && !window.confirm("按已保存的配置检查全部目标，只写入缺失文件。确认开始补漏？")) return;
      starting.value = true;
      notice.value = "";
      try {
        const result = unwrap(await props.api.post(root + "/scan", { preview }));
        if (!result?.success) notice.value = result?.message || "任务未启动，请刷新状态。";
      } catch {
        notice.value = "未收到任务响应，请先刷新查看运行状态。";
      } finally {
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
            _createVNode(_sfc_main$1, { name: "mark" })
          ]),
          _createElementVNode("div", _hoisted_3, [
            _cache[6] || (_cache[6] = _createElementVNode("h2", null, "TMDB 智能补刮", -1)),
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
            _createVNode(_sfc_main$1, {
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
            _createVNode(_sfc_main$1, {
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
            _createVNode(_sfc_main$1, { name: "close" })
          ])
        ]),
        _createElementVNode("div", _hoisted_6, [
          _unref(fault) || notice.value || __props.settings && _unref(s)?.error ? (_openBlock(), _createElementBlock("div", _hoisted_7, [
            _createTextVNode(_toDisplayString(_unref(fault) || notice.value || _unref(s)?.error) + " ", 1),
            notice.value && !_unref(fault) ? (_openBlock(), _createElementBlock("button", {
              key: 0,
              type: "button",
              class: "esf-btn icon",
              "aria-label": "关闭提醒",
              onClick: _cache[3] || (_cache[3] = ($event) => notice.value = "")
            }, [
              _createVNode(_sfc_main$1, { name: "close" })
            ])) : _createCommentVNode("", true)
          ])) : _createCommentVNode("", true),
          __props.settings ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
            _unref(s)?.batch && _unref(running) ? (_openBlock(), _createElementBlock("div", _hoisted_8, _toDisplayString(_unref(s).batch.source) + " · " + _toDisplayString(_unref(s).batch.action) + "　" + _toDisplayString(_unref(s).batch.current) + "（" + _toDisplayString(_unref(s).batch.processed) + "/" + _toDisplayString(_unref(s).batch.total) + "）", 1)) : _createCommentVNode("", true),
            _renderSlot(_ctx.$slots, "default")
          ], 64)) : _unref(s) ? (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
            _createElementVNode("div", _hoisted_9, [
              _createElementVNode("section", _hoisted_10, [
                _createElementVNode("div", _hoisted_11, [
                  _createElementVNode("h3", null, [
                    _createVNode(_sfc_main$1, { name: "pulse" }),
                    _cache[7] || (_cache[7] = _createTextVNode("刮削进度", -1))
                  ]),
                  _unref(s).enabled ? (_openBlock(), _createElementBlock("button", {
                    key: 0,
                    type: "button",
                    class: "esf-btn primary",
                    disabled: starting.value || _unref(running) || !!_unref(fault),
                    onClick: scan
                  }, [
                    _createVNode(_sfc_main$1, { name: "play" }),
                    _createTextVNode(_toDisplayString(_unref(running) || starting.value ? "任务进行中" : _unref(s).preview ? "立即预览" : "立即补漏"), 1)
                  ], 8, _hoisted_12)) : __props.showSwitch !== false ? (_openBlock(), _createElementBlock("button", {
                    key: 1,
                    type: "button",
                    class: "esf-btn primary",
                    onClick: _cache[4] || (_cache[4] = ($event) => _ctx.$emit("switch"))
                  }, "打开配置")) : _createCommentVNode("", true)
                ]),
                _createVNode(_sfc_main$2, { state: _unref(s) }, null, 8, ["state"])
              ]),
              _createElementVNode("section", _hoisted_13, [
                _createElementVNode("div", _hoisted_14, [
                  _createElementVNode("h3", null, [
                    _createVNode(_sfc_main$1, { name: "monitor" }),
                    _cache[8] || (_cache[8] = _createTextVNode("监控与队列", -1))
                  ]),
                  _createElementVNode("span", _hoisted_15, _toDisplayString(!_unref(s).enabled ? "未启用" : _unref(s).preview ? "仅预览" : "仅补缺失"), 1)
                ]),
                _createElementVNode("dl", _hoisted_16, [
                  _createElementVNode("div", null, [
                    _cache[9] || (_cache[9] = _createElementVNode("dt", null, "目录监控", -1)),
                    _createElementVNode("dd", {
                      class: _normalizeClass({ warn: /失败|不可用|缺少/.test(_unref(s).watcher) })
                    }, _toDisplayString(_unref(s).watcher), 3)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[10] || (_cache[10] = _createElementVNode("dt", null, "补刮范围", -1)),
                    _createElementVNode("dd", null, _toDisplayString(scope[_unref(s).scope] || "—") + _toDisplayString(_unref(s).roots ? " · " + _unref(s).roots + " 个目标" : ""), 1)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[11] || (_cache[11] = _createElementVNode("dt", null, "MP 事件", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(s).auto ? "已开启" : "关闭") + _toDisplayString(_unref(s).delay ? " · 等待 " + _unref(s).delay + " 秒" : ""), 1)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[12] || (_cache[12] = _createElementVNode("dt", null, "目录补漏", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(s).hours ? "每 " + _unref(s).hours + " 小时" : "—"), 1)
                  ]),
                  _createElementVNode("div", null, [
                    _cache[13] || (_cache[13] = _createElementVNode("dt", null, "Jellyfin", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(s).server || "未配置"), 1)
                  ])
                ]),
                _createElementVNode("div", _hoisted_17, [
                  _createElementVNode("div", _hoisted_18, [
                    _createElementVNode("b", null, "待复查 " + _toDisplayString(_unref(s).queued), 1),
                    _createElementVNode("span", null, "其中重试 " + _toDisplayString(_unref(s).retries), 1)
                  ]),
                  _unref(s).next ? (_openBlock(), _createElementBlock("div", _hoisted_19, _toDisplayString(_unref(s).wait ? _unref(duration)(_unref(s).wait) + "后到期" : "已到期，等待调度") + " · " + _toDisplayString(_unref(s).next), 1)) : _createCommentVNode("", true)
                ])
              ])
            ]),
            _createElementVNode("section", _hoisted_20, [
              _createElementVNode("div", _hoisted_21, [
                _createElementVNode("h3", null, [
                  _createVNode(_sfc_main$1, { name: "log" }),
                  _cache[14] || (_cache[14] = _createTextVNode("运行日志 ", -1)),
                  _createElementVNode("small", null, _toDisplayString(logs.value.length), 1)
                ]),
                _createElementVNode("label", _hoisted_22, [
                  _createVNode(_sfc_main$1, { name: "search" }),
                  _withDirectives(_createElementVNode("input", {
                    type: "search",
                    "aria-label": "搜索日志",
                    placeholder: "搜索片名或日志",
                    "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => query.value = $event)
                  }, null, 512), [
                    [_vModelText, query.value]
                  ])
                ])
              ]),
              _createElementVNode("div", _hoisted_23, [
                _createElementVNode("div", null, [
                  (_openBlock(), _createElementBlock(_Fragment, null, _renderList(["全部", "已补", "预览", "需关注", "Jellyfin"], (tab) => {
                    return _createElementVNode("button", {
                      type: "button",
                      key: tab,
                      "aria-pressed": filter.value === tab,
                      onClick: ($event) => filter.value = tab
                    }, _toDisplayString(tab), 9, _hoisted_24);
                  }), 64))
                ]),
                _createElementVNode("span", null, _toDisplayString(_unref(fault) ? "上次同步" : "更新于") + " " + _toDisplayString(_unref(stamp)(_unref(s).time)), 1)
              ]),
              logs.value.length ? (_openBlock(), _createElementBlock("ol", _hoisted_25, [
                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(logs.value, (row) => {
                  return _openBlock(), _createElementBlock("li", {
                    key: row.id
                  }, [
                    _createElementVNode("time", {
                      title: _unref(stamp)(row.at, true)
                    }, _toDisplayString(_unref(stamp)(row.at, true).slice(0, 5) === _unref(stamp)(_unref(s).time, true).slice(0, 5) ? _unref(stamp)(row.at) : _unref(stamp)(row.at, true)), 9, _hoisted_26),
                    _createElementVNode("span", {
                      class: _normalizeClass(["esf-kind", row.level])
                    }, _toDisplayString(row.kind), 3),
                    _createElementVNode("span", null, _toDisplayString(row.message), 1)
                  ]);
                }), 128))
              ])) : (_openBlock(), _createElementBlock("div", _hoisted_27, _toDisplayString(_unref(s).logs.length ? "没有匹配的运行记录" : "暂无运行记录"), 1))
            ])
          ], 64)) : !_unref(fault) ? (_openBlock(), _createElementBlock("p", _hoisted_28, "正在读取运行状态…")) : _createCommentVNode("", true)
        ])
      ], 2);
    };
  }
});

export { _sfc_main as _ };
