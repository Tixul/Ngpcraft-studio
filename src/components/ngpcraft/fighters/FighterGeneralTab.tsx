/*
 * NgpCraft: the fighter itself: pictures, colours of the second player,
 * movement, defence, where it can be grabbed (FIGHTING.md "Faire un combattant").
 */
import React from "react";
import styled from "styled-components";
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import { useAppSelector } from "store/hooks";
import { FIGHTER_NUMBER_KINDS } from "shared/lib/ngpcraft/fighterData";
import {
  FormContainer,
  FormDivider,
  FormField,
  FormRow,
  FormSectionTitle,
} from "ui/form/layout/FormLayout";
import { SpriteSheetSelectButton } from "components/forms/SpriteSheetSelectButton";
import { CheckboxField } from "ui/form/CheckboxField";
import { Input } from "ui/form/Input";
import { Button } from "ui/buttons/Button";
import { PlusIcon, TrashIcon } from "ui/icons/Icons";
import { Grid, Info, NumberSelect } from "./FighterControls";
import { FighterNumber } from "./FighterNumber";
import type { FighterTabProps } from "./fighterHooks";

const Portrait = styled.img`
  width: 32px;
  height: 32px;
  image-rendering: pixelated;
  flex-shrink: 0;
`;

const Row = styled.div`
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
`;

const MOVEMENT: string[][] = [
  ["walk_f", "walk_b", "dash"],
  ["jump_vy", "jump_g", "jump_f"],
  ["hop_vy", "hop_g", "jump_b"],
  ["rjump_f", "rjump_b"],
  ["back_vx", "back_vy", "back_g"],
];

const GRAB_SITUATIONS = ["STANDING", "CROUCHED", "AIR", "DOWN"];

const label = (field: string) =>
  l10n(`FIGHTER_F_${field.toUpperCase()}` as L10NKey);

export const FighterGeneralTab = ({ data, set }: FighterTabProps) => {
  const pictures = useAppSelector((state) => state.fightersView.pictures);
  const number = (field: string) => (
    <FighterNumber
      key={field}
      name={`fighter_${field}`}
      label={label(field)}
      kind={FIGHTER_NUMBER_KINDS[field]}
      value={data[field] as number | undefined}
      onChange={(v) => set([field], v)}
    />
  );
  const colours = Object.entries(data.second_colors ?? {});
  const grab = data.grab_box ?? [];

  return (
    <FormContainer>
      <FormRow>
        <Grid $columns={2}>{number("id")}</Grid>
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_ID_INFO")}</Info>
      </FormRow>
      <FormRow>
        <FormField name="fighterSprite" label={l10n("FIGHTER_F_SPRITE")}>
          <SpriteSheetSelectButton
            name="fighterSprite"
            direction="right"
            value={data.sprite}
            includeInfo
            onChange={(id) => set(["sprite"], id)}
          />
        </FormField>
      </FormRow>
      <FormRow>
        <FormField name="fighterEffects" label={l10n("FIGHTER_F_EFFECTS")}>
          <SpriteSheetSelectButton
            name="fighterEffects"
            direction="right"
            value={data.effects}
            includeInfo
            optional
            optionalLabel={l10n("FIELD_NONE")}
            onChange={(id) => set(["effects"], id || undefined)}
          />
        </FormField>
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_SPRITE_INFO")}</Info>
      </FormRow>
      <FormRow>
        <FormField name="fighterPortrait" label={l10n("FIGHTER_F_PORTRAIT")}>
          <Row>
            {data.portrait && (
              <Portrait
                src={`gbs://project/${encodeURI(data.portrait)}`}
                alt=""
              />
            )}
            <div style={{ flexGrow: 1, minWidth: 0 }}>
              <NumberSelect
                name="fighterPortrait"
                value={data.portrait ? pictures.indexOf(data.portrait) + 1 : 0}
                options={[
                  { value: 0, label: l10n("FIELD_NONE") },
                  ...pictures.map((p, n) => ({
                    value: n + 1,
                    label: p.replace(/^fighters\//, ""),
                  })),
                ]}
                onChange={(v) => set(["portrait"], pictures[v - 1])}
              />
            </div>
          </Row>
        </FormField>
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_PORTRAIT_INFO")}</Info>
      </FormRow>
      <FormRow>
        <FormField name="fighterSecond" label={l10n("FIGHTER_F_SECOND_COLORS")}>
          {colours.map(([from, to], n) => (
            <Row key={n} style={{ marginBottom: 4 }}>
              <Input
                value={from}
                onChange={(e) => {
                  const entries = [...colours];
                  entries[n] = [e.currentTarget.value, to];
                  set(["second_colors"], Object.fromEntries(entries));
                }}
              />
              →
              <Input
                value={to}
                onChange={(e) =>
                  set(["second_colors", from], e.currentTarget.value)
                }
              />
              <Button
                size="small"
                variant="transparent"
                onClick={() => set(["second_colors", from], undefined)}
              >
                <TrashIcon />
              </Button>
            </Row>
          ))}
          <Button
            size="small"
            onClick={() =>
              set(["second_colors"], {
                ...(data.second_colors ?? {}),
                [`000000${colours.length}`.slice(-6)]: "000000",
              })
            }
          >
            <PlusIcon />
          </Button>
        </FormField>
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_SECOND_COLORS_INFO")}</Info>
      </FormRow>

      <FormDivider />
      <FormSectionTitle>{l10n("FIGHTER_MOVEMENT")}</FormSectionTitle>
      <FormRow>
        <Info>{l10n("FIGHTER_MOVEMENT_INFO")}</Info>
      </FormRow>
      {MOVEMENT.map((row) => (
        <FormRow key={row[0]}>
          <Grid>{row.map(number)}</Grid>
        </FormRow>
      ))}

      <FormDivider />
      <FormSectionTitle>{l10n("FIGHTER_DEFENCE")}</FormSectionTitle>
      <FormRow>
        <Grid>
          {number("defense")}
          {number("roll_hop")}
          {number("form_fx")}
        </Grid>
      </FormRow>
      <FormRow>
        <CheckboxField
          name="fighterWallJump"
          label={l10n("FIGHTER_F_WALL_JUMP")}
          checked={!!data.wall_jump}
          onChange={(e) => set(["wall_jump"], e.currentTarget.checked ? 1 : 0)}
        />
      </FormRow>
      <FormRow>
        <Info>{l10n("FIGHTER_DEFENCE_INFO")}</Info>
      </FormRow>

      <FormDivider />
      <FormSectionTitle>{l10n("FIGHTER_F_GRAB_BOX")}</FormSectionTitle>
      {GRAB_SITUATIONS.map((situation, row) => (
        <FormRow key={situation}>
          <FormField
            name={`fighterGrab${row}`}
            label={l10n(`FIGHTER_GRAB_${situation}` as L10NKey)}
          >
            <Grid $columns={4}>
              {["x", "w", "y", "h"].map((field, col) => (
                <FighterNumber
                  key={field}
                  name={`fighterGrab${row}${field}`}
                  title={label(`box_${field}`)}
                  kind="s8"
                  value={grab[row]?.[col] ?? 0}
                  onChange={(v) => {
                    const boxes = [0, 1, 2, 3].map((r) =>
                      [0, 1, 2, 3].map((c) => grab[r]?.[c] ?? 0),
                    );
                    boxes[row][col] = v;
                    set(["grab_box"], boxes);
                  }}
                />
              ))}
            </Grid>
          </FormField>
        </FormRow>
      ))}
      <FormRow>
        <Info>{l10n("FIGHTER_GRAB_INFO")}</Info>
      </FormRow>
    </FormContainer>
  );
};
