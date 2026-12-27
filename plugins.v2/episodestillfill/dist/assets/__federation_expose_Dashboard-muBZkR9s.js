import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { u as useStatus, _ as _sfc_main$1, a as _sfc_main$2 } from './panel-C7HuKUyk.js';

const {defineComponent:_defineComponent} = await importShared('vue');

const {createVNode:_createVNode,createTextVNode:_createTextVNode,createElementVNode:_createElementVNode,unref:_unref,toDisplayString:_toDisplayString,openBlock:_openBlock,createElementBlock:_createElementBlock,createCommentVNode:_createCommentVNode,createBlock:_createBlock} = await importShared('vue');

const _hoisted_1 = { class: "esf esf-widget" };
const _hoisted_2 = { class: "esf-row" };
const _hoisted_3 = {
  key: 0,
  role: "alert",
  class: "error"
};
const _hoisted_4 = { key: 2 };
const _sfc_main = /* @__PURE__ */ _defineComponent({
  ...{ inheritAttrs: false },
  __name: "Dashboard",
  props: {
    api: {},
    allowRefresh: { type: Boolean, default: true }
  },
  setup(__props) {
    const props = __props;
    const { state, fault, refresh } = useStatus(props.api, false, () => props.allowRefresh !== false);
    return (_ctx, _cache) => {
      return _openBlock(), _createElementBlock("section", _hoisted_1, [
        _createElementVNode("div", _hoisted_2, [
          _createElementVNode("h3", null, [
            _createVNode(_sfc_main$1, { name: "mark" }),
            _cache[1] || (_cache[1] = _createTextVNode("TMDB 智能补刮", -1))
          ]),
          _createElementVNode("button", {
            type: "button",
            class: "esf-btn icon",
            "aria-label": "刷新状态",
            onClick: _cache[0] || (_cache[0] = //@ts-ignore
            (...args) => _unref(refresh) && _unref(refresh)(...args))
          }, [
            _createVNode(_sfc_main$1, { name: "refresh" })
          ])
        ]),
        _unref(fault) ? (_openBlock(), _createElementBlock("div", _hoisted_3, _toDisplayString(_unref(fault)), 1)) : _createCommentVNode("", true),
        _unref(state) ? (_openBlock(), _createBlock(_sfc_main$2, {
          key: 1,
          state: _unref(state),
          compact: ""
        }, null, 8, ["state"])) : !_unref(fault) ? (_openBlock(), _createElementBlock("div", _hoisted_4, "正在读取状态…")) : _createCommentVNode("", true)
      ]);
    };
  }
});

export { _sfc_main as default };
