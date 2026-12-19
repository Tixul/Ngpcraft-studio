/* eslint-disable camelcase */ // Keys of the fighter files (V3 format).
/*
 * NgpCraft: the moves of a fighter (what a blow does: FightMove) and its
 * projectiles (FightShotKind). Moves are numbered from 1 and the 27th is the
 * guard counter; projectiles are numbered from 0 (script order SHOT n).
 */
import React, { useState } from "react";
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import {
  CLS_FLAGS,
  CLS_GUARD,
  CLS_STANCE,
  CLS_STRENGTH_MASK,
  CLS_STRENGTHS,
  FighterRecord,
  MOVE_KINDS,
  REACT_CHIP,
  REACT_KINDS,
  SHOT_FLAGS,
  SHOT_KINDS,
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
  RecordNumbers,
  useAnimationOptions,
  useMoveOptions,
} from "./FighterControls";
import { FighterBits } from "./FighterNumber";
import type { FighterTabProps } from "./fighterHooks";

const name = (prefix: string, key: string) =>
  l10n(`${prefix}${key}` as L10NKey);

const NEW_MOVE: FighterRecord = {
  cls: 0x24,
  react: 1,
  damage: 4,
  stun: 4,
  wear: 4,
  max_hits: 1,
  rehit: 254,
  cancel: 0x60,
  gauge_hit: 2,
  stop_hit: 7,
  stop_guard: 7,
};

const NEW_SHOT: FighterRecord = { anim: 512, anim_end: 512, move: 1, power: 2 };

export const FighterMovesTab = ({ data, set }: FighterTabProps) => {
  const [selected, setSelected] = useState(0);
  const moves = data.moves;
  const index = Math.min(selected, moves.length - 1);
  const move = moves[index];
  const at = (field: string) => ["moves", index, field];
  const cls = move?.cls ?? 0;
  const react = move?.react ?? 0;
  const strength = cls & CLS_STRENGTH_MASK;
  const reactKind = react & ~REACT_CHIP;

  return (
    <FormContainer>
      <FormRow>
        <ListBar
          name="fighterMoves"
          items={moves}
          selected={index}
          numbered
          labelOf={(m, n) =>
            l10n("FIGHTER_MOVE_LABEL", { n: n + 1, damage: m.damage ?? 0 })
          }
          make={() => ({ ...NEW_MOVE })}
          onSelect={setSelected}
          onChange={(items, select) => {
            set(["moves"], items);
            setSelected(select);
          }}
        />
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_MOVES_INFO")}</Info>
      </FormRow>
      {move && (
        <>
          <FormSectionTitle>{l10n("FIGHTER_F_CLS")}</FormSectionTitle>
          <FormRow>
            <Grid $columns={2}>
              <LabelledSelect
                name="moveStance"
                label={l10n("FIGHTER_MOVE_STANCE")}
                value={cls & CLS_STANCE}
                options={["STANDING", "CROUCHED", "AIR"].map((s, v) => ({
                  value: v,
                  label: name("FIGHTER_STATE_", s),
                }))}
                onChange={(v) => set(at("cls"), (cls & ~CLS_STANCE) | v)}
              />
              <LabelledSelect
                name="moveStrength"
                label={l10n("FIGHTER_MOVE_STRENGTH")}
                value={strength}
                options={CLS_STRENGTHS.map(([v, s]) => ({
                  value: v,
                  label: name("FIGHTER_STRENGTH_", s),
                }))}
                onChange={(v) => set(at("cls"), (cls & ~CLS_STRENGTH_MASK) | v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_MOVE_GUARD")}</Info>
          </FormRow>
          <FormRow>
            <FighterBits
              name="moveGuard"
              value={cls}
              bits={CLS_GUARD.map(([v, s]) => [v, name("FIGHTER_STATE_", s)])}
              onChange={(v) => set(at("cls"), v)}
            />
          </FormRow>
          <FormRow>
            <FighterBits
              name="moveFlags"
              value={cls}
              bits={CLS_FLAGS.map(([v, s]) => [v, name("FIGHTER_CLS_", s)])}
              onChange={(v) => set(at("cls"), v)}
            />
          </FormRow>
          <FormRow>
            <Grid $columns={2}>
              <LabelledSelect
                name="moveReact"
                label={l10n("FIGHTER_F_REACT")}
                value={reactKind}
                options={REACT_KINDS.map(([v, s]) => ({
                  value: v,
                  label: name("FIGHTER_REACT_", s),
                }))}
                onChange={(v) => set(at("react"), (react & REACT_CHIP) | v)}
              />
              <div style={{ paddingTop: 18 }}>
                <FighterBits
                  name="moveChip"
                  value={react}
                  bits={[[REACT_CHIP, l10n("FIGHTER_REACT_CHIP")]]}
                  onChange={(v) => set(at("react"), v)}
                />
              </div>
            </Grid>
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_MOVE_RAW")}</Info>
          </FormRow>
          <FormRow>
            <RecordNumbers
              name="moveRaw"
              record={move}
              kinds={MOVE_KINDS}
              fields={["cls", "react"]}
              columns={2}
              onChange={(f, v) => set(at(f), v)}
            />
          </FormRow>
          <FormDivider />
          <FormSectionTitle>{l10n("FIGHTER_MOVE_EFFECT")}</FormSectionTitle>
          <FormRow>
            <RecordNumbers
              name="move"
              record={move}
              kinds={MOVE_KINDS}
              fields={[
                "damage",
                "decay",
                "stun",
                "wear",
                "max_hits",
                "rehit",
                "cancel",
                "gauge_use",
                "gauge_hit",
                "stop_hit",
                "stop_guard",
                "flags25",
              ]}
              onChange={(f, v) => set(at(f), v)}
            />
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_MOVE_EFFECT_INFO")}</Info>
          </FormRow>
          <FormSectionTitle>{l10n("FIGHTER_MOVE_GRAB")}</FormSectionTitle>
          <FormRow>
            <RecordNumbers
              name="moveGrab"
              record={move}
              kinds={MOVE_KINDS}
              fields={["grab_who", "grab_x", "grab_w", "grab_y", "grab_h"]}
              onChange={(f, v) => set(at(f), v)}
            />
          </FormRow>
        </>
      )}
    </FormContainer>
  );
};

export const FighterShotsTab = ({ data, set }: FighterTabProps) => {
  const [selected, setSelected] = useState(0);
  const shots = data.shots ?? [];
  const index = Math.min(selected, shots.length - 1);
  const shot = shots[index];
  const at = (field: string) => ["shots", index, field];
  const effects = useAnimationOptions(data, true);
  const moves = useMoveOptions(data);

  return (
    <FormContainer>
      <FormRow>
        <ListBar
          name="fighterShots"
          items={shots}
          selected={index}
          numbered
          labelOf={(_, n) => l10n("FIGHTER_SHOT_N", { n })}
          make={() => ({ ...NEW_SHOT })}
          onSelect={setSelected}
          onChange={(items, select) => {
            set(["shots"], items.length ? items : undefined);
            setSelected(select);
          }}
        />
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_SHOTS_INFO")}</Info>
      </FormRow>
      {shot && (
        <>
          <FormRow>
            <Grid $columns={1}>
              <LabelledSelect
                name="shotAnim"
                label={l10n("FIGHTER_F_ANIM")}
                value={shot.anim ?? 0}
                options={effects}
                onChange={(v) => set(at("anim"), v)}
              />
              <LabelledSelect
                name="shotAnimEnd"
                label={l10n("FIGHTER_F_ANIM_END")}
                value={shot.anim_end ?? 0}
                options={effects}
                onChange={(v) => set(at("anim_end"), v)}
              />
              <LabelledSelect
                name="shotMove"
                label={l10n("FIGHTER_F_MOVE")}
                value={shot.move ?? 0}
                options={moves}
                onChange={(v) => set(at("move"), v)}
              />
            </Grid>
          </FormRow>
          <FormRow>
            <FighterBits
              name="shotFlags"
              value={shot.flags ?? 0}
              bits={SHOT_FLAGS.map(([v, s]) => [v, name("FIGHTER_SHOT_", s)])}
              onChange={(v) => set(at("flags"), v)}
            />
          </FormRow>
          <FormRow>
            <RecordNumbers
              name="shot"
              record={shot}
              kinds={SHOT_KINDS}
              fields={["power", "life", "x", "y", "vx", "vy", "ax", "ay"]}
              columns={2}
              onChange={(f, v) => set(at(f), v)}
            />
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_SHOT_INFO")}</Info>
          </FormRow>
        </>
      )}
    </FormContainer>
  );
};
