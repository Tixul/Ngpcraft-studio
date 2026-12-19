/*
 * NgpCraft: what starts a move. `detect`: the commands the fighter
 * recognizes (16 at most, bit 1, 2, 4...); then 10 tables, one a situation,
 * each with the commands allowed (mask), its specials and its normals: the
 * first line possible wins (FIGHTING.md "Qui déclenche quoi").
 */
import React, { useState } from "react";
import l10n from "shared/lib/lang/l10n";
import {
  COMMAND_TABLES,
  COMMANDS,
  FighterRecord,
  NORMAL_BUTTONS,
  NORMAL_KINDS,
  SPECIAL_ALWAYS,
  SPECIAL_GAUGE,
  SPECIAL_KINDS,
  SPECIAL_SHOT,
} from "shared/lib/ngpcraft/fighterData";
import {
  FormContainer,
  FormDivider,
  FormRow,
  FormSectionTitle,
} from "ui/form/layout/FormLayout";
import {
  Grid,
  Info,
  LabelledSelect,
  ListBar,
  NumberSelect,
  RecordNumbers,
  useAnimationOptions,
  useDetectOptions,
  useMoveOptions,
  useStateOptions,
} from "./FighterControls";
import { FighterBits } from "./FighterNumber";
import {
  buttonsLabel,
  commandLabel,
  specialCommand,
  tableLabel,
} from "./fighterLabels";
import type { FighterTabProps } from "./fighterHooks";
import { L10NKey } from "shared/lib/lang/l10n";

const DETECT_MAX = 16;

const NEW_SPECIAL: FighterRecord = {
  cmd: 1,
  flags: SPECIAL_ALWAYS,
  cancel: 0x40,
  height: 255,
  move: 1,
  state: 41,
  anim: 0x40,
};

const NEW_NORMAL: FighterRecord = {
  buttons: 0x2000,
  height: 255,
  move: 1,
  state: 41,
  anim: 0x40,
};

export const FighterCommandsTab = ({ data, set }: FighterTabProps) => {
  const [table, setTable] = useState(0);
  const [special, setSpecial] = useState(0);
  const [normal, setNormal] = useState(0);
  const detect = data.detect ?? [];
  const detectOptions = useDetectOptions(data);
  const animations = useAnimationOptions(data);
  const moves = useMoveOptions(data, true);
  const states = useStateOptions(data);
  const current = data.commands[table] ?? {};
  const specials = current.specials ?? [];
  const normals = current.normals ?? [];
  const s = Math.min(special, specials.length - 1);
  const n = Math.min(normal, normals.length - 1);
  const sp = specials[s];
  const nm = normals[n];
  const spAt = (field: string) => ["commands", table, "specials", s, field];
  const nmAt = (field: string) => ["commands", table, "normals", n, field];

  return (
    <FormContainer>
      <FormSectionTitle>{l10n("FIGHTER_DETECT")}</FormSectionTitle>
      {detect.map((command, rank) => (
        <FormRow key={rank}>
          <div style={{ width: 34, fontSize: 11, opacity: 0.7 }}>
            {1 << rank}
          </div>
          <div style={{ flexGrow: 1, minWidth: 0 }}>
            <NumberSelect
              name={`detect${rank}`}
              value={command}
              options={COMMANDS.map((_, c) => ({
                value: c,
                label: `${c} · ${commandLabel(c)}`,
              }))}
              onChange={(v) => set(["detect", rank], v)}
            />
          </div>
        </FormRow>
      ))}
      <FormRow>
        <ListBar
          name="detectList"
          items={detect}
          selected={detect.length - 1}
          numbered
          labelOf={(c) => commandLabel(c)}
          make={() => 3}
          onSelect={() => undefined}
          onChange={(items) =>
            items.length <= DETECT_MAX && set(["detect"], items)
          }
        />
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_DETECT_INFO")}</Info>
      </FormRow>

      <FormDivider />
      <FormRow>
        <div style={{ width: "100%" }}>
          <LabelledSelect
            name="commandTable"
            label={l10n("FIGHTER_TABLE")}
            value={table}
            options={COMMAND_TABLES.map((_, t) => ({
              value: t,
              label: `${t} · ${tableLabel(t)}`,
            }))}
            onChange={(t) => {
              setTable(t);
              setSpecial(0);
              setNormal(0);
            }}
          />
        </div>
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_MASK")}</Info>
      </FormRow>
      <FormRow>
        <FighterBits
          name="tableMask"
          value={current.mask ?? 0}
          bits={detectOptions.map((o) => [o.value, o.label])}
          onChange={(v) => set(["commands", table, "mask"], v)}
        />
      </FormRow>

      <FormSectionTitle>{l10n("FIGHTER_SPECIALS")}</FormSectionTitle>
      <FormRow>
        <ListBar
          name="specials"
          items={specials}
          selected={s}
          labelOf={(e) => {
            const command = specialCommand(data, e.cmd ?? 0);
            return command !== undefined
              ? commandLabel(command)
              : String(e.cmd ?? 0);
          }}
          make={() => ({ ...NEW_SPECIAL })}
          onSelect={setSpecial}
          onChange={(items, select) => {
            set(["commands", table, "specials"], items);
            setSpecial(select);
          }}
        />
      </FormRow>
      {sp && (
        <>
          <FormRow>
            <Grid $columns={1}>
              <LabelledSelect
                name="specialCmd"
                label={l10n("FIGHTER_F_CMD")}
                value={sp.cmd ?? 0}
                options={detectOptions}
                onChange={(v) => set(spAt("cmd"), v)}
              />
              <LabelledSelect
                name="specialAnim"
                label={l10n("FIGHTER_F_ANIM")}
                value={sp.anim ?? 0}
                options={animations}
                onChange={(v) => set(spAt("anim"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <Grid $columns={2}>
              <LabelledSelect
                name="specialMove"
                label={l10n("FIGHTER_F_MOVE")}
                value={sp.move ?? 0}
                options={moves}
                onChange={(v) => set(spAt("move"), v)}
              />
              <LabelledSelect
                name="specialState"
                label={l10n("FIGHTER_F_STATE")}
                value={sp.state ?? 0}
                options={states}
                onChange={(v) => set(spAt("state"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <FighterBits
              name="specialFlags"
              value={sp.flags ?? 0}
              bits={[
                [SPECIAL_ALWAYS, l10n("FIGHTER_SPECIAL_ALWAYS")],
                [SPECIAL_SHOT, l10n("FIGHTER_SPECIAL_SHOT")],
                [SPECIAL_GAUGE, l10n("FIGHTER_SPECIAL_GAUGE")],
              ]}
              onChange={(v) => set(spAt("flags"), v)}
            />
          </FormRow>
          <FormRow>
            <RecordNumbers
              name="special"
              record={sp}
              kinds={SPECIAL_KINDS}
              fields={["cancel", "height", "max_air"]}
              onChange={(f, v) => set(spAt(f), v)}
            />
          </FormRow>
        </>
      )}

      <FormSectionTitle>{l10n("FIGHTER_NORMALS")}</FormSectionTitle>
      <FormRow>
        <ListBar
          name="normals"
          items={normals}
          selected={n}
          labelOf={(e) =>
            `${buttonsLabel(e.buttons ?? 0) || "—"}${
              e.dirs ? ` · ${l10n("FIGHTER_DIRS_SHORT")} ${e.dirs}` : ""
            }`
          }
          make={() => ({ ...NEW_NORMAL })}
          onSelect={setNormal}
          onChange={(items, select) => {
            set(["commands", table, "normals"], items);
            setNormal(select);
          }}
        />
      </FormRow>
      {nm && (
        <>
          <FormRow>
            <FighterBits
              name="normalButtons"
              value={nm.buttons ?? 0}
              bits={NORMAL_BUTTONS.map(([v, b]) => [
                v,
                l10n(`FIGHTER_BUTTON_${b}` as L10NKey),
              ])}
              onChange={(v) => set(nmAt("buttons"), v)}
            />
          </FormRow>
          <FormRow>
            <Grid $columns={1}>
              <LabelledSelect
                name="normalAnim"
                label={l10n("FIGHTER_F_ANIM")}
                value={nm.anim ?? 0}
                options={animations}
                onChange={(v) => set(nmAt("anim"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <Grid $columns={2}>
              <LabelledSelect
                name="normalMove"
                label={l10n("FIGHTER_F_MOVE")}
                value={nm.move ?? 0}
                options={moves}
                onChange={(v) => set(nmAt("move"), v)}
              />
              <LabelledSelect
                name="normalState"
                label={l10n("FIGHTER_F_STATE")}
                value={nm.state ?? 0}
                options={states}
                onChange={(v) => set(nmAt("state"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <RecordNumbers
              name="normal"
              record={nm}
              kinds={NORMAL_KINDS}
              fields={["dirs", "flags", "cancel", "height"]}
              columns={2}
              onChange={(f, v) => set(nmAt(f), v)}
            />
          </FormRow>
          <FormSectionTitle>{l10n("FIGHTER_FAR_MOVE")}</FormSectionTitle>
          <FormRow>
            <Grid $columns={2}>
              <RecordNumbers
                name="normalFar"
                record={nm}
                kinds={NORMAL_KINDS}
                fields={["far_on"]}
                columns={1}
                onChange={(f, v) => set(nmAt(f), v)}
              />
              <LabelledSelect
                name="normalFarMove"
                label={l10n("FIGHTER_F_FAR_MOVE")}
                value={nm.far_move ?? 0}
                options={moves}
                onChange={(v) => set(nmAt("far_move"), v)}
              />
              <LabelledSelect
                name="normalFarState"
                label={l10n("FIGHTER_F_FAR_STATE")}
                value={nm.far_state ?? 0}
                options={[{ value: 0, label: l10n("FIELD_NONE") }, ...states]}
                onChange={(v) => set(nmAt("far_state"), v)}
              />
              <LabelledSelect
                name="normalFarAnim"
                label={l10n("FIGHTER_F_FAR_ANIM")}
                value={nm.far_anim ?? 0}
                options={animations}
                onChange={(v) => set(nmAt("far_anim"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_NORMALS_INFO")}</Info>
          </FormRow>
        </>
      )}
    </FormContainer>
  );
};
