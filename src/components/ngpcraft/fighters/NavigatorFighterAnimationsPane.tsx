/*
 * NgpCraft: the animations of the selected fighter: those the engine plays by
 * itself (named), then every other one that has steps. From 512 on, they draw
 * the effects sheet (projectiles, effects).
 */
import React, { useCallback, useMemo } from "react";
import styled from "styled-components";
import l10n from "shared/lib/lang/l10n";
import { useAppDispatch, useAppSelector } from "store/hooks";
import { fightersViewActions } from "store/features/fighters/fightersState";
import {
  EFFECT_ANIMATION,
  engineAnimation,
  FighterData,
  hexNumber,
  listedAnimations,
} from "shared/lib/ngpcraft/fighterData";
import { FlatList } from "ui/lists/FlatList";
import { EntityListItem } from "ui/lists/EntityListItem";
import { SplitPaneHeader } from "ui/splitpane/SplitPaneHeader";
import { SplitPaneChildProps } from "ui/splitpane/SplitPaneVerticalContainer";
import { DropdownButton } from "ui/buttons/DropdownButton";
import { PlusIcon } from "ui/icons/Icons";
import { MenuItem } from "ui/menu/Menu";
import { FlexGrow, FlexRow } from "ui/spacing/Spacing";
import { animationLabel } from "./fighterLabels";
import type { FighterSetter } from "./fighterHooks";

const Pane = styled.div`
  overflow: hidden;
`;

const Number = styled.span`
  opacity: 0.6;
  font-family: monospace;
  margin-right: 6px;
`;

const Empty = styled.span`
  opacity: 0.5;
`;

const COLLAPSED_SIZE = 30;

interface AnimationItem {
  id: string;
  name: string;
  index: number;
  steps: number;
}

interface NavigatorFighterAnimationsPaneProps extends SplitPaneChildProps {
  data: FighterData;
  set: FighterSetter;
}

/** The first number nothing uses: after the engine's, before the effects. */
const freeAnimation = (data: FighterData, effect: boolean) => {
  for (
    let n = effect ? EFFECT_ANIMATION : 0x40;
    n < (effect ? 0x10000 : EFFECT_ANIMATION);
    n++
  ) {
    if (!engineAnimation(n) && !data.animations[n]?.frames.length) {
      return n;
    }
  }
  return undefined;
};

export const NavigatorFighterAnimationsPane = ({
  data,
  set,
  height,
  onToggle,
}: NavigatorFighterAnimationsPaneProps) => {
  const dispatch = useAppDispatch();
  const selected = useAppSelector((state) => state.fightersView.animation);

  const items: AnimationItem[] = useMemo(
    () =>
      listedAnimations(data).map((index) => ({
        id: String(index),
        name: animationLabel(data, index),
        index,
        steps: data.animations[index]?.frames.length ?? 0,
      })),
    [data],
  );

  const select = useCallback(
    (index: number) => dispatch(fightersViewActions.selectAnimation(index)),
    [dispatch],
  );

  const add = useCallback(
    (effect: boolean, from?: number) => {
      const n = freeAnimation(data, effect);
      if (n === undefined) {
        return;
      }
      const source = from !== undefined ? data.animations[from] : undefined;
      set(
        ["animations", n],
        source
          ? JSON.parse(JSON.stringify(source))
          : { frames: [[8, 0, 1, 0, 0, 0, 0, -20, 8, 20, 0, 0, 0, 0]] },
      );
      select(n);
    },
    [data, select, set],
  );

  const renderLabel = useCallback(
    (item: AnimationItem) => (
      <FlexRow>
        <Number>{hexNumber(item.index)}</Number>
        <FlexGrow style={{ overflow: "hidden" }}>
          {item.steps ? item.name : <Empty>{item.name}</Empty>}
        </FlexGrow>
      </FlexRow>
    ),
    [],
  );

  const renderContextMenu = useCallback(
    (item: AnimationItem) => [
      <MenuItem
        key="copy"
        onClick={() => add(item.index >= EFFECT_ANIMATION, item.index)}
      >
        {l10n("FIGHTER_ANIMATION_DUPLICATE")}
      </MenuItem>,
      <MenuItem
        key="clear"
        onClick={() => set(["animations", item.index], { frames: [] })}
      >
        {l10n("FIGHTER_ANIMATION_CLEAR")}
      </MenuItem>,
    ],
    [add, set],
  );

  return (
    <Pane style={{ height }}>
      <SplitPaneHeader
        onToggle={onToggle}
        collapsed={Math.floor(height ?? 0) <= COLLAPSED_SIZE}
        buttons={
          <DropdownButton
            label={<PlusIcon />}
            showArrow={false}
            variant="transparent"
            size="small"
            menuDirection="right"
            title={l10n("FIGHTER_ANIMATION_ADD")}
          >
            <MenuItem onClick={() => add(false)}>
              {l10n("FIGHTER_ANIMATION_BODY")}
            </MenuItem>
            <MenuItem onClick={() => add(true)}>
              {l10n("FIGHTER_ANIMATION_EFFECT")}
            </MenuItem>
          </DropdownButton>
        }
      >
        {l10n("FIELD_ANIMATIONS")}
      </SplitPaneHeader>
      <FlatList
        selectedId={String(selected)}
        items={items}
        setSelectedId={(_id, item) => select((item as AnimationItem).index)}
        height={(height ?? 0) - 30}
      >
        {({ item }) => (
          <EntityListItem
            type="animation"
            item={item}
            renderLabel={renderLabel}
            renderContextMenu={renderContextMenu}
          />
        )}
      </FlatList>
    </Pane>
  );
};
