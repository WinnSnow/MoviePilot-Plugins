import { importShared } from './__federation_fn_import-JrT3xvdd.js';

const WeComIPGuard = {"version":"2.0.3"};

const v3 = true;
const version = WeComIPGuard.version ;
const codeCommand = "「/验证码 6位验证码」或「/wxcode 6位验证码」" ;
const statusCommand = "/状态 或 /wxstatus" ;

const numeric = [
  ["ip_minutes", "公网 IP 检测", "分钟", 1, 1440],
  ["keepalive_minutes", "Cookie 保活", "分钟", 1, 1440],
  ["cc_minutes", "CookieCloud 同步", "分钟", 1, 1440],
  ["integrity_minutes", "白名单完整性检查", "分钟", 1, 1440],
  ["remind_minutes", "持续失效提醒", "分钟", 1, 10080],
  ["poll_seconds", "扫码轮询", "秒", 1, 15],
  ["scan_seconds", "单轮扫码时长", "秒", 30, 300],
  ["qr_retries", "二维码自动重推", "次", 0, 5],
  ["timeout", "HTTP 超时", "秒", 2, 60],
  ["retries", "网络重试", "次", 0, 5],
  ["history_limit", "运行记录上限", "条", 10, 1e3]
];
const tabs = ["运行概览", "登录管理", "应用管理", "CookieCloud", "通知设置", "运行记录", "高级设置"];
const root = "plugin/WeComIPGuard";
const unwrap = (data) => data && "data" in data && !("success" in data) ? data.data : data;
const unique = (text) => [...new Set(text.split(/[\s,，;；]+/).filter(Boolean))];
function stamp(at, full = false) {
  if (!at) return "—";
  const date = new Date(at * 1e3);
  const pad = (n) => String(n).padStart(2, "0");
  return (full ? pad(date.getMonth() + 1) + "-" + pad(date.getDate()) + " " : "") + [date.getHours(), date.getMinutes(), date.getSeconds()].map(pad).join(":");
}
function addresses(values) {
  if (values == null) return "尚未读取";
  return values.length ? values.join(" · ") : "空列表";
}

const {defineComponent:_defineComponent$5} = await importShared('vue');

const {toDisplayString:_toDisplayString$4,createElementVNode:_createElementVNode$5,unref:_unref$3,createTextVNode:_createTextVNode$4,normalizeClass:_normalizeClass$3,openBlock:_openBlock$5,createElementBlock:_createElementBlock$5,createCommentVNode:_createCommentVNode$4,Fragment:_Fragment$3} = await importShared('vue');

const _hoisted_1$5 = { class: "wg-row" };
const _hoisted_2$5 = {
  key: 0,
  class: "wg-hint"
};
const _hoisted_3$4 = { key: 1 };
const _hoisted_4$3 = {
  key: 2,
  class: "wg-hint"
};
const _hoisted_5$3 = { class: "wg-hint" };
const _hoisted_6$3 = { key: 0 };
const _hoisted_7$3 = { key: 1 };
const {computed: computed$2} = await importShared('vue');
const _sfc_main$5 = /* @__PURE__ */ _defineComponent$5({
  __name: "CloudStatus",
  props: {
    status: {}
  },
  setup(__props) {
    const props = __props;
    const local = computed$2(() => props.status?.login?.valid && props.status?.health?.keepalive === "正常");
    const standby = computed$2(() => !v3);
    return (_ctx, _cache) => {
      return _openBlock$5(), _createElementBlock$5(_Fragment$3, null, [
        __props.status?.login ? (_openBlock$5(), _createElementBlock$5(_Fragment$3, { key: 0 }, [
          _createElementVNode$5("div", _hoisted_1$5, [
            _createElementVNode$5("div", null, [
              _createElementVNode$5("b", null, "本地会话 · " + _toDisplayString$4(__props.status.cookie_source || "暂无来源"), 1),
              _createElementVNode$5("small", null, "最近保活 · " + _toDisplayString$4(_unref$3(stamp)(__props.status.times?.keepalive, true)), 1)
            ]),
            _createElementVNode$5("span", {
              class: _normalizeClass$3(["wg-badge", local.value ? "ok" : "wait"])
            }, [
              _cache[0] || (_cache[0] = _createElementVNode$5("i", null, null, -1)),
              _createTextVNode$4(_toDisplayString$4(local.value ? "有效" : __props.status.login.valid ? "待复核" : __props.status.login.label), 1)
            ], 2)
          ]),
          __props.status.health?.keepalive && !local.value ? (_openBlock$5(), _createElementBlock$5("p", _hoisted_2$5, "保活结果 · " + _toDisplayString$4(__props.status.health.keepalive), 1)) : _createCommentVNode$4("", true),
          __props.status.cloud_enabled ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_3$4, [
            _cache[1] || (_cache[1] = _createElementVNode$5("b", null, "云端会话", -1)),
            _createElementVNode$5("small", null, "上次云端核验 · " + _toDisplayString$4(_unref$3(stamp)(__props.status.times?.cloud, true)), 1)
          ])) : _createCommentVNode$4("", true),
          _createElementVNode$5("p", {
            class: _normalizeClass$3(["wg-note", { "wg-warn": !standby.value && __props.status.cloud_enabled && __props.status.health?.cloud && __props.status.health.cloud !== "正常" }])
          }, _toDisplayString$4(__props.status.health?.cloud_status || "待检查"), 3),
          __props.status.times?.cloud_test ? (_openBlock$5(), _createElementBlock$5("p", _hoisted_4$3, [
            _createTextVNode$4(" 上次连接测试 · " + _toDisplayString$4(_unref$3(stamp)(__props.status.times.cloud_test, true)), 1),
            _cache[2] || (_cache[2] = _createElementVNode$5("br", null, null, -1)),
            _createTextVNode$4(_toDisplayString$4(__props.status.health.cloud_test), 1)
          ])) : _createCommentVNode$4("", true)
        ], 64)) : _createCommentVNode$4("", true),
        _createElementVNode$5("div", _hoisted_5$3, [
          _unref$3(v3) ? (_openBlock$5(), _createElementBlock$5("p", _hoisted_6$3, "同步会单独核验云端的企微 Cookie，保留有效的本地登录。")) : (_openBlock$5(), _createElementBlock$5("p", _hoisted_7$3, "启动、定时检查和「立即同步」均优先核验本地会话。仅在本地会话缺失或确认失效时，才从云端恢复。")),
          _cache[3] || (_cache[3] = _createElementVNode$5("p", null, "连接测试会单独读取并解密云端数据，不校验登录。插件不会上传 Cookie。", -1))
        ])
      ], 64);
    };
  }
});

const {defineComponent:_defineComponent$4} = await importShared('vue');

const {createElementVNode:_createElementVNode$4,openBlock:_openBlock$4,createElementBlock:_createElementBlock$4} = await importShared('vue');

const _hoisted_1$4 = ["width", "height"];
const _hoisted_2$4 = ["d"];
const _sfc_main$4 = /* @__PURE__ */ _defineComponent$4({
  __name: "Icon",
  props: {
    name: {},
    size: {}
  },
  setup(__props) {
    const paths = {
      shield: "M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z M8.5 11.5l2.5 2.5 4.5-5",
      close: "M6 6l12 12M18 6 6 18",
      refresh: "M20 11a8 8 0 1 0-2.3 6.6M20 4v7h-7",
      sync: "M3 10a9 9 0 0 1 15-5l3 3m0-6v6h-6M21 14a9 9 0 0 1-15 5l-3-3m0 6v-6h6",
      qr: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h3v3h-3z M21 14v4m-3 3h3M14 21h1",
      check: "M5 12l4 4L19 6",
      view: "M2 12Q12 -3 22 12Q12 27 2 12Z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
      hidden: "M3 3l18 18M9 5q7-2 13 7l-3 4M5 8l-3 4q7 10 15 6",
      arrow: "M5 12h14M13 6l6 6-6 6",
      clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2",
      cloud: "M6 18h12a4 4 0 0 0 .5-8 6.5 6.5 0 0 0-13-1A4.5 4.5 0 0 0 6 18Z",
      send: "M21 3 3 10l8 3 3 8zM11 13 21 3",
      gear: "M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-4 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0"
    };
    return (_ctx, _cache) => {
      return _openBlock$4(), _createElementBlock$4("svg", {
        width: __props.size || 17,
        height: __props.size || 17,
        viewBox: "0 0 24 24",
        fill: "none",
        stroke: "currentColor",
        "stroke-width": "1.75",
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
        "aria-hidden": "true"
      }, [
        _createElementVNode$4("path", {
          d: paths[__props.name]
        }, null, 8, _hoisted_2$4)
      ], 8, _hoisted_1$4);
    };
  }
});

const {defineComponent:_defineComponent$3} = await importShared('vue');

const {createVNode:_createVNode$3,createTextVNode:_createTextVNode$3,openBlock:_openBlock$3,createElementBlock:_createElementBlock$3,createCommentVNode:_createCommentVNode$3,toDisplayString:_toDisplayString$3,unref:_unref$2,createElementVNode:_createElementVNode$3,normalizeClass:_normalizeClass$2} = await importShared('vue');

const _hoisted_1$3 = { class: "wg-row" };
const _hoisted_2$3 = {
  key: 0,
  class: "wg-line"
};
const _hoisted_3$3 = { key: 1 };
const _sfc_main$3 = /* @__PURE__ */ _defineComponent$3({
  __name: "IpActivity",
  props: {
    progress: {},
    result: {}
  },
  emits: ["logs"],
  setup(__props) {
    return (_ctx, _cache) => {
      return __props.progress || __props.result?.at ? (_openBlock$3(), _createElementBlock$3("div", {
        key: 0,
        role: "status",
        "aria-live": "polite",
        class: _normalizeClass$2(["wg-note wg-ip-activity", { "wg-warn": !__props.progress && __props.result?.level !== "info" }])
      }, [
        _createElementVNode$3("div", _hoisted_1$3, [
          __props.progress ? (_openBlock$3(), _createElementBlock$3("b", _hoisted_2$3, [
            _createVNode$3(_sfc_main$4, {
              name: "refresh",
              class: "wg-spin"
            }),
            _cache[1] || (_cache[1] = _createTextVNode$3("IP 任务执行中", -1))
          ])) : __props.result ? (_openBlock$3(), _createElementBlock$3("b", _hoisted_3$3, _toDisplayString$3(__props.result.kind) + " · " + _toDisplayString$3(_unref$2(stamp)(__props.result.at, true)), 1)) : _createCommentVNode$3("", true),
          _createElementVNode$3("button", {
            type: "button",
            class: "wg-link",
            onClick: _cache[0] || (_cache[0] = ($event) => _ctx.$emit("logs"))
          }, [
            _cache[2] || (_cache[2] = _createTextVNode$3("查看日志 ", -1)),
            _createVNode$3(_sfc_main$4, { name: "arrow" })
          ])
        ]),
        _createElementVNode$3("span", null, _toDisplayString$3(__props.progress || __props.result?.message), 1)
      ], 2)) : _createCommentVNode$3("", true);
    };
  }
});

const {useModel:_useModel,mergeModels:_mergeModels,defineComponent:_defineComponent$2} = await importShared('vue');

const {createElementVNode:_createElementVNode$2,openBlock:_openBlock$2,createElementBlock:_createElementBlock$2,createCommentVNode:_createCommentVNode$2,vModelText:_vModelText$2,withDirectives:_withDirectives$2,normalizeClass:_normalizeClass$1,createVNode:_createVNode$2,toDisplayString:_toDisplayString$2,createTextVNode:_createTextVNode$2,renderList:_renderList$2,Fragment:_Fragment$2} = await importShared('vue');

const _hoisted_1$2 = { class: "wg-panel" };
const _hoisted_2$2 = {
  key: 0,
  class: "wg-note wg-warn",
  role: "alert"
};
const _hoisted_3$2 = { class: "wg-field" };
const _hoisted_4$2 = { class: "wg-buttons" };
const _hoisted_5$2 = ["disabled"];
const _hoisted_6$2 = {
  key: 1,
  class: "wg-probes",
  role: "status"
};
const _hoisted_7$2 = { key: 0 };
const _hoisted_8$2 = ["aria-label"];
const _hoisted_9$2 = { key: 0 };
const {ref: ref$2,watch: watch$1} = await importShared('vue');
const _sfc_main$2 = /* @__PURE__ */ _defineComponent$2({
  __name: "IpSources",
  props: /* @__PURE__ */ _mergeModels({
    api: {},
    defaults: {},
    pending: { type: Boolean },
    timeout: {}
  }, {
    "modelValue": { required: true },
    "modelModifiers": {}
  }),
  emits: ["update:modelValue"],
  setup(__props) {
    const props = __props;
    const sources = _useModel(__props, "modelValue");
    const report = ref$2();
    const busy = ref$2(false);
    const reveal = ref$2(false);
    function clear() {
      report.value = void 0;
      reveal.value = false;
    }
    watch$1([sources, () => props.timeout], clear);
    async function test() {
      if (busy.value) return;
      clear();
      const draft = sources.value;
      const timeout = props.timeout;
      busy.value = true;
      let result;
      try {
        result = unwrap(await props.api.post(root + "/test_ip", { ip_sources: unique(draft), timeout }));
        if (typeof result?.success !== "boolean") throw Error();
      } catch {
        result = { success: false, message: "检测请求失败，请检查 MoviePilot 连接和管理员权限。" };
      } finally {
        busy.value = false;
      }
      if (sources.value === draft && props.timeout === timeout) report.value = result;
    }
    return (_ctx, _cache) => {
      return _openBlock$2(), _createElementBlock$2("section", _hoisted_1$2, [
        _cache[4] || (_cache[4] = _createElementVNode$2("h3", null, "公网 IPv4 查询源", -1)),
        __props.pending ? (_openBlock$2(), _createElementBlock$2("p", _hoisted_2$2, "国内默认源已生效，请重新保存配置以完成升级。")) : _createCommentVNode$2("", true),
        _cache[5] || (_cache[5] = _createElementVNode$2("p", { class: "wg-hint" }, "国内网站和企微都直连时，使用国内默认源。每行一个 HTTPS 地址，超过半数返回相同的公网 IPv4 才会采用。", -1)),
        _createElementVNode$2("label", _hoisted_3$2, [
          _withDirectives$2(_createElementVNode$2("textarea", {
            "onUpdate:modelValue": _cache[0] || (_cache[0] = ($event) => sources.value = $event),
            "aria-label": "公网 IP 查询源",
            rows: "3",
            spellcheck: "false"
          }, null, 512), [
            [_vModelText$2, sources.value]
          ])
        ]),
        _createElementVNode$2("div", _hoisted_4$2, [
          _createElementVNode$2("button", {
            type: "button",
            disabled: busy.value,
            onClick: test
          }, [
            _createVNode$2(_sfc_main$4, {
              name: "refresh",
              class: _normalizeClass$1({ "wg-spin": busy.value })
            }, null, 8, ["class"]),
            _createTextVNode$2(_toDisplayString$2(busy.value ? "检测中…" : "仅检测 IP"), 1)
          ], 8, _hoisted_5$2),
          __props.defaults?.length ? (_openBlock$2(), _createElementBlock$2("button", {
            key: 0,
            class: "wg-link",
            type: "button",
            onClick: _cache[1] || (_cache[1] = ($event) => sources.value = __props.defaults.join("\n"))
          }, "恢复国内默认源")) : _createCommentVNode$2("", true)
        ]),
        _cache[6] || (_cache[6] = _createElementVNode$2("p", { class: "wg-hint" }, "由 MoviePilot 服务器查询上方地址。检测不保存配置，也不修改企微白名单。", -1)),
        report.value ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_6$2, [
          _createElementVNode$2("div", {
            class: _normalizeClass$1(["wg-note", { "wg-warn": !report.value.success }])
          }, [
            _createElementVNode$2("span", null, [
              report.value.success ? (_openBlock$2(), _createElementBlock$2("b", _hoisted_7$2, [
                _createTextVNode$2("检测到 " + _toDisplayString$2(reveal.value ? report.value.ip : report.value.ip_masked), 1),
                _cache[3] || (_cache[3] = _createElementVNode$2("br", null, null, -1))
              ])) : _createCommentVNode$2("", true),
              _createTextVNode$2(" " + _toDisplayString$2(report.value.message), 1)
            ]),
            report.value.results?.some((row) => row.ip) ? (_openBlock$2(), _createElementBlock$2("button", {
              key: 0,
              type: "button",
              class: "wg-plain",
              "aria-label": reveal.value ? "隐藏检测 IP" : "显示检测 IP",
              onClick: _cache[2] || (_cache[2] = ($event) => reveal.value = !reveal.value)
            }, [
              _createVNode$2(_sfc_main$4, {
                name: reveal.value ? "hidden" : "view"
              }, null, 8, ["name"])
            ], 8, _hoisted_8$2)) : _createCommentVNode$2("", true)
          ], 2),
          (_openBlock$2(true), _createElementBlock$2(_Fragment$2, null, _renderList$2(report.value.results, (row, index) => {
            return _openBlock$2(), _createElementBlock$2("div", {
              key: index,
              class: "wg-row"
            }, [
              _createElementVNode$2("span", null, _toDisplayString$2(row.host), 1),
              _createElementVNode$2("span", {
                class: _normalizeClass$1(row.ip && row.ip === report.value.ip ? "ok" : "wait")
              }, [
                _createTextVNode$2(_toDisplayString$2(row.error || (reveal.value ? row.ip : row.ip_masked)) + " ", 1),
                row.ip && report.value.ip && row.ip !== report.value.ip ? (_openBlock$2(), _createElementBlock$2("small", _hoisted_9$2, "与多数结果不同")) : _createCommentVNode$2("", true)
              ], 2)
            ]);
          }), 128))
        ])) : _createCommentVNode$2("", true)
      ]);
    };
  }
});

const {defineComponent:_defineComponent$1} = await importShared('vue');

const {toDisplayString:_toDisplayString$1,openBlock:_openBlock$1,createElementBlock:_createElementBlock$1,createCommentVNode:_createCommentVNode$1,createElementVNode:_createElementVNode$1,vModelCheckbox:_vModelCheckbox,withDirectives:_withDirectives$1,vModelText:_vModelText$1,createTextVNode:_createTextVNode$1,createVNode:_createVNode$1,Fragment:_Fragment$1,unref:_unref$1,renderList:_renderList$1,vModelSelect:_vModelSelect$1,withModifiers:_withModifiers$1} = await importShared('vue');

const _hoisted_1$1 = {
  key: 0,
  class: "wg-note wg-warn",
  role: "alert"
};
const _hoisted_2$1 = { class: "wg-panel" };
const _hoisted_3$1 = { class: "wg-row wg-switch" };
const _hoisted_4$1 = { class: "wg-field" };
const _hoisted_5$1 = ["placeholder"];
const _hoisted_6$1 = { class: "wg-hint" };
const _hoisted_7$1 = { class: "wg-panel" };
const _hoisted_8$1 = {
  key: 2,
  class: "wg-panel"
};
const _hoisted_9$1 = { class: "wg-row" };
const _hoisted_10$1 = { class: "wg-row wg-switch" };
const _hoisted_11$1 = { class: "wg-row wg-switch" };
const _hoisted_12$1 = { class: "wg-row wg-switch" };
const _hoisted_13$1 = {
  key: 0,
  class: "wg-hint"
};
const _hoisted_14$1 = {
  key: 1,
  class: "wg-field"
};
const _hoisted_15$1 = {
  key: 3,
  class: "wg-panel"
};
const _hoisted_16$1 = { class: "wg-row" };
const _hoisted_17$1 = ["disabled"];
const _hoisted_18$1 = {
  key: 0,
  class: "wg-checkgrid"
};
const _hoisted_19$1 = ["checked", "onChange"];
const _hoisted_20$1 = { key: 0 };
const _hoisted_21$1 = {
  key: 1,
  class: "wg-note"
};
const _hoisted_22$1 = { class: "wg-field" };
const _hoisted_23$1 = {
  key: 4,
  class: "wg-panel"
};
const _hoisted_24$1 = { class: "wg-row wg-switch" };
const _hoisted_25$1 = { class: "wg-row wg-switch" };
const _hoisted_26$1 = { class: "wg-field" };
const _hoisted_27$1 = { class: "wg-fields" };
const _hoisted_28$1 = { class: "wg-field" };
const _hoisted_29$1 = { class: "wg-field" };
const _hoisted_30$1 = { class: "wg-row wg-switch" };
const _hoisted_31$1 = { class: "wg-row wg-switch" };
const _hoisted_32$1 = { class: "wg-buttons" };
const _hoisted_33$1 = ["disabled"];
const _hoisted_34$1 = ["disabled"];
const _hoisted_35$1 = { class: "wg-panel" };
const _hoisted_36$1 = { class: "wg-row wg-switch" };
const _hoisted_37$1 = { class: "wg-row wg-switch" };
const _hoisted_38$1 = { class: "wg-field" };
const _hoisted_39$1 = ["placeholder"];
const _hoisted_40$1 = ["disabled"];
const _hoisted_41$1 = { class: "wg-row wg-switch" };
const _hoisted_42$1 = { class: "wg-panel" };
const _hoisted_43$1 = { class: "wg-fields" };
const _hoisted_44$1 = { class: "wg-field" };
const _hoisted_45$1 = ["value"];
const _hoisted_46$1 = ["value"];
const _hoisted_47$1 = { class: "wg-field" };
const _hoisted_48$1 = {
  key: 0,
  class: "wg-note wg-warn"
};
const _hoisted_49$1 = {
  key: 1,
  class: "wg-note wg-warn"
};
const _hoisted_50$1 = {
  key: 2,
  class: "wg-hint"
};
const _hoisted_51$1 = {
  key: 3,
  class: "wg-hint"
};
const _hoisted_52$1 = {
  key: 4,
  class: "wg-hint"
};
const _hoisted_53$1 = { class: "wg-hint" };
const _hoisted_54$1 = { class: "wg-row wg-switch" };
const _hoisted_55$1 = { class: "wg-panel" };
const _hoisted_56$1 = { class: "wg-checkgrid" };
const _hoisted_57$1 = ["value"];
const _hoisted_58$1 = {
  key: 6,
  class: "wg-panel"
};
const _hoisted_59$1 = { class: "wg-field" };
const _hoisted_60$1 = { class: "wg-row" };
const _hoisted_61$1 = {
  key: 0,
  class: "wg-empty"
};
const _hoisted_62$1 = { class: "wg-panel" };
const _hoisted_63$1 = { class: "wg-fields" };
const _hoisted_64$1 = ["onUpdate:modelValue", "min", "max"];
const _hoisted_65$1 = { class: "wg-field" };
const _hoisted_66$1 = { class: "wg-save" };
const _hoisted_67$1 = {
  type: "submit",
  class: "wg-primary"
};
const {computed: computed$1,ref: ref$1} = await importShared('vue');
const _sfc_main$1 = /* @__PURE__ */ _defineComponent$1({
  __name: "Settings",
  props: {
    api: {},
    initial: {},
    status: {},
    current: {},
    busy: { type: Boolean }
  },
  emits: ["save", "action", "select", "switch"],
  setup(__props, { emit: __emit }) {
    const props = __props;
    const emit = __emit;
    const { _ip_defaults: defaults, _ip_pending: pending, _wechat_sources: channels, ...initial } = props.initial;
    const model = ref$1(JSON.parse(JSON.stringify(initial)));
    const missingChannel = computed$1(() => channels && !!model.value.wechat_source && !channels.includes(model.value.wechat_source));
    const join = (value, separator = ", ") => Array.isArray(value) ? value.join(separator) : String(value || "");
    const admins = ref$1(join(model.value.admins));
    const ids = ref$1(join(model.value.agent_ids));
    const sources = ref$1(join(pending ? defaults : model.value.ip_sources, "\n"));
    const delays = ref$1(join(model.value.retry_delays));
    const error = ref$1("");
    const selected = computed$1(() => unique(ids.value));
    const cloudReady = computed$1(() => model.value.cc_enabled && !props.busy && !props.status?.login?.active);
    const isSelected = (app) => selected.value.some((v) => v === app.app_id || v === app.agent_id);
    function toggle(app) {
      const remaining = selected.value.filter((v) => v !== app.app_id && v !== app.agent_id);
      if (!isSelected(app)) remaining.push(app.agent_id || app.app_id);
      ids.value = remaining.join(", ");
    }
    function problem(text, tab) {
      emit("select", tab);
      error.value = text;
    }
    function save() {
      const draft = JSON.parse(JSON.stringify(model.value));
      draft.agent_ids = selected.value;
      draft.admins = unique(admins.value);
      draft.ip_sources = unique(sources.value);
      draft.retry_delays = delays.value.trim().split(/[\s,，;；]+/).map(Number);
      if (draft.corp_id && !/^[\w.-]{1,128}$/.test(draft.corp_id)) return problem("企业 ID 格式异常。", "运行概览");
      if (draft.agent_ids.length > 100 || draft.agent_ids.some((v) => !/^[1-9][0-9]{0,19}$/.test(v)))
        return problem("应用 ID 应为正整数，最多选择 100 个。", "应用管理");
      if (draft.admins.some((v) => v.startsWith("@") || !/^[A-Za-z0-9._@+-]{1,64}$/.test(v)))
        return problem("请检查个人管理员 UserID。", "通知设置");
      if (draft.cc_enabled && !draft.cc_global && (!/^https?:\/\/.+/.test(draft.cc_host) || !draft.cc_password || !draft.cc_key))
        return problem("请填写 CookieCloud 地址、UUID 和密码，或关闭独立配置。", "CookieCloud");
      if (!draft.ip_sources.length || draft.ip_sources.length > 8 || draft.ip_sources.some((u) => !/^https:\/\/[^\s#]+$/.test(u)))
        return problem("请提供 1 到 8 个 HTTPS 查询地址。", "高级设置");
      if (draft.retry_delays.length > 5 || draft.retry_delays.some((v) => !Number.isInteger(v) || v < 1 || v > 3600))
        return problem("重试间隔需填写 1 到 5 个正整数，单位为秒，最大 3600。", "高级设置");
      for (const [key, name, unit, low, high] of numeric) {
        if (!Number.isInteger(draft[key]) || draft[key] < low || draft[key] > high)
          return problem(name + "应为 " + low + " 到 " + high + " " + unit + "的整数。", "高级设置");
      }
      if (props.status?.login?.active && !window.confirm("保存配置将重载插件，并结束当前登录任务。仍要保存吗？")) return;
      error.value = "";
      emit("save", draft);
    }
    return (_ctx, _cache) => {
      return _openBlock$1(), _createElementBlock$1("form", {
        class: "wg-settings",
        novalidate: "",
        onSubmit: _withModifiers$1(save, ["prevent"])
      }, [
        error.value ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_1$1, _toDisplayString$1(error.value), 1)) : _createCommentVNode$1("", true),
        __props.current === "运行概览" ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 1 }, [
          _createElementVNode$1("section", _hoisted_2$1, [
            _createElementVNode$1("label", _hoisted_3$1, [
              _cache[35] || (_cache[35] = _createElementVNode$1("span", null, [
                _createElementVNode$1("b", null, "启用插件"),
                _createElementVNode$1("small", null, "保存后立即检查登录和公网 IP。")
              ], -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[0] || (_cache[0] = ($event) => model.value.enabled = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.enabled]
              ])
            ]),
            _createElementVNode$1("label", _hoisted_4$1, [
              _cache[36] || (_cache[36] = _createTextVNode$1("企业 ID（可选） ", -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "text",
                "onUpdate:modelValue": _cache[1] || (_cache[1] = ($event) => model.value.corp_id = $event),
                placeholder: __props.status?.corp_id || "首次登录后自动绑定企业"
              }, null, 8, _hoisted_5$1), [
                [
                  _vModelText$1,
                  model.value.corp_id,
                  void 0,
                  { trim: true }
                ]
              ])
            ]),
            _createElementVNode$1("p", _hoisted_6$1, "已绑定 " + _toDisplayString$1(__props.status?.corp_name || __props.status?.corp_id || "—") + "。自动恢复和写入会核对登录企业。", 1)
          ]),
          _createElementVNode$1("div", _hoisted_7$1, [
            _cache[40] || (_cache[40] = _createElementVNode$1("h3", null, "快速配置", -1)),
            _createElementVNode$1("button", {
              type: "button",
              class: "wg-tile",
              onClick: _cache[2] || (_cache[2] = ($event) => emit("select", "应用管理"))
            }, [
              _createElementVNode$1("span", null, [
                _cache[37] || (_cache[37] = _createTextVNode$1("应用管理", -1)),
                _createElementVNode$1("small", null, "已选择 " + _toDisplayString$1(selected.value.length) + " 个应用", 1)
              ]),
              _createVNode$1(_sfc_main$4, { name: "arrow" })
            ]),
            _createElementVNode$1("button", {
              type: "button",
              class: "wg-tile",
              onClick: _cache[3] || (_cache[3] = ($event) => emit("select", "CookieCloud"))
            }, [
              _createElementVNode$1("span", null, [
                _cache[38] || (_cache[38] = _createTextVNode$1("CookieCloud", -1)),
                _createElementVNode$1("small", null, _toDisplayString$1(model.value.cc_enabled ? model.value.cc_global ? "复用 MoviePilot 全局配置" : "使用独立配置" : "已关闭"), 1)
              ]),
              _createVNode$1(_sfc_main$4, { name: "arrow" })
            ]),
            _createElementVNode$1("button", {
              type: "button",
              class: "wg-tile",
              onClick: _cache[4] || (_cache[4] = ($event) => emit("select", "通知设置"))
            }, [
              _createElementVNode$1("span", null, [
                _cache[39] || (_cache[39] = _createTextVNode$1("个人通知与企微指令", -1)),
                _createElementVNode$1("small", null, _toDisplayString$1(model.value.wechat_source || "尚未设置企微来源"), 1)
              ]),
              _createVNode$1(_sfc_main$4, { name: "arrow" })
            ])
          ])
        ], 64)) : _createCommentVNode$1("", true),
        __props.current === "登录管理" ? (_openBlock$1(), _createElementBlock$1("section", _hoisted_8$1, [
          _createElementVNode$1("div", _hoisted_9$1, [
            _cache[42] || (_cache[42] = _createElementVNode$1("h3", null, "登录恢复", -1)),
            _createElementVNode$1("button", {
              type: "button",
              class: "wg-link",
              onClick: _cache[5] || (_cache[5] = ($event) => emit("switch"))
            }, [
              _cache[41] || (_cache[41] = _createTextVNode$1("进入详情扫码 ", -1)),
              _createVNode$1(_sfc_main$4, { name: "arrow" })
            ])
          ]),
          _createElementVNode$1("label", _hoisted_10$1, [
            _cache[43] || (_cache[43] = _createElementVNode$1("span", null, [
              _createTextVNode$1("失效后自动发起扫码"),
              _createElementVNode$1("small", null, "本地和 CookieCloud 恢复失败后推送，达到上限后仅提醒。")
            ], -1)),
            _withDirectives$1(_createElementVNode$1("input", {
              type: "checkbox",
              role: "switch",
              "onUpdate:modelValue": _cache[6] || (_cache[6] = ($event) => model.value.auto_login = $event)
            }, null, 512), [
              [_vModelCheckbox, model.value.auto_login]
            ])
          ]),
          _createElementVNode$1("label", _hoisted_11$1, [
            _cache[44] || (_cache[44] = _createElementVNode$1("span", null, [
              _createTextVNode$1("登录恢复后自动同步"),
              _createElementVNode$1("small", null, "重新获取最新公网 IP，补齐待同步应用。")
            ], -1)),
            _withDirectives$1(_createElementVNode$1("input", {
              type: "checkbox",
              role: "switch",
              "onUpdate:modelValue": _cache[7] || (_cache[7] = ($event) => model.value.auto_sync = $event)
            }, null, 512), [
              [_vModelCheckbox, model.value.auto_sync]
            ])
          ]),
          _createElementVNode$1("label", _hoisted_12$1, [
            _cache[45] || (_cache[45] = _createElementVNode$1("span", null, [
              _createTextVNode$1("启用浏览器复核"),
              _createElementVNode$1("small", null, "按需启动 Chromium 复核登录状态和可信 IP 列表。")
            ], -1)),
            _withDirectives$1(_createElementVNode$1("input", {
              type: "checkbox",
              role: "switch",
              "onUpdate:modelValue": _cache[8] || (_cache[8] = ($event) => model.value.browser_check = $event)
            }, null, 512), [
              [_vModelCheckbox, model.value.browser_check]
            ])
          ]),
          model.value.browser_check && _unref$1(v3) ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_13$1, "由 MoviePilot V3 管理浏览器，复核完成后自动释放。")) : model.value.browser_check ? (_openBlock$1(), _createElementBlock$1("label", _hoisted_14$1, [
            _cache[46] || (_cache[46] = _createTextVNode$1("Chromium 可执行文件路径 ", -1)),
            _withDirectives$1(_createElementVNode$1("input", {
              "onUpdate:modelValue": _cache[9] || (_cache[9] = ($event) => model.value.browser_path = $event),
              placeholder: "留空使用 Playwright 默认浏览器"
            }, null, 512), [
              [
                _vModelText$1,
                model.value.browser_path,
                void 0,
                { trim: true }
              ]
            ])
          ])) : _createCommentVNode$1("", true)
        ])) : _createCommentVNode$1("", true),
        __props.current === "应用管理" ? (_openBlock$1(), _createElementBlock$1("section", _hoisted_15$1, [
          _createElementVNode$1("div", _hoisted_16$1, [
            _cache[48] || (_cache[48] = _createElementVNode$1("h3", null, "选择应用", -1)),
            _createElementVNode$1("button", {
              type: "button",
              disabled: __props.busy || !__props.status?.login?.valid,
              onClick: _cache[10] || (_cache[10] = ($event) => emit("action", "discover"))
            }, [
              _createVNode$1(_sfc_main$4, { name: "refresh" }),
              _cache[47] || (_cache[47] = _createTextVNode$1("获取应用 ", -1))
            ], 8, _hoisted_17$1)
          ]),
          _cache[49] || (_cache[49] = _createElementVNode$1("p", { class: "wg-hint" }, "勾选应用，或填写 AgentID 或后台管理 ID。首次运行只追加，已有地址不会被认领。", -1)),
          __props.status?.catalog?.length ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_18$1, [
            (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(__props.status.catalog, (app) => {
              return _openBlock$1(), _createElementBlock$1("label", {
                key: app.app_id,
                class: "wg-choice"
              }, [
                _createElementVNode$1("input", {
                  type: "checkbox",
                  checked: isSelected(app),
                  onChange: ($event) => toggle(app)
                }, null, 40, _hoisted_19$1),
                _createElementVNode$1("span", null, [
                  _createTextVNode$1(_toDisplayString$1(app.name), 1),
                  app.agent_id ? (_openBlock$1(), _createElementBlock$1("small", _hoisted_20$1, "AgentID " + _toDisplayString$1(app.agent_id), 1)) : _createCommentVNode$1("", true),
                  _createElementVNode$1("small", null, "管理 ID " + _toDisplayString$1(app.app_id), 1)
                ])
              ]);
            }), 128))
          ])) : (_openBlock$1(), _createElementBlock$1("p", _hoisted_21$1, "首次使用可先留空，启用并登录后再获取应用列表。")),
          _createElementVNode$1("label", _hoisted_22$1, [
            _createTextVNode$1("应用 ID · 已选择 " + _toDisplayString$1(selected.value.length) + " 个 ", 1),
            _withDirectives$1(_createElementVNode$1("textarea", {
              "onUpdate:modelValue": _cache[11] || (_cache[11] = ($event) => ids.value = $event),
              rows: "3",
              placeholder: "多个 ID 使用逗号或换行分隔"
            }, null, 512), [
              [_vModelText$1, ids.value]
            ])
          ])
        ])) : _createCommentVNode$1("", true),
        __props.current === "CookieCloud" ? (_openBlock$1(), _createElementBlock$1("section", _hoisted_23$1, [
          _createElementVNode$1("label", _hoisted_24$1, [
            _cache[50] || (_cache[50] = _createElementVNode$1("span", null, "启用 CookieCloud", -1)),
            _withDirectives$1(_createElementVNode$1("input", {
              type: "checkbox",
              role: "switch",
              "onUpdate:modelValue": _cache[12] || (_cache[12] = ($event) => model.value.cc_enabled = $event)
            }, null, 512), [
              [_vModelCheckbox, model.value.cc_enabled]
            ])
          ]),
          model.value.cc_enabled ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
            _createElementVNode$1("label", _hoisted_25$1, [
              _cache[51] || (_cache[51] = _createElementVNode$1("span", null, [
                _createTextVNode$1("复用 MoviePilot 全局配置"),
                _createElementVNode$1("small", null, "支持 MP 本地服务和远程加密服务。")
              ], -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[13] || (_cache[13] = ($event) => model.value.cc_global = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.cc_global]
              ])
            ]),
            !model.value.cc_global ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
              _createElementVNode$1("label", _hoisted_26$1, [
                _cache[52] || (_cache[52] = _createTextVNode$1("服务地址", -1)),
                _withDirectives$1(_createElementVNode$1("input", {
                  "onUpdate:modelValue": _cache[14] || (_cache[14] = ($event) => model.value.cc_host = $event),
                  type: "url",
                  placeholder: "https://host/cookiecloud"
                }, null, 512), [
                  [
                    _vModelText$1,
                    model.value.cc_host,
                    void 0,
                    { trim: true }
                  ]
                ])
              ]),
              _createElementVNode$1("div", _hoisted_27$1, [
                _createElementVNode$1("label", _hoisted_28$1, [
                  _cache[53] || (_cache[53] = _createTextVNode$1("用户 UUID", -1)),
                  _withDirectives$1(_createElementVNode$1("input", {
                    "onUpdate:modelValue": _cache[15] || (_cache[15] = ($event) => model.value.cc_key = $event),
                    autocomplete: "off"
                  }, null, 512), [
                    [
                      _vModelText$1,
                      model.value.cc_key,
                      void 0,
                      { trim: true }
                    ]
                  ])
                ]),
                _createElementVNode$1("label", _hoisted_29$1, [
                  _cache[54] || (_cache[54] = _createTextVNode$1("加密密码", -1)),
                  _withDirectives$1(_createElementVNode$1("input", {
                    "onUpdate:modelValue": _cache[16] || (_cache[16] = ($event) => model.value.cc_password = $event),
                    type: "password",
                    autocomplete: "new-password"
                  }, null, 512), [
                    [_vModelText$1, model.value.cc_password]
                  ])
                ])
              ])
            ], 64)) : _createCommentVNode$1("", true),
            _createElementVNode$1("label", _hoisted_30$1, [
              _createTextVNode$1(_toDisplayString$1(_unref$1(v3) ? "启动时检查" : "启动时本地无有效会话则尝试恢复"), 1),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[17] || (_cache[17] = ($event) => model.value.cc_startup = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.cc_startup]
              ])
            ]),
            _createElementVNode$1("label", _hoisted_31$1, [
              _cache[55] || (_cache[55] = _createTextVNode$1("登录失效后立即同步", -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[18] || (_cache[18] = ($event) => model.value.cc_on_expiry = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.cc_on_expiry]
              ])
            ]),
            _createVNode$1(_sfc_main$5, { status: __props.status }, null, 8, ["status"]),
            _createElementVNode$1("div", _hoisted_32$1, [
              _createElementVNode$1("button", {
                type: "button",
                disabled: !cloudReady.value,
                onClick: _cache[19] || (_cache[19] = ($event) => emit("action", "test_cloud"))
              }, "测试已保存配置", 8, _hoisted_33$1),
              _createElementVNode$1("button", {
                type: "button",
                disabled: !cloudReady.value,
                onClick: _cache[20] || (_cache[20] = ($event) => emit("action", "sync"))
              }, "立即同步", 8, _hoisted_34$1)
            ])
          ], 64)) : _createCommentVNode$1("", true)
        ])) : _createCommentVNode$1("", true),
        __props.current === "通知设置" ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 5 }, [
          _createElementVNode$1("section", _hoisted_35$1, [
            _createElementVNode$1("label", _hoisted_36$1, [
              _cache[56] || (_cache[56] = _createElementVNode$1("span", null, [
                _createElementVNode$1("b", null, "PushPlus 个人通知"),
                _createElementVNode$1("small", null, "企微回复失败时，备用通知只发给 Token 所属个人。")
              ], -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[21] || (_cache[21] = ($event) => model.value.push_enabled = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.push_enabled]
              ])
            ]),
            model.value.push_enabled ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 0 }, [
              _createElementVNode$1("label", _hoisted_37$1, [
                _cache[57] || (_cache[57] = _createTextVNode$1("优先复用 PushPlusMsgs 的 Token", -1)),
                _withDirectives$1(_createElementVNode$1("input", {
                  type: "checkbox",
                  role: "switch",
                  "onUpdate:modelValue": _cache[22] || (_cache[22] = ($event) => model.value.push_reuse = $event)
                }, null, 512), [
                  [_vModelCheckbox, model.value.push_reuse]
                ])
              ]),
              _createElementVNode$1("label", _hoisted_38$1, [
                _cache[58] || (_cache[58] = _createTextVNode$1("独立个人 Token ", -1)),
                _withDirectives$1(_createElementVNode$1("input", {
                  "onUpdate:modelValue": _cache[23] || (_cache[23] = ($event) => model.value.push_token = $event),
                  type: "password",
                  autocomplete: "new-password",
                  placeholder: model.value.push_reuse ? "未找到现有配置时使用" : "填写个人 Token"
                }, null, 8, _hoisted_39$1), [
                  [
                    _vModelText$1,
                    model.value.push_token,
                    void 0,
                    { trim: true }
                  ]
                ])
              ]),
              _createElementVNode$1("button", {
                type: "button",
                disabled: __props.busy,
                onClick: _cache[24] || (_cache[24] = ($event) => emit("action", "test"))
              }, "测试已保存的 PushPlus", 8, _hoisted_40$1)
            ], 64)) : _createCommentVNode$1("", true),
            _createElementVNode$1("label", _hoisted_41$1, [
              _cache[59] || (_cache[59] = _createTextVNode$1("同时发送 MP 站内通知", -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[25] || (_cache[25] = ($event) => model.value.site_notify = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.site_notify]
              ])
            ])
          ]),
          _createElementVNode$1("section", _hoisted_42$1, [
            _cache[64] || (_cache[64] = _createElementVNode$1("h3", null, "企业微信指令与回复", -1)),
            _createElementVNode$1("div", _hoisted_43$1, [
              _createElementVNode$1("label", _hoisted_44$1, [
                _cache[61] || (_cache[61] = _createTextVNode$1("企微消息来源 ", -1)),
                _unref$1(channels)?.length ? _withDirectives$1((_openBlock$1(), _createElementBlock$1("select", {
                  key: 0,
                  "onUpdate:modelValue": _cache[26] || (_cache[26] = ($event) => model.value.wechat_source = $event)
                }, [
                  _cache[60] || (_cache[60] = _createElementVNode$1("option", { value: "" }, "暂不接收指令", -1)),
                  missingChannel.value ? (_openBlock$1(), _createElementBlock$1("option", {
                    key: 0,
                    value: model.value.wechat_source,
                    disabled: ""
                  }, _toDisplayString$1(model.value.wechat_source) + "（未匹配）", 9, _hoisted_45$1)) : _createCommentVNode$1("", true),
                  (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(_unref$1(channels), (name) => {
                    return _openBlock$1(), _createElementBlock$1("option", {
                      key: name,
                      value: name
                    }, _toDisplayString$1(name), 9, _hoisted_46$1);
                  }), 128))
                ], 512)), [
                  [_vModelSelect$1, model.value.wechat_source]
                ]) : _withDirectives$1((_openBlock$1(), _createElementBlock$1("input", {
                  key: 1,
                  "onUpdate:modelValue": _cache[27] || (_cache[27] = ($event) => model.value.wechat_source = $event),
                  placeholder: "MP 中的通知渠道名称"
                }, null, 512)), [
                  [
                    _vModelText$1,
                    model.value.wechat_source,
                    void 0,
                    { trim: true }
                  ]
                ])
              ]),
              _createElementVNode$1("label", _hoisted_47$1, [
                _cache[62] || (_cache[62] = _createTextVNode$1("管理员 UserID", -1)),
                _withDirectives$1(_createElementVNode$1("input", {
                  "onUpdate:modelValue": _cache[28] || (_cache[28] = ($event) => admins.value = $event),
                  placeholder: "以逗号分隔个人 UserID"
                }, null, 512), [
                  [_vModelText$1, admins.value]
                ])
              ])
            ]),
            _unref$1(channels)?.length === 0 ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_48$1, "未找到可用的企微自建应用，请检查 MP 渠道是否启用、名称是否重复。")) : missingChannel.value ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_49$1, "原来源与 MP 渠道名称不匹配，请重新选择并保存。")) : _createCommentVNode$1("", true),
            __props.status?.wechat_issue ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_50$1, _toDisplayString$1(__props.status.wechat_issue), 1)) : _createCommentVNode$1("", true),
            _unref$1(v3) ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_51$1, "选择 V3 中的企微自建应用连接，开启交互并允许该管理员使用指令。保存后发送 " + _toDisplayString$1(_unref$1(statusCommand)) + " 测试，发送 /帮助 查看中英文指令。", 1)) : (_openBlock$1(), _createElementBlock$1("p", _hoisted_52$1, "来源选 MP 日志「收到来自 … 的微信消息」中的渠道名称。保存后在应用发送 /wxstatus，插件会优先回复发起人。")),
            _cache[65] || (_cache[65] = _createElementVNode$1("p", { class: "wg-hint" }, "单管理员时，自动登录二维码也优先发到企微。多人时，自动扫码通知走个人 PushPlus。", -1)),
            _createElementVNode$1("p", _hoisted_53$1, "扫码后若需要短信验证，在原应用发送" + _toDisplayString$1(_unref$1(codeCommand)) + "即可提交。企微会话和 MP 收信日志可能保留原文。", 1),
            _createElementVNode$1("label", _hoisted_54$1, [
              _cache[63] || (_cache[63] = _createElementVNode$1("span", null, [
                _createTextVNode$1("额外发送日常企微通知"),
                _createElementVNode$1("small", null, "发给已配置的管理员。关闭后仍会回复指令。")
              ], -1)),
              _withDirectives$1(_createElementVNode$1("input", {
                type: "checkbox",
                role: "switch",
                "onUpdate:modelValue": _cache[29] || (_cache[29] = ($event) => model.value.wechat_notify = $event)
              }, null, 512), [
                [_vModelCheckbox, model.value.wechat_notify]
              ])
            ])
          ]),
          _createElementVNode$1("section", _hoisted_55$1, [
            _cache[66] || (_cache[66] = _createElementVNode$1("h3", null, "通知事件", -1)),
            _createElementVNode$1("div", _hoisted_56$1, [
              (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(__props.status?.events, (label, key) => {
                return _openBlock$1(), _createElementBlock$1("label", {
                  key,
                  class: "wg-choice"
                }, [
                  _withDirectives$1(_createElementVNode$1("input", {
                    type: "checkbox",
                    "onUpdate:modelValue": _cache[30] || (_cache[30] = ($event) => model.value.events = $event),
                    value: key
                  }, null, 8, _hoisted_57$1), [
                    [_vModelCheckbox, model.value.events]
                  ]),
                  _createTextVNode$1(_toDisplayString$1(label), 1)
                ]);
              }), 128))
            ])
          ])
        ], 64)) : _createCommentVNode$1("", true),
        __props.current === "运行记录" ? (_openBlock$1(), _createElementBlock$1("section", _hoisted_58$1, [
          _createElementVNode$1("label", _hoisted_59$1, [
            _cache[67] || (_cache[67] = _createTextVNode$1("运行记录保留条数", -1)),
            _withDirectives$1(_createElementVNode$1("input", {
              "onUpdate:modelValue": _cache[31] || (_cache[31] = ($event) => model.value.history_limit = $event),
              type: "number",
              min: "10",
              max: "1000"
            }, null, 512), [
              [
                _vModelText$1,
                model.value.history_limit,
                void 0,
                { number: true }
              ]
            ])
          ]),
          _createElementVNode$1("div", _hoisted_60$1, [
            _cache[69] || (_cache[69] = _createElementVNode$1("h3", null, "最近记录", -1)),
            _createElementVNode$1("button", {
              class: "wg-link",
              type: "button",
              onClick: _cache[32] || (_cache[32] = ($event) => emit("switch"))
            }, [
              _cache[68] || (_cache[68] = _createTextVNode$1("进入详情 ", -1)),
              _createVNode$1(_sfc_main$4, { name: "arrow" })
            ])
          ]),
          !__props.status?.history?.length ? (_openBlock$1(), _createElementBlock$1("p", _hoisted_61$1, "暂无运行记录")) : _createCommentVNode$1("", true),
          (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(__props.status?.history?.slice(-6).reverse(), (row, index) => {
            return _openBlock$1(), _createElementBlock$1("div", {
              key: index,
              class: "wg-line"
            }, [
              _createElementVNode$1("span", null, _toDisplayString$1(row.kind), 1),
              _createElementVNode$1("time", null, _toDisplayString$1(_unref$1(stamp)(row.at, true)), 1)
            ]);
          }), 128))
        ])) : _createCommentVNode$1("", true),
        __props.current === "高级设置" ? (_openBlock$1(), _createElementBlock$1(_Fragment$1, { key: 7 }, [
          _createVNode$1(_sfc_main$2, {
            modelValue: sources.value,
            "onUpdate:modelValue": _cache[33] || (_cache[33] = ($event) => sources.value = $event),
            api: __props.api,
            defaults: _unref$1(defaults),
            pending: _unref$1(pending),
            timeout: model.value.timeout
          }, null, 8, ["modelValue", "api", "defaults", "pending", "timeout"]),
          _createElementVNode$1("section", _hoisted_62$1, [
            _cache[71] || (_cache[71] = _createElementVNode$1("h3", null, "任务周期和重试", -1)),
            _createElementVNode$1("div", _hoisted_63$1, [
              (_openBlock$1(true), _createElementBlock$1(_Fragment$1, null, _renderList$1(_unref$1(numeric), ([key, name, unit, low, high]) => {
                return _openBlock$1(), _createElementBlock$1("label", {
                  key,
                  class: "wg-field"
                }, [
                  _createTextVNode$1(_toDisplayString$1(name) + "（" + _toDisplayString$1(unit) + "） ", 1),
                  _withDirectives$1(_createElementVNode$1("input", {
                    type: "number",
                    "onUpdate:modelValue": ($event) => model.value[key] = $event,
                    min: low,
                    max: high,
                    step: "1",
                    inputmode: "numeric"
                  }, null, 8, _hoisted_64$1), [
                    [
                      _vModelText$1,
                      model.value[key],
                      void 0,
                      { number: true }
                    ]
                  ])
                ]);
              }), 128)),
              _createElementVNode$1("label", _hoisted_65$1, [
                _cache[70] || (_cache[70] = _createTextVNode$1("重试间隔（秒）", -1)),
                _withDirectives$1(_createElementVNode$1("input", {
                  "onUpdate:modelValue": _cache[34] || (_cache[34] = ($event) => delays.value = $event),
                  placeholder: "30, 60, 120"
                }, null, 512), [
                  [_vModelText$1, delays.value]
                ])
              ])
            ])
          ])
        ], 64)) : _createCommentVNode$1("", true),
        _createElementVNode$1("footer", _hoisted_66$1, [
          _cache[73] || (_cache[73] = _createElementVNode$1("span", null, "更改将在保存后生效", -1)),
          _createElementVNode$1("button", _hoisted_67$1, [
            _createVNode$1(_sfc_main$4, { name: "check" }),
            _cache[72] || (_cache[72] = _createTextVNode$1("保存配置", -1))
          ])
        ])
      ], 32);
    };
  }
});

const {defineComponent:_defineComponent} = await importShared('vue');

const {createVNode:_createVNode,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,unref:_unref,normalizeClass:_normalizeClass,renderList:_renderList,Fragment:_Fragment,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,createTextVNode:_createTextVNode,vModelText:_vModelText,withDirectives:_withDirectives,withModifiers:_withModifiers,vModelSelect:_vModelSelect,createBlock:_createBlock} = await importShared('vue');

const _hoisted_1 = {
  class: "wxg",
  "aria-label": "企微可信IP守护"
};
const _hoisted_2 = { class: "wg-top" };
const _hoisted_3 = { class: "wg-mark" };
const _hoisted_4 = { class: "wg-title" };
const _hoisted_5 = { class: "wg-tools" };
const _hoisted_6 = ["aria-label"];
const _hoisted_7 = {
  class: "wg-tabs",
  "aria-label": "管理栏目"
};
const _hoisted_8 = ["aria-current", "onClick"];
const _hoisted_9 = { key: 0 };
const _hoisted_10 = {
  key: 0,
  class: "wg-note",
  role: "status"
};
const _hoisted_11 = {
  key: 1,
  class: "wg-note wg-warn",
  role: "alert"
};
const _hoisted_12 = {
  key: 2,
  class: "wg-note",
  role: "status"
};
const _hoisted_13 = {
  key: 3,
  class: "wg-empty"
};
const _hoisted_14 = {
  key: 0,
  class: "wg-note wg-warn"
};
const _hoisted_15 = { class: "wg-overview" };
const _hoisted_16 = { class: "wg-summary" };
const _hoisted_17 = { class: "wg-hero" };
const _hoisted_18 = { class: "wg-row" };
const _hoisted_19 = { class: "wg-ip" };
const _hoisted_20 = ["aria-label"];
const _hoisted_21 = { class: "wg-counts" };
const _hoisted_22 = { class: "wg-panel wg-health" };
const _hoisted_23 = ["title"];
const _hoisted_24 = {
  key: 0,
  class: "wg-note"
};
const _hoisted_25 = { class: "wg-row wg-heading" };
const _hoisted_26 = { key: 0 };
const _hoisted_27 = { class: "wg-actions" };
const _hoisted_28 = ["disabled", "onClick"];
const _hoisted_29 = {
  key: 1,
  role: "alert",
  class: "wg-note wg-warn"
};
const _hoisted_30 = { class: "wg-clockgrid" };
const _hoisted_31 = { class: "wg-row wg-heading" };
const _hoisted_32 = {
  key: 2,
  class: "wg-empty"
};
const _hoisted_33 = { class: "wg-panel" };
const _hoisted_34 = { class: "wg-row" };
const _hoisted_35 = {
  key: 0,
  class: "wg-badge wait"
};
const _hoisted_36 = {
  key: 0,
  class: "wg-center"
};
const _hoisted_37 = ["src"];
const _hoisted_38 = { key: 0 };
const _hoisted_39 = ["disabled"];
const _hoisted_40 = {
  key: 2,
  class: "wg-center"
};
const _hoisted_41 = {
  key: 3,
  class: "wg-note wg-warn"
};
const _hoisted_42 = { class: "wg-buttons" };
const _hoisted_43 = ["disabled"];
const _hoisted_44 = ["disabled"];
const _hoisted_45 = ["disabled"];
const _hoisted_46 = ["disabled"];
const _hoisted_47 = ["disabled"];
const _hoisted_48 = { class: "wg-row wg-heading" };
const _hoisted_49 = { class: "wg-buttons" };
const _hoisted_50 = ["disabled"];
const _hoisted_51 = ["disabled"];
const _hoisted_52 = ["disabled"];
const _hoisted_53 = {
  key: 0,
  role: "alert",
  class: "wg-note wg-warn"
};
const _hoisted_54 = {
  key: 1,
  class: "wg-empty"
};
const _hoisted_55 = { key: 0 };
const _hoisted_56 = {
  key: 0,
  class: "wg-note wg-warn"
};
const _hoisted_57 = { class: "wg-mapping" };
const _hoisted_58 = ["disabled", "onClick"];
const _hoisted_59 = { class: "wg-row wg-heading" };
const _hoisted_60 = {
  key: 0,
  class: "wg-empty"
};
const _hoisted_61 = { class: "wg-line" };
const _hoisted_62 = {
  key: 5,
  class: "wg-panel"
};
const _hoisted_63 = { class: "wg-row" };
const _hoisted_64 = { class: "wg-buttons" };
const _hoisted_65 = ["disabled"];
const _hoisted_66 = ["disabled"];
const _hoisted_67 = { class: "wg-row" };
const _hoisted_68 = {
  key: 0,
  class: "wg-note wg-warn"
};
const _hoisted_69 = {
  key: 1,
  class: "wg-log"
};
const _hoisted_70 = { class: "wg-line" };
const _hoisted_71 = { class: "wg-hint" };
const _hoisted_72 = { class: "wg-row" };
const _hoisted_73 = ["disabled"];
const _hoisted_74 = {
  key: 2,
  class: "wg-hint"
};
const {computed,onBeforeUnmount,onMounted,ref,watch} = await importShared('vue');
const _sfc_main = /* @__PURE__ */ _defineComponent({
  __name: "Console",
  props: {
    api: {},
    configMode: { type: Boolean },
    initial: {}
  },
  emits: ["close", "save", "switch", "layout"],
  setup(__props, { emit: __emit }) {
    const props = __props;
    const emit = __emit;
    const current = ref("运行概览");
    const status = ref();
    const fault = ref("");
    const stoppedChecks = ref(0);
    const rechecking = computed(() => stoppedChecks.value > 0 && stoppedChecks.value <= 3);
    const message = ref("");
    const recentId = ref(0);
    const busy = ref(false);
    const ipRequest = ref("");
    const ipError = ref("");
    const ipProgress = computed(() => ipRequest.value === "sending" ? "正在提交 IP 任务…" : status.value?.ip_progress || (ipRequest.value ? "已提交，正在获取同步进度…" : ""));
    const reveal = ref(false);
    const verifying = ref("");
    const now = ref(0);
    let received = 0;
    const body = ref();
    const filter = ref("全部");
    let timer = 0;
    let clock = 0;
    let fetching = false;
    let disposed = false;
    let followIp = false;
    const history = computed(() => [...status.value?.history || []].reverse());
    const lastReply = computed(() => history.value.find((row) => row.kind === "企微回复" && row.message.startsWith("/wx")));
    const logs = computed(() => history.value.filter(
      (row) => filter.value === "全部" || (filter.value === "异常" ? row.level !== "info" : row.kind.includes(filter.value))
    ));
    const managed = computed(() => Object.entries(status.value?.apps || {}));
    const login = computed(() => status.value?.login);
    const remaining = computed(() => Math.max(0, Math.ceil((login.value?.expires || 0) - now.value)));
    const isDisabled = computed(() => !status.value?.enabled || busy.value);
    const loading = computed(() => !!status.value?.scheduler?.running || busy.value || !!ipProgress.value);
    const summary = computed(() => {
      const s = status.value;
      if (!s) return [];
      const cloud = s.health?.cloud_status || "待检查";
      return [
        ["登录状态", s.login?.label || "未登录", s.login?.valid ? "ok" : "wait"],
        ["CookieCloud", cloud.split("。")[0], ""],
        ["Cookie 保活", s.health?.keepalive || "待检查", ""],
        ["PushPlus", !s.push_enabled ? "未启用" : s.health?.push || "待测试", ""]
      ].map(([name, value, color]) => ({
        name,
        value,
        color: color || (value === "正常" ? "ok" : /^(待|未)/.test(value) ? "off" : "wait")
      }));
    });
    const options = [
      ["check", "立即检查", "refresh"],
      ["ip", "同步 IP", "sync"],
      ["login", "扫码登录", "qr"],
      ["qr", "推送二维码", "send"],
      ["sync", "同步 CC", "cloud"],
      ["test", "测试通知", "send"]
    ];
    function select(tab) {
      followIp = false;
      current.value = tab;
      verifying.value = "";
      reveal.value = false;
      if (body.value) body.value.scrollTop = 0;
    }
    function showIpLogs() {
      filter.value = "IP";
      select("运行记录");
    }
    function refreshAfter(ms) {
      clearTimeout(timer);
      if (!disposed) timer = window.setTimeout(refresh, ms);
    }
    async function refresh() {
      if (fetching || disposed) return;
      fetching = true;
      const afterSubmit = ipRequest.value === "accepted";
      try {
        const data = unwrap(await props.api.get(root + "/status"));
        if (disposed) return;
        if (!data || typeof data.enabled !== "boolean") throw Error();
        if (data.login?.state !== status.value?.login?.state && data.login?.active) message.value = "";
        received = performance.now();
        now.value = data.server_time ?? 0;
        status.value = data;
        if (afterSubmit) ipRequest.value = "";
        stoppedChecks.value = v3 && !data.enabled && data.error === "插件已停止" ? stoppedChecks.value + 1 : 0;
        fault.value = stoppedChecks.value ? "暂未获取到插件运行状态。若插件已启用，请点击「高级操作 → 重新加载」。" : data.error || "";
        if (v3 && !data.enabled) {
          if (recentId.value || message.value === data.error) message.value = "";
          recentId.value = 0;
          if (ipError.value === data.error) ipError.value = "";
        }
        if (recentId.value && data.last_action?.id === recentId.value) {
          message.value = data.last_action.message;
          recentId.value = 0;
        }
      } catch {
        stoppedChecks.value = 0;
        fault.value = "暂时未能读取状态，请检查 MoviePilot 连接和管理员权限。";
      } finally {
        fetching = false;
        const seconds = rechecking.value || recentId.value || loading.value ? 1 : login.value?.active ? status.value?.poll_seconds || 2 : 15;
        refreshAfter(seconds * 1e3);
      }
    }
    async function act(action, app_id = "") {
      if (isDisabled.value) return;
      const ipTask = ["ip", "retry", "preview"].includes(action);
      if (ipTask && ipProgress.value) return;
      if (action === "logout" && !window.confirm("清除插件本地登录并暂停自动恢复？已保存的白名单记录将保留。")) return;
      if (["login", "qr"].includes(action)) select("登录管理");
      if (ipTask) {
        followIp = true;
        ipError.value = "";
        ipRequest.value = "sending";
        message.value = "";
        recentId.value = 0;
        if (action === "retry" && body.value) body.value.scrollTop = 0;
      }
      busy.value = true;
      try {
        let result;
        if (action === "verify") {
          const payload = { nonce: login.value?.verification?.nonce, code: verifying.value };
          verifying.value = "";
          result = unwrap(await props.api.post(root + "/verify", payload));
        } else {
          result = unwrap(await props.api.post(root + "/action", { action, app_id }));
        }
        if (v3 && !result.success && result.message === "插件已停止") {
          ipRequest.value = "";
          recentId.value = 0;
          message.value = "本次操作未执行，请在状态恢复后重试。";
        } else if (ipTask) {
          ipRequest.value = result.success ? "accepted" : "";
          if (!result.success) ipError.value = result.message || "IP 任务提交失败，请重试。";
        } else {
          message.value = result.message;
          recentId.value = result.id || 0;
        }
        refreshAfter(250);
      } catch {
        if (ipTask) {
          ipRequest.value = "";
          ipError.value = "IP 任务请求失败，请刷新后检查运行记录。";
        } else message.value = "操作请求失败，请刷新后重试。";
      } finally {
        busy.value = false;
      }
    }
    watch(ipProgress, (progress) => {
      if (!followIp) return;
      const viewport = body.value;
      const card = viewport?.querySelector(".wg-ip-activity");
      if (viewport && card) {
        const offset = card.getBoundingClientRect().bottom - viewport.getBoundingClientRect().bottom;
        if (offset > 0) viewport.scrollTop += offset + 12;
      }
      if (!progress) followIp = false;
    }, { flush: "post" });
    watch(() => login.value?.verification?.nonce, () => {
      verifying.value = "";
    });
    onMounted(() => {
      emit("layout", { maxWidth: "62rem" });
      refresh();
      clock = window.setInterval(() => {
        if (status.value?.server_time != null) now.value = status.value.server_time + (performance.now() - received) / 1e3;
      }, 1e3);
    });
    onBeforeUnmount(() => {
      disposed = true;
      clearTimeout(timer);
      clearInterval(clock);
      verifying.value = "";
    });
    return (_ctx, _cache) => {
      return _openBlock(), _createElementBlock("section", _hoisted_1, [
        _createElementVNode("header", _hoisted_2, [
          _createElementVNode("div", _hoisted_3, [
            _createVNode(_sfc_main$4, {
              name: "shield",
              size: 26
            })
          ]),
          _createElementVNode("div", _hoisted_4, [
            _cache[29] || (_cache[29] = _createElementVNode("h2", null, "企微可信IP守护", -1)),
            _createElementVNode("small", null, _toDisplayString(__props.configMode ? "插件配置" : status.value?.corp_name || status.value?.corp_id || "企业微信") + " · v" + _toDisplayString(_unref(version)), 1)
          ]),
          _createElementVNode("div", _hoisted_5, [
            _createElementVNode("button", {
              type: "button",
              class: "wg-plain",
              "aria-label": "刷新状态",
              onClick: refresh
            }, [
              _createVNode(_sfc_main$4, {
                name: "refresh",
                class: _normalizeClass({ "wg-spin": loading.value })
              }, null, 8, ["class"])
            ]),
            _createElementVNode("button", {
              type: "button",
              class: "wg-plain",
              "aria-label": __props.configMode ? "查看详情" : "插件配置",
              onClick: _cache[0] || (_cache[0] = ($event) => emit("switch"))
            }, [
              _createVNode(_sfc_main$4, {
                name: __props.configMode ? "view" : "gear",
                size: 20
              }, null, 8, ["name"])
            ], 8, _hoisted_6),
            _createElementVNode("button", {
              class: "wg-plain",
              type: "button",
              "aria-label": "关闭",
              onClick: _cache[1] || (_cache[1] = ($event) => emit("close"))
            }, [
              _createVNode(_sfc_main$4, {
                name: "close",
                size: 20
              })
            ])
          ])
        ]),
        _createElementVNode("nav", _hoisted_7, [
          (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(_unref(tabs), (tab) => {
            return _openBlock(), _createElementBlock("button", {
              key: tab,
              type: "button",
              "aria-current": current.value === tab ? "page" : void 0,
              onClick: ($event) => select(tab)
            }, [
              _createTextVNode(_toDisplayString(tab), 1),
              tab === "登录管理" && login.value?.active ? (_openBlock(), _createElementBlock("i", _hoisted_9)) : _createCommentVNode("", true)
            ], 8, _hoisted_8);
          }), 128))
        ]),
        _createElementVNode("div", {
          ref_key: "body",
          ref: body,
          class: "wg-body"
        }, [
          rechecking.value ? (_openBlock(), _createElementBlock("p", _hoisted_10, "正在重新读取插件运行状态…")) : fault.value ? (_openBlock(), _createElementBlock("p", _hoisted_11, _toDisplayString(fault.value), 1)) : _createCommentVNode("", true),
          message.value ? (_openBlock(), _createElementBlock("p", _hoisted_12, [
            _createElementVNode("span", null, _toDisplayString(message.value), 1),
            _createElementVNode("button", {
              class: "wg-plain",
              type: "button",
              "aria-label": "收起提醒",
              onClick: _cache[2] || (_cache[2] = ($event) => message.value = "")
            }, [
              _createVNode(_sfc_main$4, { name: "close" })
            ])
          ])) : _createCommentVNode("", true),
          !status.value && !fault.value ? (_openBlock(), _createElementBlock("p", _hoisted_13, "正在读取守护状态…")) : _createCommentVNode("", true),
          status.value && !__props.configMode ? (_openBlock(), _createElementBlock(_Fragment, { key: 4 }, [
            !status.value.enabled && !(_unref(v3) && status.value.error) ? (_openBlock(), _createElementBlock("div", _hoisted_14, [
              _cache[30] || (_cache[30] = _createTextVNode(" 插件未运行，保存并启用后开始维护。 ", -1)),
              _createElementVNode("button", {
                type: "button",
                onClick: _cache[3] || (_cache[3] = ($event) => emit("switch"))
              }, "打开配置")
            ])) : _createCommentVNode("", true),
            current.value === "运行概览" && login.value ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
              _createElementVNode("div", _hoisted_15, [
                _createElementVNode("div", _hoisted_16, [
                  _createElementVNode("div", _hoisted_17, [
                    _createElementVNode("div", _hoisted_18, [
                      _cache[32] || (_cache[32] = _createElementVNode("span", { class: "wg-kicker" }, "当前公网 IPv4", -1)),
                      _createElementVNode("span", {
                        class: _normalizeClass(["wg-badge", status.value.enabled ? "ok" : "off"])
                      }, [
                        _cache[31] || (_cache[31] = _createElementVNode("i", null, null, -1)),
                        _createTextVNode(_toDisplayString(status.value.enabled ? "运行中" : "已停用"), 1)
                      ], 2)
                    ]),
                    _createElementVNode("div", _hoisted_19, [
                      _createTextVNode(_toDisplayString(reveal.value ? status.value.ip || "—" : status.value.ip_masked) + " ", 1),
                      status.value.ip ? (_openBlock(), _createElementBlock("button", {
                        key: 0,
                        class: "wg-plain",
                        type: "button",
                        "aria-label": reveal.value ? "隐藏 IP" : "显示 IP",
                        onClick: _cache[4] || (_cache[4] = ($event) => reveal.value = !reveal.value)
                      }, [
                        _createVNode(_sfc_main$4, {
                          name: reveal.value ? "hidden" : "view",
                          size: 18
                        }, null, 8, ["name"])
                      ], 8, _hoisted_20)) : _createCommentVNode("", true)
                    ]),
                    _createElementVNode("small", null, "Cookie 来源 · " + _toDisplayString(status.value.cookie_source || "暂无会话"), 1)
                  ]),
                  _createElementVNode("div", _hoisted_21, [
                    _createElementVNode("button", {
                      type: "button",
                      onClick: _cache[5] || (_cache[5] = ($event) => select("应用管理"))
                    }, [
                      _createElementVNode("strong", null, _toDisplayString(managed.value.length), 1),
                      _cache[33] || (_cache[33] = _createTextVNode("已管理应用", -1))
                    ]),
                    _createElementVNode("button", {
                      type: "button",
                      onClick: _cache[6] || (_cache[6] = ($event) => select("应用管理"))
                    }, [
                      _createElementVNode("strong", null, _toDisplayString(managed.value.length - status.value.pending.length) + "/" + _toDisplayString(managed.value.length), 1),
                      _cache[34] || (_cache[34] = _createTextVNode("同步成功 ", -1))
                    ]),
                    _createElementVNode("button", {
                      type: "button",
                      onClick: _cache[7] || (_cache[7] = ($event) => select("应用管理"))
                    }, [
                      _createElementVNode("strong", {
                        class: _normalizeClass({ "wg-amber": status.value.pending.length })
                      }, _toDisplayString(status.value.pending.length), 3),
                      _cache[35] || (_cache[35] = _createTextVNode("待同步 ", -1))
                    ])
                  ])
                ]),
                _createElementVNode("div", _hoisted_22, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(summary.value, (row) => {
                    return _openBlock(), _createElementBlock("div", {
                      key: row.name,
                      class: "wg-row"
                    }, [
                      _createElementVNode("span", null, _toDisplayString(row.name), 1),
                      _createElementVNode("span", {
                        class: _normalizeClass(["wg-health-value", row.color]),
                        title: row.value
                      }, [
                        _cache[36] || (_cache[36] = _createElementVNode("i", null, null, -1)),
                        _createTextVNode(_toDisplayString(row.value), 1)
                      ], 10, _hoisted_23)
                    ]);
                  }), 128))
                ])
              ]),
              login.value.active ? (_openBlock(), _createElementBlock("div", _hoisted_24, [
                _createTextVNode(" 登录任务 · " + _toDisplayString(login.value.label) + " ", 1),
                _createElementVNode("button", {
                  type: "button",
                  onClick: _cache[8] || (_cache[8] = ($event) => select("登录管理"))
                }, [
                  _cache[37] || (_cache[37] = _createTextVNode("继续登录 ", -1)),
                  _createVNode(_sfc_main$4, { name: "arrow" })
                ])
              ])) : _createCommentVNode("", true),
              _createElementVNode("div", _hoisted_25, [
                _cache[38] || (_cache[38] = _createElementVNode("h3", null, "快捷操作", -1)),
                loading.value ? (_openBlock(), _createElementBlock("small", _hoisted_26, "后台任务执行中…")) : _createCommentVNode("", true)
              ]),
              _createElementVNode("div", _hoisted_27, [
                (_openBlock(), _createElementBlock(_Fragment, null, _renderList(options, ([key, label, icon]) => {
                  return _createElementVNode("button", {
                    key,
                    type: "button",
                    class: _normalizeClass({ "wg-primary": key === "ip" }),
                    disabled: isDisabled.value || key === "ip" && !!ipProgress.value || ["sync", "check"].includes(key) && login.value.active || key === "sync" && !status.value.cloud_enabled,
                    onClick: ($event) => act(key)
                  }, [
                    _createVNode(_sfc_main$4, { name: icon }, null, 8, ["name"]),
                    _createTextVNode(_toDisplayString(key === "ip" && ipProgress.value ? "处理中…" : label), 1)
                  ], 10, _hoisted_28);
                }), 64))
              ]),
              ipError.value ? (_openBlock(), _createElementBlock("p", _hoisted_29, _toDisplayString(ipError.value), 1)) : _createCommentVNode("", true),
              _createVNode(_sfc_main$3, {
                progress: ipProgress.value,
                result: status.value.ip_result,
                onLogs: showIpLogs
              }, null, 8, ["progress", "result"]),
              _createElementVNode("div", _hoisted_30, [
                _createElementVNode("span", null, [
                  _cache[39] || (_cache[39] = _createTextVNode("上次 IP 检查", -1)),
                  _createElementVNode("b", null, _toDisplayString(_unref(stamp)(status.value.times.ip)), 1)
                ]),
                _createElementVNode("span", null, [
                  _cache[40] || (_cache[40] = _createTextVNode("上次 Cookie 保活", -1)),
                  _createElementVNode("b", null, _toDisplayString(_unref(stamp)(status.value.times.keepalive)), 1)
                ]),
                _createElementVNode("span", null, [
                  _cache[41] || (_cache[41] = _createTextVNode("上次云端核验", -1)),
                  _createElementVNode("b", null, _toDisplayString(_unref(stamp)(status.value.times.cloud)), 1)
                ]),
                _createElementVNode("span", null, [
                  _cache[42] || (_cache[42] = _createTextVNode("下次计划执行", -1)),
                  _createElementVNode("b", null, _toDisplayString(_unref(stamp)(status.value.scheduler.next_at)), 1)
                ])
              ]),
              _createElementVNode("div", _hoisted_31, [
                _cache[44] || (_cache[44] = _createElementVNode("h3", null, "最近动态", -1)),
                _createElementVNode("button", {
                  type: "button",
                  class: "wg-link",
                  onClick: _cache[9] || (_cache[9] = ($event) => select("运行记录"))
                }, [
                  _cache[43] || (_cache[43] = _createTextVNode("全部记录 ", -1)),
                  _createVNode(_sfc_main$4, { name: "arrow" })
                ])
              ]),
              !history.value.length ? (_openBlock(), _createElementBlock("div", _hoisted_32, "暂无运行记录")) : _createCommentVNode("", true),
              (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(history.value.slice(0, 3), (row, i) => {
                return _openBlock(), _createElementBlock("div", {
                  key: i,
                  class: "wg-line"
                }, [
                  _createElementVNode("i", {
                    class: _normalizeClass(row.level === "info" ? "ok" : "wait")
                  }, null, 2),
                  _createElementVNode("span", null, _toDisplayString(row.kind), 1),
                  _createElementVNode("time", null, _toDisplayString(_unref(stamp)(row.at)), 1)
                ]);
              }), 128))
            ], 64)) : current.value === "登录管理" && login.value ? (_openBlock(), _createElementBlock(_Fragment, { key: 2 }, [
              _createElementVNode("div", _hoisted_33, [
                _createElementVNode("div", _hoisted_34, [
                  _createElementVNode("h3", null, _toDisplayString(login.value.label), 1),
                  login.value.active ? (_openBlock(), _createElementBlock("span", _hoisted_35, [
                    _createVNode(_sfc_main$4, { name: "clock" }),
                    _createTextVNode("剩余 " + _toDisplayString(remaining.value) + " 秒", 1)
                  ])) : _createCommentVNode("", true)
                ]),
                _createElementVNode("small", null, "企业 · " + _toDisplayString(status.value.corp_name || status.value.corp_id || "待核对") + "　会话来源 · " + _toDisplayString(status.value.cookie_source || "—"), 1),
                login.value.image && remaining.value ? (_openBlock(), _createElementBlock("div", _hoisted_36, [
                  _createElementVNode("img", {
                    class: "wg-qr",
                    src: login.value.image,
                    alt: "企业微信登录二维码"
                  }, null, 8, _hoisted_37),
                  _cache[45] || (_cache[45] = _createElementVNode("b", null, "使用企业微信扫码并在手机确认", -1)),
                  _createElementVNode("small", null, "第 " + _toDisplayString(login.value.batch) + " 批 · " + _toDisplayString(_unref(stamp)(login.value.created)) + " 生成", 1)
                ])) : login.value.verification && remaining.value ? (_openBlock(), _createElementBlock("form", {
                  key: 1,
                  class: "wg-center wg-verify",
                  onSubmit: _cache[11] || (_cache[11] = _withModifiers(($event) => act("verify"), ["prevent"]))
                }, [
                  _cache[46] || (_cache[46] = _createElementVNode("h3", null, "短信验证", -1)),
                  _createElementVNode("small", null, "请在此输入手机收到的 6 位验证码，还可尝试 " + _toDisplayString(login.value.verification.remaining) + " 次。", 1),
                  status.value.wechat_configured ? (_openBlock(), _createElementBlock("small", _hoisted_38, "也可在原企微应用发送" + _toDisplayString(_unref(codeCommand)) + "。", 1)) : _createCommentVNode("", true),
                  _withDirectives(_createElementVNode("input", {
                    "onUpdate:modelValue": _cache[10] || (_cache[10] = ($event) => verifying.value = $event),
                    "aria-label": "短信验证码",
                    inputmode: "numeric",
                    autocomplete: "one-time-code",
                    pattern: "[0-9]{6}",
                    maxlength: "6",
                    required: "",
                    placeholder: "000000"
                  }, null, 512), [
                    [_vModelText, verifying.value]
                  ]),
                  _createElementVNode("button", {
                    type: "submit",
                    class: "wg-primary",
                    disabled: isDisabled.value || !/^[0-9]{6}$/.test(verifying.value)
                  }, "确认验证", 8, _hoisted_39)
                ], 32)) : login.value.active ? (_openBlock(), _createElementBlock("div", _hoisted_40, [
                  _createVNode(_sfc_main$4, {
                    name: "clock",
                    size: 32
                  }),
                  _createTextVNode(_toDisplayString(login.value.state === "WAIT_CONFIRM" ? "已扫码，请在手机上确认登录。" : "正在确认登录状态…"), 1)
                ])) : _createCommentVNode("", true),
                login.value.message ? (_openBlock(), _createElementBlock("p", _hoisted_41, _toDisplayString(login.value.message), 1)) : _createCommentVNode("", true),
                _createElementVNode("div", _hoisted_42, [
                  !login.value.active ? (_openBlock(), _createElementBlock("button", {
                    key: 0,
                    type: "button",
                    class: "wg-primary",
                    disabled: isDisabled.value,
                    onClick: _cache[12] || (_cache[12] = ($event) => act("login"))
                  }, [
                    _createVNode(_sfc_main$4, { name: "qr" }),
                    _createTextVNode(_toDisplayString(login.value.valid ? "重新登录" : "扫码登录"), 1)
                  ], 8, _hoisted_43)) : _createCommentVNode("", true),
                  login.value.state === "WAIT_SCAN" ? (_openBlock(), _createElementBlock("button", {
                    key: 1,
                    type: "button",
                    disabled: isDisabled.value,
                    onClick: _cache[13] || (_cache[13] = ($event) => act("qr"))
                  }, "刷新并推送", 8, _hoisted_44)) : _createCommentVNode("", true),
                  login.value.active ? (_openBlock(), _createElementBlock("button", {
                    key: 2,
                    type: "button",
                    disabled: isDisabled.value,
                    onClick: _cache[14] || (_cache[14] = ($event) => act("cancel"))
                  }, "取消登录", 8, _hoisted_45)) : (_openBlock(), _createElementBlock("button", {
                    key: 3,
                    type: "button",
                    disabled: isDisabled.value,
                    onClick: _cache[15] || (_cache[15] = ($event) => act("check"))
                  }, "检查登录", 8, _hoisted_46)),
                  login.value.valid && !login.value.active ? (_openBlock(), _createElementBlock("button", {
                    key: 4,
                    type: "button",
                    class: "wg-danger",
                    disabled: isDisabled.value,
                    onClick: _cache[16] || (_cache[16] = ($event) => act("logout"))
                  }, "退出登录", 8, _hoisted_47)) : _createCommentVNode("", true)
                ])
              ]),
              _cache[47] || (_cache[47] = _createElementVNode("p", { class: "wg-hint" }, "两个扫码入口共用当前会话。手机确认与短信验证期间暂停换码和 CookieCloud 替换。退出后可手动扫码或同步 CookieCloud 恢复。", -1))
            ], 64)) : current.value === "应用管理" ? (_openBlock(), _createElementBlock(_Fragment, { key: 3 }, [
              _createElementVNode("div", _hoisted_48, [
                _createElementVNode("h3", null, "已管理应用 · " + _toDisplayString(managed.value.length), 1),
                _createElementVNode("button", {
                  class: "wg-link",
                  type: "button",
                  onClick: _cache[17] || (_cache[17] = ($event) => emit("switch"))
                }, [
                  _cache[48] || (_cache[48] = _createTextVNode("配置应用 ", -1)),
                  _createVNode(_sfc_main$4, { name: "arrow" })
                ])
              ]),
              _createElementVNode("div", _hoisted_49, [
                _createElementVNode("button", {
                  type: "button",
                  disabled: isDisabled.value || !login.value?.valid,
                  onClick: _cache[18] || (_cache[18] = ($event) => act("discover"))
                }, "获取应用", 8, _hoisted_50),
                _createElementVNode("button", {
                  type: "button",
                  disabled: isDisabled.value || !!ipProgress.value || !login.value?.valid || !managed.value.length,
                  onClick: _cache[19] || (_cache[19] = ($event) => act("preview"))
                }, "更新预览", 8, _hoisted_51),
                _createElementVNode("button", {
                  type: "button",
                  class: "wg-primary",
                  disabled: isDisabled.value || !!ipProgress.value || !managed.value.length,
                  onClick: _cache[20] || (_cache[20] = ($event) => act("ip"))
                }, _toDisplayString(ipProgress.value ? "处理中…" : "同步 IP"), 9, _hoisted_52)
              ]),
              ipError.value ? (_openBlock(), _createElementBlock("p", _hoisted_53, _toDisplayString(ipError.value), 1)) : _createCommentVNode("", true),
              _createVNode(_sfc_main$3, {
                progress: ipProgress.value,
                result: status.value.ip_result,
                onLogs: showIpLogs
              }, null, 8, ["progress", "result"]),
              _cache[57] || (_cache[57] = _createElementVNode("p", { class: "wg-hint" }, "逐个核对企微白名单。已包含当前公网 IP 时跳过，缺少时才更新并回读。展开应用查看最近一次比对结果。", -1)),
              !managed.value.length ? (_openBlock(), _createElementBlock("p", _hoisted_54, "在插件配置的「应用管理」中勾选要维护的应用。")) : _createCommentVNode("", true),
              (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(managed.value, ([id, app]) => {
                return _openBlock(), _createElementBlock("details", {
                  key: id,
                  class: "wg-panel"
                }, [
                  _createElementVNode("summary", null, [
                    _createElementVNode("span", null, [
                      _createTextVNode(_toDisplayString(app.name || id) + " ", 1),
                      app.name ? (_openBlock(), _createElementBlock("small", _hoisted_55, _toDisplayString(id), 1)) : _createCommentVNode("", true)
                    ]),
                    _createElementVNode("span", {
                      class: _normalizeClass(["wg-badge", app.pending === false ? "ok" : "wait"])
                    }, _toDisplayString(app.pending === false ? "已同步" : "待同步"), 3)
                  ]),
                  app.error || app.preview_error ? (_openBlock(), _createElementBlock("p", _hoisted_56, _toDisplayString(app.preview_error || app.error), 1)) : _createCommentVNode("", true),
                  _createElementVNode("dl", _hoisted_57, [
                    _cache[49] || (_cache[49] = _createElementVNode("dt", null, "管理 ID", -1)),
                    _createElementVNode("dd", null, _toDisplayString(app.app_id || "—"), 1),
                    _cache[50] || (_cache[50] = _createElementVNode("dt", null, "上次同步", -1)),
                    _createElementVNode("dd", null, _toDisplayString(app.decision || "尚未比对"), 1),
                    _cache[51] || (_cache[51] = _createElementVNode("dt", null, "管理的地址", -1)),
                    _createElementVNode("dd", null, _toDisplayString(app.owned || "未认领"), 1),
                    _cache[52] || (_cache[52] = _createElementVNode("dt", null, "当前列表", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(addresses)(app.current)), 1),
                    _cache[53] || (_cache[53] = _createElementVNode("dt", null, "更新预览", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(addresses)(app.preview)), 1),
                    _cache[54] || (_cache[54] = _createElementVNode("dt", null, "上次写入前", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(addresses)(app.before)), 1),
                    _cache[55] || (_cache[55] = _createElementVNode("dt", null, "写入后回读", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(addresses)(app.after)), 1),
                    _cache[56] || (_cache[56] = _createElementVNode("dt", null, "最近确认", -1)),
                    _createElementVNode("dd", null, _toDisplayString(_unref(stamp)(app.verified_at, true)), 1)
                  ]),
                  _createElementVNode("button", {
                    type: "button",
                    disabled: isDisabled.value || !!ipProgress.value,
                    onClick: ($event) => act("retry", id)
                  }, "单独重试", 8, _hoisted_58)
                ]);
              }), 128))
            ], 64)) : current.value === "运行记录" ? (_openBlock(), _createElementBlock(_Fragment, { key: 4 }, [
              _createElementVNode("div", _hoisted_59, [
                _createElementVNode("h3", null, "运行记录 · " + _toDisplayString(logs.value.length), 1),
                _withDirectives(_createElementVNode("select", {
                  "onUpdate:modelValue": _cache[21] || (_cache[21] = ($event) => filter.value = $event),
                  "aria-label": "筛选运行记录"
                }, [
                  (_openBlock(), _createElementBlock(_Fragment, null, _renderList(["全部", "异常", "企微", "登录", "IP", "CookieCloud"], (s) => {
                    return _createElementVNode("option", { key: s }, _toDisplayString(s), 1);
                  }), 64))
                ], 512), [
                  [_vModelSelect, filter.value]
                ])
              ]),
              !logs.value.length ? (_openBlock(), _createElementBlock("p", _hoisted_60, "暂无匹配的记录")) : _createCommentVNode("", true),
              (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(logs.value, (row, i) => {
                return _openBlock(), _createElementBlock("div", {
                  key: i,
                  class: "wg-log"
                }, [
                  _createElementVNode("div", _hoisted_61, [
                    _createElementVNode("i", {
                      class: _normalizeClass(row.level === "info" ? "ok" : "wait")
                    }, null, 2),
                    _createElementVNode("b", null, _toDisplayString(row.kind), 1),
                    _createElementVNode("time", null, _toDisplayString(_unref(stamp)(row.at, true)), 1)
                  ]),
                  _createElementVNode("p", null, _toDisplayString(row.message), 1)
                ]);
              }), 128))
            ], 64)) : ["CookieCloud", "通知设置", "高级设置"].includes(current.value) ? (_openBlock(), _createElementBlock("div", _hoisted_62, [
              _createElementVNode("div", _hoisted_63, [
                _createElementVNode("h3", null, _toDisplayString(current.value), 1),
                _createElementVNode("button", {
                  class: "wg-link",
                  onClick: _cache[22] || (_cache[22] = ($event) => emit("switch"))
                }, [
                  _cache[58] || (_cache[58] = _createTextVNode("打开配置 ", -1)),
                  _createVNode(_sfc_main$4, { name: "arrow" })
                ])
              ]),
              current.value === "CookieCloud" ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                _createVNode(_sfc_main$5, { status: status.value }, null, 8, ["status"]),
                _createElementVNode("div", _hoisted_64, [
                  _createElementVNode("button", {
                    disabled: isDisabled.value || !status.value.cloud_enabled || login.value?.active,
                    onClick: _cache[23] || (_cache[23] = ($event) => act("test_cloud"))
                  }, "测试连接", 8, _hoisted_65),
                  _createElementVNode("button", {
                    class: "wg-primary",
                    disabled: isDisabled.value || !status.value.cloud_enabled || login.value?.active,
                    onClick: _cache[24] || (_cache[24] = ($event) => act("sync"))
                  }, "立即同步", 8, _hoisted_66)
                ])
              ], 64)) : current.value === "通知设置" ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
                _createElementVNode("div", _hoisted_67, [
                  _cache[60] || (_cache[60] = _createElementVNode("b", null, "企微应用", -1)),
                  _createElementVNode("button", {
                    class: "wg-link",
                    onClick: _cache[25] || (_cache[25] = ($event) => {
                      filter.value = "企微";
                      select("运行记录");
                    })
                  }, [
                    _cache[59] || (_cache[59] = _createTextVNode("查看企微记录 ", -1)),
                    _createVNode(_sfc_main$4, { name: "arrow" })
                  ])
                ]),
                _createElementVNode("p", null, _toDisplayString(status.value.wechat_configured ? status.value.health?.wechat || "等待首次发送" : "请先配置企微消息来源和管理员 UserID"), 1),
                status.value.wechat_issue ? (_openBlock(), _createElementBlock("p", _hoisted_68, _toDisplayString(status.value.wechat_issue), 1)) : _createCommentVNode("", true),
                lastReply.value ? (_openBlock(), _createElementBlock("div", _hoisted_69, [
                  _createElementVNode("div", _hoisted_70, [
                    _createElementVNode("i", {
                      class: _normalizeClass(lastReply.value.level === "info" ? "ok" : "wait")
                    }, null, 2),
                    _cache[61] || (_cache[61] = _createElementVNode("b", null, "最近指令回复", -1)),
                    _createElementVNode("time", null, _toDisplayString(_unref(stamp)(lastReply.value.at, true)), 1)
                  ]),
                  _createElementVNode("p", null, _toDisplayString(lastReply.value.message), 1)
                ])) : _createCommentVNode("", true),
                _createElementVNode("p", _hoisted_71, "在企微应用发送 " + _toDisplayString(_unref(statusCommand)) + " 测试收发。这里显示接口回执，手机收件情况请在应用内确认。", 1),
                _createElementVNode("div", _hoisted_72, [
                  _cache[62] || (_cache[62] = _createElementVNode("b", null, "PushPlus", -1)),
                  _createElementVNode("button", {
                    disabled: isDisabled.value || !status.value.push_enabled,
                    onClick: _cache[26] || (_cache[26] = ($event) => act("test"))
                  }, "测试 PushPlus", 8, _hoisted_73)
                ]),
                _createElementVNode("p", null, _toDisplayString(status.value.push_enabled ? status.value.health?.push || "待测试" : "未开启"), 1),
                _cache[63] || (_cache[63] = _createElementVNode("p", { class: "wg-hint" }, "企微发送失败时转个人 PushPlus。可信 IP 与后台登录同时失效时，提醒扫码登录。备用推送失败请查看 MP 站内消息。", -1))
              ], 64)) : (_openBlock(), _createElementBlock("p", _hoisted_74, "点击「打开配置」，进入高级设置检测公网 IP、恢复国内默认查询源或调整任务周期。"))
            ])) : _createCommentVNode("", true)
          ], 64)) : _createCommentVNode("", true),
          __props.configMode && __props.initial ? (_openBlock(), _createBlock(_sfc_main$1, {
            key: 5,
            api: __props.api,
            initial: __props.initial,
            status: status.value,
            current: current.value,
            busy: isDisabled.value,
            onSelect: select,
            onAction: act,
            onSave: _cache[27] || (_cache[27] = ($event) => emit("save", $event)),
            onSwitch: _cache[28] || (_cache[28] = ($event) => emit("switch"))
          }, null, 8, ["api", "initial", "status", "current", "busy"])) : _createCommentVNode("", true)
        ], 512)
      ]);
    };
  }
});

export { _sfc_main as _ };
