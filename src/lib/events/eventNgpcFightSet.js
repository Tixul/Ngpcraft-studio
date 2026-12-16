/*
 * NgpCraft (NGPC only): change the energy, the gauge or the clock of the fight
 * of a FIGHTING scene, at its next tick. An energy of 0 is a K.O.
 * Compiled by the NgpCraft V3 (ngpcraft-v3/ngpcraft/fighting.py SETTABLE).
 */
const l10n = require("../helpers/l10n").default;

const id = "EVENT_NGPC_FIGHT_SET";
const groups = ["EVENT_GROUP_NGPC", "EVENT_GROUP_ENGINE_FIELDS"];

const options = [
  ["fight_energy1", l10n("FIELD_NGPC_FIGHT_INFO_ENERGY1")],
  ["fight_energy2", l10n("FIELD_NGPC_FIGHT_INFO_ENERGY2")],
  ["fight_gauge1", l10n("FIELD_NGPC_FIGHT_INFO_GAUGE1")],
  ["fight_gauge2", l10n("FIELD_NGPC_FIGHT_INFO_GAUGE2")],
  ["fight_clock", l10n("FIELD_NGPC_FIGHT_INFO_CLOCK")],
];

const operations = [
  ["set", "="],
  ["add", "+="],
  ["sub", "-="],
];

const find = (list, value) =>
  (list.find(([key]) => key === value) || list[0])[1];

const autoLabel = (fetchArg, input) =>
  l10n("EVENT_NGPC_FIGHT_SET_LABEL", {
    info: find(options, input.info),
    operation: find(operations, input.operation),
    value: fetchArg("value"),
  });

const fields = [
  {
    key: "info",
    label: l10n("FIELD_NGPC_FIGHT_INFO"),
    type: "select",
    defaultValue: "fight_energy1",
    options,
  },
  {
    type: "group",
    wrapItems: true,
    fields: [
      {
        key: "operation",
        label: l10n("FIELD_OPERATION"),
        type: "select",
        defaultValue: "set",
        options: operations,
        width: "50%",
      },
      {
        key: "value",
        label: l10n("FIELD_VALUE"),
        type: "value",
        min: 0,
        max: 100,
        width: "50%",
        defaultValue: {
          type: "number",
          value: 100,
        },
      },
    ],
  },
];

// GB Studio's own builder has no fight: the V3 compiles this event.
const compile = (input, helpers) => {
  const { _addComment } = helpers;
  _addComment(`NGPC Fight ${input.info} (NgpCraft V3 only)`);
};

module.exports = {
  id,
  description: l10n("EVENT_NGPC_FIGHT_SET_DESC"),
  autoLabel,
  groups,
  fields,
  compile,
  allowedBeforeInitFade: true,
};
