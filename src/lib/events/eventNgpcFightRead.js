/*
 * NgpCraft (NGPC only): store what happens in the fight of a FIGHTING scene in
 * a variable (the winner, the energy of a player...). The winner can still be
 * read in the next scene. Compiled by the NgpCraft V3
 * (ngpcraft-v3/ngpcraft/fighting.py INFO).
 */
const l10n = require("../helpers/l10n").default;

const id = "EVENT_NGPC_FIGHT_READ";
const groups = ["EVENT_GROUP_NGPC", "EVENT_GROUP_VARIABLES"];

const options = [
  ["fight_winner", l10n("FIELD_NGPC_FIGHT_INFO_WINNER")],
  ["fight_wins1", l10n("FIELD_NGPC_FIGHT_INFO_WINS1")],
  ["fight_wins2", l10n("FIELD_NGPC_FIGHT_INFO_WINS2")],
  ["fight_round_no", l10n("FIELD_NGPC_FIGHT_INFO_ROUND_NO")],
  ["fight_clock", l10n("FIELD_NGPC_FIGHT_INFO_CLOCK")],
  ["fight_energy1", l10n("FIELD_NGPC_FIGHT_INFO_ENERGY1")],
  ["fight_energy2", l10n("FIELD_NGPC_FIGHT_INFO_ENERGY2")],
  ["fight_gauge1", l10n("FIELD_NGPC_FIGHT_INFO_GAUGE1")],
  ["fight_gauge2", l10n("FIELD_NGPC_FIGHT_INFO_GAUGE2")],
  ["fight_who", l10n("FIELD_NGPC_FIGHT_INFO_WHO")],
  ["fight_move", l10n("FIELD_NGPC_FIGHT_INFO_MOVE")],
  ["fight_voice", l10n("FIELD_NGPC_FIGHT_INFO_VOICE")],
];

const autoLabel = (fetchArg, input) =>
  l10n("EVENT_NGPC_FIGHT_READ_LABEL", {
    variable: fetchArg("variable"),
    info: (options.find(([key]) => key === input.info) || options[0])[1],
  });

const fields = [
  {
    key: "info",
    label: l10n("FIELD_NGPC_FIGHT_INFO"),
    type: "select",
    defaultValue: "fight_winner",
    options,
  },
  {
    key: "variable",
    label: l10n("FIELD_VARIABLE"),
    type: "variable",
    defaultValue: "LAST_VARIABLE",
  },
];

// GB Studio's own builder has no fight: the V3 compiles this event.
const compile = (input, helpers) => {
  const { _addComment } = helpers;
  _addComment(`NGPC Store ${input.info} In Variable (NgpCraft V3 only)`);
};

module.exports = {
  id,
  description: l10n("EVENT_NGPC_FIGHT_READ_DESC"),
  autoLabel,
  groups,
  fields,
  compile,
  allowedBeforeInitFade: true,
};
