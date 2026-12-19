/*
 * NgpCraft: the scripts of the special moves (state 44 + n) and the poses
 * (ends of rounds, entrance, taunt, guard counter): one order a line, checked
 * by the V3 when the game is built (FIGHTING.md "Les scripts des coups spéciaux").
 * And the habits of the computer (FightAiRule).
 */
import React, { useState } from "react";
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import {
  AI_KEYS,
  AI_KINDS,
  AI_WHEN,
  FighterRecord,
  POSES_MAX,
  SCRIPTS_MAX,
} from "shared/lib/ngpcraft/fighterData";
import { FormContainer, FormRow } from "ui/form/layout/FormLayout";
import { CodeEditor } from "ui/form/CodeEditor";
import { Button } from "ui/buttons/Button";
import { PlusIcon, TrashIcon } from "ui/icons/Icons";
import {
  Grid,
  Info,
  LabelledSelect,
  ListBar,
  NumberSelect,
  RecordNumbers,
} from "./FighterControls";
import { FighterBits } from "./FighterNumber";
import { commandLabel } from "./fighterLabels";
import type { FighterTabProps } from "./fighterHooks";

const POSE_NAMES = [
  "WIN",
  "TIME_WIN",
  "LOSE",
  "TIME_LOSE",
  "TIME_EVEN",
  "ENTRANCE",
  "ENTRANCE",
  "TAUNT",
  "COUNTER",
];

interface FighterScriptsTabProps extends FighterTabProps {
  kind: "scripts" | "poses";
}

export const FighterScriptsTab = ({
  data,
  set,
  kind,
}: FighterScriptsTabProps) => {
  const scripts = data[kind] ?? {};
  const max = kind === "scripts" ? SCRIPTS_MAX : POSES_MAX;
  const numbers = Object.keys(scripts)
    .map(Number)
    .sort((a, b) => a - b);
  const [chosen, setChosen] = useState<number | undefined>();
  const current =
    chosen !== undefined && chosen in scripts ? chosen : numbers[0];
  let free: number | undefined;
  for (let n = max - 1; n >= 0; n--) {
    if (!(String(n) in scripts)) {
      free = n;
    }
  }
  const labelOf = (n: number) =>
    kind === "scripts"
      ? l10n("FIGHTER_SCRIPT_N", { n, state: 44 + n })
      : `${n} · ${
          POSE_NAMES[n]
            ? l10n(`FIGHTER_POSE_${POSE_NAMES[n]}` as L10NKey)
            : l10n("FIGHTER_POSE_FREE")
        }`;

  return (
    <FormContainer>
      <FormRow>
        <div style={{ display: "flex", gap: 2, width: "100%" }}>
          <div style={{ flexGrow: 1, minWidth: 0 }}>
            {numbers.length ? (
              <NumberSelect
                name={`${kind}Select`}
                value={current ?? 0}
                options={numbers.map((n) => ({ value: n, label: labelOf(n) }))}
                onChange={setChosen}
              />
            ) : (
              <Info>{l10n("FIGHTER_LIST_EMPTY")}</Info>
            )}
          </div>
          <Button
            size="small"
            variant="transparent"
            title={l10n("FIGHTER_LIST_ADD")}
            disabled={free === undefined}
            onClick={() => {
              if (free !== undefined) {
                set([kind, String(free)], ["END"]);
                setChosen(free);
              }
            }}
          >
            <PlusIcon />
          </Button>
          <Button
            size="small"
            variant="transparent"
            title={l10n("FIGHTER_LIST_DELETE")}
            disabled={current === undefined}
            onClick={() =>
              current !== undefined && set([kind, String(current)], undefined)
            }
          >
            <TrashIcon />
          </Button>
        </div>
      </FormRow>
      {current !== undefined && (
        <FormRow>
          <div style={{ width: "100%" }}>
            <CodeEditor
              value={(scripts[String(current)] ?? []).join("\n")}
              onChange={(text) =>
                set(
                  [kind, String(current)],
                  text.replace(/\r/g, "").split("\n"),
                )
              }
            />
          </div>
        </FormRow>
      )}
      <FormRow>
        <Info>
          {kind === "scripts"
            ? l10n("FIGHTER_SCRIPTS_INFO")
            : l10n("FIGHTER_POSES_INFO")}
        </Info>
      </FormRow>
    </FormContainer>
  );
};

const NEW_RULE: FighterRecord = {
  when: 1,
  near: 0,
  far: 255,
  weight: 2,
  keys: 8,
  time: 8,
};

export const FighterAiTab = ({ data, set }: FighterTabProps) => {
  const [selected, setSelected] = useState(0);
  const rules = data.ai ?? [];
  const index = Math.min(selected, rules.length - 1);
  const rule = rules[index];
  const at = (field: string) => ["ai", index, field];
  const commands = [
    { value: 0, label: l10n("FIGHTER_AI_KEYS") },
    ...(data.detect ?? []).map((c, rank) => ({
      value: rank + 1,
      label: commandLabel(c),
    })),
  ];

  return (
    <FormContainer>
      <FormRow>
        <ListBar
          name="aiRules"
          items={rules}
          selected={index}
          labelOf={(r, n) =>
            `${n} · ${l10n(`FIGHTER_AI_WHEN_${AI_WHEN[r.when ?? 0] ?? "NONE"}` as L10NKey)}`
          }
          make={() => ({ ...NEW_RULE })}
          onSelect={setSelected}
          onChange={(items, select) => {
            set(["ai"], items.length ? items : undefined);
            setSelected(select);
          }}
        />
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_AI_INFO")}</Info>
      </FormRow>
      {rule && (
        <>
          <FormRow>
            <Grid $columns={1}>
              <LabelledSelect
                name="aiWhen"
                label={l10n("FIGHTER_F_WHEN")}
                value={rule.when ?? 0}
                options={AI_WHEN.slice(1).map((w, n) => ({
                  value: n + 1,
                  label: l10n(`FIGHTER_AI_WHEN_${w}` as L10NKey),
                }))}
                onChange={(v) => set(at("when"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <RecordNumbers
              name="ai"
              record={rule}
              kinds={AI_KINDS}
              fields={["near", "far", "weight"]}
              onChange={(f, v) => set(at(f), v)}
            />
          </FormRow>
          <FormRow>
            <Grid $columns={1}>
              <LabelledSelect
                name="aiCmd"
                label={l10n("FIGHTER_F_CMD")}
                value={rule.cmd ?? 0}
                options={commands}
                onChange={(v) => set(at("cmd"), v)}
              />
            </Grid>
          </FormRow>
          {rule.cmd ? (
            <FormRow>
              <RecordNumbers
                name="aiVar"
                record={rule}
                kinds={AI_KINDS}
                fields={["var"]}
                onChange={(f, v) => set(at(f), v)}
              />
            </FormRow>
          ) : (
            <>
              <FormRow>
                <FighterBits
                  name="aiKeys"
                  value={rule.keys ?? 0}
                  bits={AI_KEYS.map(([v, k]) => [
                    v,
                    l10n(`FIGHTER_KEY_${k}` as L10NKey),
                  ])}
                  onChange={(v) => set(at("keys"), v)}
                />
              </FormRow>
              <FormRow>
                <RecordNumbers
                  name="aiTime"
                  record={rule}
                  kinds={AI_KINDS}
                  fields={["time"]}
                  onChange={(f, v) => set(at(f), v)}
                />
              </FormRow>
            </>
          )}
        </>
      )}
    </FormContainer>
  );
};
