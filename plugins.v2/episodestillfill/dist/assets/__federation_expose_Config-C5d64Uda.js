import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { b as unwrap, r as root } from './panel-wQWAPsjp.js';
import { a as _export_sfc, _ as _sfc_main$2 } from './Shell.vue_vue_type_script_setup_true_lang-BzCxrr4Y.js';

const {defineComponent:_defineComponent$1} = await importShared('vue');

const {vModelCheckbox:_vModelCheckbox,createElementVNode:_createElementVNode$1,withDirectives:_withDirectives,createTextVNode:_createTextVNode$1,toDisplayString:_toDisplayString,normalizeClass:_normalizeClass,renderList:_renderList,Fragment:_Fragment,openBlock:_openBlock$1,createElementBlock:_createElementBlock$1,unref:_unref,createCommentVNode:_createCommentVNode,vModelText:_vModelText,vModelSelect:_vModelSelect,withModifiers:_withModifiers} = await importShared('vue');

const _hoisted_1$1 = { class: "pair" };
const _hoisted_2$1 = { class: "toggle" };
const _hoisted_3 = { class: "toggle" };
const _hoisted_4 = {
  key: 0,
  class: "libraries"
};
const _hoisted_5 = ["value"];
const _hoisted_6 = {
  key: 0,
  class: "warn"
};
const _hoisted_7 = { class: "field" };
const _hoisted_8 = { class: "pair" };
const _hoisted_9 = { class: "field" };
const _hoisted_10 = { class: "field" };
const _hoisted_11 = { class: "field" };
const _hoisted_12 = { class: "field" };
const _hoisted_13 = { class: "toggle" };
const _hoisted_14 = { class: "toggle" };
const _hoisted_15 = { class: "toggle" };
const _hoisted_16 = { class: "field" };
const _hoisted_17 = ["value"];
const _hoisted_18 = ["value"];
const _hoisted_19 = { class: "field" };
const _hoisted_20 = {
  key: 0,
  role: "alert"
};
const _hoisted_21 = { key: 1 };
const {reactive,ref: ref$1} = await importShared('vue');

const _sfc_main$1 = /* @__PURE__ */ _defineComponent$1({
  __name: "Settings",
  props: {
    initial: {}
  },
  emits: ["save"],
  setup(__props, { emit: __emit }) {
    const props = __props;
    const emit = __emit;
    const { _libraries: available, _servers: servers, ...saved } = props.initial;
    const model = reactive({
      ...saved,
      libraries: [...saved.libraries || []],
      paths: saved.paths || "",
      mapping: saved.mapping || "",
      server: saved.server || "",
      delay: Number(saved.delay),
      hours: Number(saved.hours)
    });
    const libraries = [.../* @__PURE__ */ new Set([...available || [], ...model.libraries])];
    const error = ref$1("");
    function validate() {
      if (!model.enabled) return "";
      const roots = [...model.libraries, ...model.paths.split(/\r?\n/)].map((s) => s.trim()).filter(Boolean);
      if (!roots.length) return "请选择媒体库，或填写整理后的目录或视频路径。";
      if (roots.some((p) => !p.startsWith("/") || p.includes("\0") || p.split("/").includes("..") || !p.split("/").some((part) => part && part !== ".")))
        return "请使用 MP 容器内的绝对路径，不能使用根目录或上级路径（..）。";
      if (!Number.isInteger(model.delay) || model.delay < 30 || model.delay > 3600)
        return "等待时间应为 30 至 3600 秒的整数。";
      if (!Number.isInteger(model.hours) || model.hours < 1 || model.hours > 720)
        return "全目录补漏间隔应为 1 至 720 小时的整数。";
      const seen = /* @__PURE__ */ new Set();
      for (const [index, line] of model.mapping.split(/\r?\n/).entries()) {
        if (!line.trim()) continue;
        const [source, target, extra] = line.split("=>").map((part) => part.trim());
        if (extra != null || line.includes("\0") || !source.startsWith("/") || source.split("/").includes("..") || !target || !/^(?:\/|[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+)/.test(target) || target.split(/[\\/]/).includes(".."))
          return `路径映射第 ${index + 1} 行需填写两个绝对路径，以 => 分隔。`;
        const key = source.split("/").filter((p) => p && p !== ".").join("/");
        if (seen.has(key)) return `路径映射第 ${index + 1} 行的 MP 目录重复。`;
        seen.add(key);
      }
      return "";
    }
    function save() {
      error.value = validate();
      if (!error.value) emit("save", { ...model, libraries: [...model.libraries] });
    }
    return (_ctx, _cache) => {
      return _openBlock$1(), _createElementBlock$1("form", {
        class: "esf-settings",
        novalidate: "",
        onSubmit: _withModifiers(save, ["prevent"]),
        onInput: _cache[13] || (_cache[13] = ($event) => error.value = "")
      }, [
        _createElementVNode$1("section", _hoisted_1$1, [
          _createElementVNode$1("label", _hoisted_2$1, [
            _withDirectives(_createElementVNode$1("input", {
              "onUpdate:modelValue": _cache[0] || (_cache[0] = ($event) => model.enabled = $event),
              type: "checkbox",
              role: "switch"
            }, null, 512), [
              [_vModelCheckbox, model.enabled]
            ]),
            _cache[14] || (_cache[14] = _createElementVNode$1("span", null, [
              _createTextVNode$1("启用插件"),
              _createElementVNode$1("small", null, "等待 MoviePilot 先刮削，只补缺失文件。")
            ], -1))
          ]),
          _createElementVNode$1("label", _hoisted_3, [
            _withDirectives(_createElementVNode$1("input", {
              "onUpdate:modelValue": _cache[1] || (_cache[1] = ($event) => model.preview = $event),
              "true-value": false,
              "false-value": true,
              type: "checkbox",
              role: "switch"
            }, null, 512), [
              [_vModelCheckbox, model.preview]
            ]),
            _createElementVNode$1("span", null, [
              _cache[15] || (_cache[15] = _createTextVNode$1("自动补刮", -1)),
              _createElementVNode$1("small", {
                class: _normalizeClass({ warn: !model.preview })
              }, _toDisplayString(model.preview ? "后台只检查并记日志。仍可在扫描结果中手动补刮。" : "入库复查和定时检查会自动写入缺失文件。手动扫描始终只读。"), 3)
            ])
          ])
        ]),
        _createElementVNode$1("section", null, [
          _cache[17] || (_cache[17] = _createElementVNode$1("h3", null, [
            _createTextVNode$1("媒体库 "),
            _createElementVNode$1("small", null, "选择 MP 本地媒体库或手填，两个来源合并检查。")
          ], -1)),
          libraries.length ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_4, [
            (_openBlock$1(), _createElementBlock$1(_Fragment, null, _renderList(libraries, (path) => {
              return _createElementVNode$1("label", { key: path }, [
                _withDirectives(_createElementVNode$1("input", {
                  "onUpdate:modelValue": _cache[2] || (_cache[2] = ($event) => model.libraries = $event),
                  type: "checkbox",
                  value: path
                }, null, 8, _hoisted_5), [
                  [_vModelCheckbox, model.libraries]
                ]),
                _createElementVNode$1("span", null, [
                  _createTextVNode$1(_toDisplayString(path) + " ", 1),
                  !_unref(available)?.includes(path) ? (_openBlock$1(), _createElementBlock$1("small", _hoisted_6, "未在 MP 中列出")) : _createCommentVNode("", true)
                ])
              ]);
            }), 64))
          ])) : _createCommentVNode("", true),
          _createElementVNode$1("label", _hoisted_7, [
            _cache[16] || (_cache[16] = _createTextVNode$1("整理后的目录或视频（MP 容器内绝对路径，每行一个） ", -1)),
            _withDirectives(_createElementVNode$1("textarea", {
              "onUpdate:modelValue": _cache[3] || (_cache[3] = ($event) => model.paths = $event),
              rows: "2",
              spellcheck: "false",
              placeholder: "/library/电视剧\n/library/电影"
            }, null, 512), [
              [_vModelText, model.paths]
            ])
          ])
        ]),
        _createElementVNode$1("section", null, [
          _cache[27] || (_cache[27] = _createElementVNode$1("h3", null, "补刮与监控", -1)),
          _createElementVNode$1("div", _hoisted_8, [
            _createElementVNode$1("label", _hoisted_9, [
              _cache[19] || (_cache[19] = _createTextVNode$1("补刮范围 ", -1)),
              _withDirectives(_createElementVNode$1("select", {
                "onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => model.scope = $event)
              }, [..._cache[18] || (_cache[18] = [
                _createElementVNode$1("option", { value: "all" }, "电影和电视剧 · 图片与 NFO", -1),
                _createElementVNode$1("option", { value: "images" }, "电影和电视剧 · 仅图片", -1),
                _createElementVNode$1("option", { value: "episode" }, "仅单集补图（旧版）", -1)
              ])], 512), [
                [_vModelSelect, model.scope]
              ])
            ]),
            _createElementVNode$1("label", _hoisted_10, [
              _cache[21] || (_cache[21] = _createTextVNode$1("目录监控 ", -1)),
              _withDirectives(_createElementVNode$1("select", {
                "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => model.watch = $event)
              }, [..._cache[20] || (_cache[20] = [
                _createElementVNode$1("option", { value: "auto" }, "自动（本地监听、网络挂载轮询）", -1),
                _createElementVNode$1("option", { value: "poll" }, "兼容轮询（30 秒）", -1),
                _createElementVNode$1("option", { value: "off" }, "关闭目录监控", -1)
              ])], 512), [
                [_vModelSelect, model.watch]
              ])
            ]),
            _createElementVNode$1("label", _hoisted_11, [
              _cache[22] || (_cache[22] = _createTextVNode$1("变更稳定后等待（秒） ", -1)),
              _withDirectives(_createElementVNode$1("input", {
                "onUpdate:modelValue": _cache[6] || (_cache[6] = ($event) => model.delay = $event),
                type: "number",
                min: "30",
                max: "3600"
              }, null, 512), [
                [
                  _vModelText,
                  model.delay,
                  void 0,
                  { number: true }
                ]
              ])
            ]),
            _createElementVNode$1("label", _hoisted_12, [
              _cache[23] || (_cache[23] = _createTextVNode$1("全目录补漏间隔（小时） ", -1)),
              _withDirectives(_createElementVNode$1("input", {
                "onUpdate:modelValue": _cache[7] || (_cache[7] = ($event) => model.hours = $event),
                type: "number",
                min: "1",
                max: "720"
              }, null, 512), [
                [
                  _vModelText,
                  model.hours,
                  void 0,
                  { number: true }
                ]
              ])
            ]),
            _createElementVNode$1("label", _hoisted_13, [
              _withDirectives(_createElementVNode$1("input", {
                "onUpdate:modelValue": _cache[8] || (_cache[8] = ($event) => model.auto = $event),
                type: "checkbox",
                role: "switch"
              }, null, 512), [
                [_vModelCheckbox, model.auto]
              ]),
              _cache[24] || (_cache[24] = _createElementVNode$1("span", null, [
                _createTextVNode$1("接收 MP 入库与刮削事件"),
                _createElementVNode$1("small", null, "与目录监控独立，重复事件自动合并。")
              ], -1))
            ]),
            _createElementVNode$1("label", _hoisted_14, [
              _withDirectives(_createElementVNode$1("input", {
                "onUpdate:modelValue": _cache[9] || (_cache[9] = ($event) => model.respect = $event),
                type: "checkbox",
                role: "switch"
              }, null, 512), [
                [_vModelCheckbox, model.respect]
              ]),
              _cache[25] || (_cache[25] = _createElementVNode$1("span", null, [
                _createTextVNode$1("遵循 MP 目录和分项刮削开关"),
                _createElementVNode$1("small", null, "跳过 MP 明确禁用的目录和项目。")
              ], -1))
            ])
          ]),
          _createElementVNode$1("label", _hoisted_15, [
            _withDirectives(_createElementVNode$1("input", {
              "onUpdate:modelValue": _cache[10] || (_cache[10] = ($event) => model.strict = $event),
              type: "checkbox",
              role: "switch"
            }, null, 512), [
              [_vModelCheckbox, model.strict]
            ]),
            _cache[26] || (_cache[26] = _createElementVNode$1("span", null, [
              _createTextVNode$1("电视剧必须核对单集 ID"),
              _createElementVNode$1("small", null, "使用过剧集组时建议开启。缺少单集 NFO 或其中的 TMDB ID 时会跳过该集。")
            ], -1))
          ])
        ]),
        _createElementVNode$1("section", null, [
          _cache[31] || (_cache[31] = _createElementVNode$1("h3", null, [
            _createTextVNode$1("Jellyfin "),
            _createElementVNode$1("small", null, "只通知发生变化的路径，不触发整库扫描。")
          ], -1)),
          _createElementVNode$1("label", _hoisted_16, [
            _cache[29] || (_cache[29] = _createTextVNode$1("补刮成功后通知 ", -1)),
            _withDirectives(_createElementVNode$1("select", {
              "onUpdate:modelValue": _cache[11] || (_cache[11] = ($event) => model.server = $event)
            }, [
              _cache[28] || (_cache[28] = _createElementVNode$1("option", { value: "" }, "不通知", -1)),
              (_openBlock$1(true), _createElementBlock$1(_Fragment, null, _renderList(_unref(servers), (server) => {
                return _openBlock$1(), _createElementBlock$1("option", {
                  key: server,
                  value: server
                }, _toDisplayString(server), 9, _hoisted_17);
              }), 128)),
              saved.server && !_unref(servers)?.includes(saved.server) ? (_openBlock$1(), _createElementBlock$1("option", {
                key: 0,
                value: saved.server
              }, _toDisplayString(saved.server) + "（未在 MP 中启用） ", 9, _hoisted_18)) : _createCommentVNode("", true)
            ], 512), [
              [_vModelSelect, model.server]
            ])
          ]),
          _createElementVNode$1("label", _hoisted_19, [
            _cache[30] || (_cache[30] = _createTextVNode$1("路径映射：MP 目录 => Jellyfin 目录（每行一条，路径相同留空） ", -1)),
            _withDirectives(_createElementVNode$1("textarea", {
              "onUpdate:modelValue": _cache[12] || (_cache[12] = ($event) => model.mapping = $event),
              rows: "2",
              spellcheck: "false",
              placeholder: "/library => /media"
            }, null, 512), [
              [_vModelText, model.mapping]
            ])
          ])
        ]),
        _createElementVNode$1("footer", null, [
          error.value ? (_openBlock$1(), _createElementBlock$1("span", _hoisted_20, _toDisplayString(error.value), 1)) : (_openBlock$1(), _createElementBlock$1("small", _hoisted_21, "保存会重载插件，清空扫描结果及待复查队列。")),
          _cache[32] || (_cache[32] = _createElementVNode$1("button", {
            class: "esf-btn primary",
            type: "submit"
          }, "保存配置", -1))
        ])
      ], 32);
    };
  }
});

const Settings = /* @__PURE__ */ _export_sfc(_sfc_main$1, [["__scopeId", "data-v-17761c08"]]);

const {defineComponent:_defineComponent} = await importShared('vue');

const {openBlock:_openBlock,createBlock:_createBlock,createElementVNode:_createElementVNode,createTextVNode:_createTextVNode,createElementBlock:_createElementBlock,withCtx:_withCtx} = await importShared('vue');

const _hoisted_1 = {
  key: 1,
  class: "esf-alert"
};
const _hoisted_2 = {
  key: 2,
  class: "esf-empty"
};
const {onMounted,ref} = await importShared('vue');
const _sfc_main = /* @__PURE__ */ _defineComponent({
  ...{ inheritAttrs: false },
  __name: "Config",
  props: {
    api: {},
    initialConfig: {}
  },
  emits: ["switch", "close", "save", "layout"],
  setup(__props, { emit: __emit }) {
    const props = __props;
    const emit = __emit;
    const initial = ref();
    const fault = ref(false);
    async function load() {
      fault.value = false;
      const saved = props.initialConfig;
      if (Array.isArray(saved?._libraries) && Array.isArray(saved?._servers)) {
        initial.value = saved;
        return;
      }
      try {
        const defaults = unwrap(await props.api.get(root + "/defaults"));
        if (!Array.isArray(defaults?._libraries) || !Array.isArray(defaults?._servers)) throw Error();
        const legacy = saved && Object.keys(saved).length && !("scope" in saved) ? { scope: "episode", watch: "off", respect: false } : {};
        initial.value = { ...defaults, ...legacy, ...saved };
      } catch {
        fault.value = true;
      }
    }
    onMounted(() => {
      emit("layout", { maxWidth: "58rem" });
      void load();
    });
    return (_ctx, _cache) => {
      return _openBlock(), _createBlock(_sfc_main$2, {
        api: __props.api,
        settings: "",
        "show-switch": "",
        onSwitch: _cache[1] || (_cache[1] = ($event) => emit("switch")),
        onClose: _cache[2] || (_cache[2] = ($event) => emit("close"))
      }, {
        default: _withCtx(() => [
          initial.value ? (_openBlock(), _createBlock(Settings, {
            key: 0,
            initial: initial.value,
            onSave: _cache[0] || (_cache[0] = ($event) => emit("save", $event))
          }, null, 8, ["initial"])) : fault.value ? (_openBlock(), _createElementBlock("div", _hoisted_1, [
            _cache[3] || (_cache[3] = _createTextVNode("读取配置选项失败。", -1)),
            _createElementVNode("button", {
              class: "esf-btn",
              type: "button",
              onClick: load
            }, "重试")
          ])) : (_openBlock(), _createElementBlock("div", _hoisted_2, "正在读取配置…"))
        ]),
        _: 1
      }, 8, ["api"]);
    };
  }
});

export { _sfc_main as default };
