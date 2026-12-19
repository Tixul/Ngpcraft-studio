/*
 * NgpCraft: the steps of an animation, side by side (the Sprites section's
 * frames timeline): select, add, copy, delete, move, play.
 */
import React from "react";
import styled, { css } from "styled-components";
import l10n from "shared/lib/lang/l10n";
import {
  EFFECT_ANIMATION,
  FighterData,
  FighterStep,
  emptyStep,
  stepIndex,
} from "shared/lib/ngpcraft/fighterData";
import { MetaspriteCanvas } from "components/sprites/preview/MetaspriteCanvas";
import { Button } from "ui/buttons/Button";
import {
  CaretRightIcon,
  CopyIcon,
  PauseIcon,
  PlayIcon,
  PlusIcon,
  TrashIcon,
} from "ui/icons/Icons";
import { FixedSpacer, FlexGrow } from "ui/spacing/Spacing";
import { CheckboxField } from "ui/form/CheckboxField";
import { useSheetView } from "./FighterPreview";

const Wrapper = styled.div`
  display: flex;
  flex-direction: column;
  height: 100%;
  background: ${(props) => props.theme.colors.sidebar.background};
`;

const Bar = styled.div`
  display: flex;
  align-items: center;
  padding: 4px 6px;
  gap: 4px;
  font-size: 11px;
`;

const Frames = styled.div`
  display: flex;
  gap: 8px;
  padding: 6px 10px 10px;
  overflow-x: auto;
  flex-grow: 1;
`;

const Frame = styled.div<{ $selected: boolean }>`
  flex-shrink: 0;
  width: 64px;
  height: 72px;
  border-radius: 4px;
  background: ${(props) => props.theme.colors.input.background};
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  padding: 3px;
  box-sizing: border-box;
  cursor: pointer;
  overflow: hidden;
  canvas {
    max-width: 56px;
    max-height: 48px;
    image-rendering: pixelated;
  }
  ${(props) =>
    props.$selected &&
    css`
      box-shadow: 0 0 0px 3px ${props.theme.colors.highlight};
    `}
`;

const Caption = styled.div`
  font-size: 10px;
  opacity: 0.8;
  white-space: nowrap;
`;

const Flipped = styled.span`
  transform: scaleX(-1);
  display: inline-flex;
`;

const StepFrame = ({
  data,
  animation,
  step,
  index,
  selected,
  onSelect,
}: {
  data: FighterData;
  animation: number;
  step: FighterStep;
  index: number;
  selected: boolean;
  onSelect: () => void;
}) => {
  const sheetId = animation >= EFFECT_ANIMATION ? data.effects : data.sprite;
  const image = step[stepIndex("image")];
  const { sheet, metaspriteId } = useSheetView(sheetId, image);
  return (
    <Frame $selected={selected} onClick={onSelect}>
      <Caption>{index}</Caption>
      {sheet && metaspriteId ? (
        <MetaspriteCanvas
          spriteSheetId={sheet.id}
          metaspriteId={metaspriteId}
        />
      ) : (
        <span />
      )}
      <Caption>
        {l10n("FIGHTER_STEP_CAPTION", {
          image,
          dur: step[stepIndex("dur")],
        })}
      </Caption>
    </Frame>
  );
};

interface FighterTimelineProps {
  data: FighterData;
  animation: number;
  selected: number;
  playing: boolean;
  onSelect: (step: number) => void;
  onPlay: (playing: boolean) => void;
  onChangeFrames: (frames: FighterStep[], select: number) => void;
  onChangeLoop: (loop: boolean) => void;
}

export const FighterTimeline = ({
  data,
  animation,
  selected,
  playing,
  onSelect,
  onPlay,
  onChangeFrames,
  onChangeLoop,
}: FighterTimelineProps) => {
  const anim = data.animations[animation];
  const frames = anim?.frames ?? [];
  const current = frames[selected];

  const insert = (step: FighterStep) => {
    const next = [...frames];
    next.splice(selected + 1, 0, step);
    onChangeFrames(next, frames.length ? selected + 1 : 0);
  };
  const remove = () => {
    onChangeFrames(
      frames.filter((_, n) => n !== selected),
      Math.max(0, selected - 1),
    );
  };
  const move = (by: number) => {
    const to = selected + by;
    if (to < 0 || to >= frames.length) {
      return;
    }
    const next = [...frames];
    [next[selected], next[to]] = [next[to], next[selected]];
    onChangeFrames(next, to);
  };

  return (
    <Wrapper>
      <Bar>
        <Button
          size="small"
          variant="transparent"
          title={playing ? l10n("FIGHTER_PAUSE") : l10n("FIGHTER_PLAY")}
          onClick={() => onPlay(!playing)}
          disabled={frames.length === 0}
        >
          {playing ? <PauseIcon /> : <PlayIcon />}
        </Button>
        <div style={{ width: 110 }}>
          <CheckboxField
            name="fighterLoop"
            label={l10n("FIGHTER_LOOP")}
            checked={!!anim?.loop}
            onChange={(e) => onChangeLoop(e.currentTarget.checked)}
          />
        </div>
        <FlexGrow />
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_STEP_LEFT")}
          onClick={() => move(-1)}
          disabled={!current || selected === 0}
        >
          <Flipped>
            <CaretRightIcon />
          </Flipped>
        </Button>
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_STEP_RIGHT")}
          onClick={() => move(1)}
          disabled={!current || selected >= frames.length - 1}
        >
          <CaretRightIcon />
        </Button>
        <FixedSpacer width={6} />
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_STEP_ADD")}
          onClick={() => insert(current ? [...current] : emptyStep())}
        >
          <PlusIcon />
        </Button>
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_STEP_COPY")}
          onClick={() => current && insert([...current])}
          disabled={!current}
        >
          <CopyIcon />
        </Button>
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_STEP_DELETE")}
          onClick={remove}
          disabled={!current}
        >
          <TrashIcon />
        </Button>
      </Bar>
      <Frames>
        {frames.map((step, n) => (
          <StepFrame
            key={n}
            data={data}
            animation={animation}
            step={step}
            index={n}
            selected={n === selected}
            onSelect={() => onSelect(n)}
          />
        ))}
      </Frames>
    </Wrapper>
  );
};
