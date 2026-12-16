/*
 * NgpCraft (NGPC only): remove a script attached by "NGPC: When In The Fight".
 * Compiled by the NgpCraft V3 (ngpcraft-v3/ngpcraft/fighting.py EVENTS).
 */
const l10n = require("../helpers/l10n").default;

const id = "EVENT_NGPC_FIGHT_SCRIPT_REMOVE";
const groups = ["EVENT_GROUP_NGPC", "EVENT_GROUP_ENGINE_FIELDS"];

const options = [
  ["attack", l10n("FIELD_NGPC_FIGHT_ON_ATTACK")],
  ["hit", l10n("FIELD_NGPC_FIGHT_ON_HIT")],
  ["guard", l10n("FIELD_NGPC_FIGHT_ON_GUARD")],
  ["throw", l10n("FIELD_NGPC_FIGHT_ON_THROW")],
  ["shot", l10n("FIELD_NGPC_FIGHT_ON_SHOT")],
  ["special", l10n("FIELD_NGPC_FIGHT_ON_SPECIAL")],
  ["super", l10n("FIELD_NGPC_FIGHT_ON_SUPER")],
  ["voice", l10n("FIELD_NGPC_FIGHT_ON_VOICE")],
  ["parry", l10n("FIELD_NGPC_FIGHT_ON_PARRY")],
  ["roundStart", l10n("FIELD_NGPC_FIGHT_ON_ROUND_START")],
  ["fightStart", l10n("FIELD_NGPC_FIGHT_ON_FIGHT_START")],
  ["ko", l10n("FIELD_NGPC_FIGHT_ON_KO")],
  ["timeUp", l10n("FIELD_NGPC_FIGHT_ON_TIME_UP")],
  ["roundEnd", l10n("FIELD_NGPC_FIGHT_ON_ROUND_END")],
  ["matchEnd", l10n("FIELD_NGPC_FIGHT_ON_MATCH_END")],
];

const autoLabel = (_, input) =>
  l10n("EVENT_NGPC_FIGHT_SCRIPT_REMOVE_LABEL", {
    event: (options.find(([key]) => key === input.event) || options[0])[1],
  });

const fields = [
  {
    key: "event",
    label: l10n("FIELD_EVENT"),
    type: "select",
    defaultValue: "matchEnd",
    options,
  },
];

// GB Studio's own builder has no fight: the V3 compiles this event.
const compile = (input, helpers) => {
  const { _addComment } = helpers;
  _addComment(`NGPC Remove Fight Script ${input.event} (NgpCraft V3 only)`);
};

module.exports = {
  id,
  description: l10n("EVENT_NGPC_FIGHT_SCRIPT_REMOVE_DESC"),
  autoLabel,
  groups,
  sceneTypes: ["FIGHTING"],
  fields,
  compile,
  allowedBeforeInitFade: true,
};
