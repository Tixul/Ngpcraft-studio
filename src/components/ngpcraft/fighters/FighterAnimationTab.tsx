/*
 * NgpCraft: the selected step of the selected animation, number by number
 * (the preview moves the same numbers with the mouse).
 */
import React from "react";
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import {
  animationUses,
  EFFECT_ANIMATION,
  FighterStep,
  STEP_ATTACK,
  STEP_BODY,
  STEP_KINDS,
  StepField,
  stepIndex,
} from "shared/lib/ngpcraft/fighterData";
import {
  FormContainer,
  FormDivider,
  FormRow,
  FormSectionTitle,
} from "ui/form/layout/FormLayout";
import { CheckboxField } from "ui/form/CheckboxField";
import { Grid, Info } from "./FighterControls";
import { FighterBits, FighterNumber } from "./FighterNumber";
import { animationTitle, animationUseLabel } from "./fighterLabels";
import { useSheetView } from "./FighterPreview";
import type { FighterTabProps } from "./fighterHooks";

interface FighterAnimationTabProps extends FighterTabProps {
  animation: number;
  step: number;
}

export const FighterAnimationTab = ({
  data,
  set,
  animation,
  step,
}: FighterAnimationTabProps) => {
  const anim = data.animations[animation];
  const current: FighterStep | undefined = anim?.frames[step];
  const effect = animation >= EFFECT_ANIMATION;
  const { views } = useSheetView(effect ? data.effects : data.sprite, 0);
  const uses = animationUses(data, animation);

  const setField = (field: StepField, value: number) => {
    if (!current) {
      return;
    }
    const next = [...current];
    next[stepIndex(field)] = value;
    set(["animations", animation, "frames", step], next);
  };
  const number = (field: StepField, label: string = field) => (
    <FighterNumber
      key={field}
      name={`step_${field}`}
      label={l10n(`FIGHTER_STEP_${label.toUpperCase()}` as L10NKey)}
      kind={STEP_KINDS[field]}
      value={current?.[stepIndex(field)]}
      onChange={(v) => setField(field, v)}
    />
  );

  return (
    <FormContainer>
      <FormSectionTitle>{animationTitle(data, animation)}</FormSectionTitle>
      <FormRow>
        <CheckboxField
          name="animationLoop"
          label={l10n("FIGHTER_LOOP")}
          checked={!!anim?.loop}
          onChange={(e) =>
            set(
              ["animations", animation, "loop"],
              e.currentTarget.checked || undefined,
            )
          }
        />
      </FormRow>
      <FormRow>
        <Info>
          {uses.length
            ? l10n("FIGHTER_ANIMATION_USED_BY", {
                uses: uses
                  .map((use) => animationUseLabel(data, use))
                  .join(", "),
              })
            : l10n(
                effect
                  ? "FIGHTER_ANIMATION_EFFECT_INFO"
                  : "FIGHTER_ANIMATION_INFO",
              )}
        </Info>
      </FormRow>
      <FormDivider />
      {!current && (
        <FormRow>
          <Info>{l10n("FIGHTER_NO_STEP")}</Info>
        </FormRow>
      )}
      {current && (
        <>
          <FormSectionTitle>
            {l10n("FIGHTER_STEP_N", { n: step })}
          </FormSectionTitle>
          <FormRow>
            <Grid>
              {number("dur")}
              {number("image")}
            </Grid>
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_STEP_IMAGE_INFO", { views })}</Info>
          </FormRow>
          <FormRow>
            <FighterBits
              name="stepFlags"
              value={current[stepIndex("flags")]}
              bits={[
                [STEP_BODY, l10n("FIGHTER_STEP_FLAG_BODY")],
                [STEP_ATTACK, l10n("FIGHTER_STEP_FLAG_ATTACK")],
                [4, l10n("FIGHTER_STEP_FLAG_4")],
              ]}
              onChange={(v) => setField("flags", v)}
            />
          </FormRow>
          <FormRow>
            <FighterBits
              name="stepPad"
              value={current[stepIndex("pad")]}
              bits={[
                [1, l10n("FIGHTER_STEP_PAD_HALF")],
                [2, l10n("FIGHTER_STEP_PAD_TURNED")],
              ]}
              onChange={(v) => setField("pad", v)}
            />
          </FormRow>
          <FormRow>
            <Grid $columns={2}>
              {number("ox")}
              {number("oy")}
            </Grid>
          </FormRow>
          <FormSectionTitle>{l10n("FIGHTER_BODY_BOX")}</FormSectionTitle>
          <FormRow>
            <Grid $columns={4}>
              {number("bx", "box_x")}
              {number("by", "box_y")}
              {number("bw", "box_w")}
              {number("bh", "box_h")}
            </Grid>
          </FormRow>
          <FormSectionTitle>{l10n("FIGHTER_ATTACK_BOX")}</FormSectionTitle>
          <FormRow>
            <Grid $columns={4}>
              {number("ax", "box_x")}
              {number("ay", "box_y")}
              {number("aw", "box_w")}
              {number("ah", "box_h")}
            </Grid>
          </FormRow>
          <FormRow>
            <Info>{l10n("FIGHTER_BOX_INFO")}</Info>
          </FormRow>
        </>
      )}
    </FormContainer>
  );
};
