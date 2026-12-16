/*
 * NgpCraft (NGPC only): end the round of the fight of a FIGHTING scene, and say
 * who wins it. Compiled by the NgpCraft V3 (ngpcraft-v3/ngpcraft/fighting.py
 * WINNERS).
 */
const l10n = require("../helpers/l10n").default;

const id = "EVENT_NGPC_FIGHT_END_ROUND";
const groups = ["EVENT_GROUP_NGPC", "EVENT_GROUP_ENGINE_FIELDS"];

const options = [
  ["player1", l10n("FIELD_NGPC_FIGHT_WINNER_1")],
  ["player2", l10n("FIELD_NGPC_FIGHT_WINNER_2")],
  ["draw", l10n("FIELD_NGPC_FIGHT_WINNER_DRAW")],
  ["energy", l10n("FIELD_NGPC_FIGHT_WINNER_ENERGY")],
];

const autoLabel = (_, input) =>
  l10n("EVENT_NGPC_FIGHT_END_ROUND_LABEL", {
    winner: (options.find(([key]) => key === input.winner) || options[0])[1],
  });

const fields = [
  {
    key: "winner",
    label: l10n("FIELD_NGPC_FIGHT_WINNER"),
    type: "select",
    defaultValue: "player1",
    options,
  },
];

// GB Studio's own builder has no fight: the V3 compiles this event.
const compile = (input, helpers) => {
  const { _addComment } = helpers;
  _addComment(`NGPC Fight End Round ${input.winner} (NgpCraft V3 only)`);
};

module.exports = {
  id,
  description: l10n("EVENT_NGPC_FIGHT_END_ROUND_DESC"),
  autoLabel,
  groups,
  fields,
  compile,
  allowedBeforeInitFade: true,
};
