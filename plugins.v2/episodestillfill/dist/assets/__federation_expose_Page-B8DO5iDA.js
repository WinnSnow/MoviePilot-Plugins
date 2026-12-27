import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _sfc_main$1 } from './Shell.vue_vue_type_script_setup_true_lang-BzCxrr4Y.js';

const {defineComponent:_defineComponent} = await importShared('vue');

const {openBlock:_openBlock,createBlock:_createBlock} = await importShared('vue');
const _sfc_main = /* @__PURE__ */ _defineComponent({
  ...{ inheritAttrs: false },
  __name: "Page",
  props: {
    api: {},
    show_switch: { type: Boolean, default: true }
  },
  emits: ["switch", "close"],
  setup(__props) {
    return (_ctx, _cache) => {
      return _openBlock(), _createBlock(_sfc_main$1, {
        api: __props.api,
        "show-switch": __props.show_switch,
        onSwitch: _cache[0] || (_cache[0] = ($event) => _ctx.$emit("switch")),
        onClose: _cache[1] || (_cache[1] = ($event) => _ctx.$emit("close"))
      }, null, 8, ["api", "show-switch"]);
    };
  }
});

export { _sfc_main as default };
