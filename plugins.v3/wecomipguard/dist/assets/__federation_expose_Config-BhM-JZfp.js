import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { _ as _sfc_main$1 } from './Console.vue_vue_type_script_setup_true_lang-CN5IJC-D.js';

const {defineComponent:_defineComponent} = await importShared('vue');

const {openBlock:_openBlock,createBlock:_createBlock} = await importShared('vue');
const _sfc_main = /* @__PURE__ */ _defineComponent({
  ...{ inheritAttrs: false },
  __name: "Config",
  props: {
    api: {},
    initialConfig: {}
  },
  emits: ["save", "close", "switch", "layout"],
  setup(__props) {
    return (_ctx, _cache) => {
      return _openBlock(), _createBlock(_sfc_main$1, {
        api: __props.api,
        initial: __props.initialConfig,
        "config-mode": "",
        onSave: _cache[0] || (_cache[0] = ($event) => _ctx.$emit("save", $event)),
        onClose: _cache[1] || (_cache[1] = ($event) => _ctx.$emit("close")),
        onSwitch: _cache[2] || (_cache[2] = ($event) => _ctx.$emit("switch")),
        onLayout: _cache[3] || (_cache[3] = ($event) => _ctx.$emit("layout", $event))
      }, null, 8, ["api", "initial"]);
    };
  }
});

export { _sfc_main as default };
