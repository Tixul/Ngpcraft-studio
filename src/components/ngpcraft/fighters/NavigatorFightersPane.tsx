/*
 * NgpCraft: the fighters of the project (fighters/*.json), as the Sprites
 * section lists its sheets: select, + to make one, rename, copy, delete.
 */
import React, { useCallback, useMemo, useState } from "react";
import styled from "styled-components";
import API from "renderer/lib/api";
import l10n from "shared/lib/lang/l10n";
import { useAppDispatch, useAppSelector } from "store/hooks";
import {
  fightersActions,
  fightersViewActions,
} from "store/features/fighters/fightersState";
import {
  FighterData,
  fighterPath,
  freeFighterId,
} from "shared/lib/ngpcraft/fighterData";
import { FlatList } from "ui/lists/FlatList";
import { EntityListItem } from "ui/lists/EntityListItem";
import { SplitPaneHeader } from "ui/splitpane/SplitPaneHeader";
import { SplitPaneChildProps } from "ui/splitpane/SplitPaneVerticalContainer";
import { Button } from "ui/buttons/Button";
import { PlusIcon } from "ui/icons/Icons";
import { MenuDivider, MenuItem } from "ui/menu/Menu";

const Pane = styled.div`
  overflow: hidden;
`;

const COLLAPSED_SIZE = 30;

interface FighterItem {
  id: string;
  name: string;
  warning?: string;
}

const copyOf = (data: FighterData) =>
  JSON.parse(JSON.stringify(data)) as FighterData;

export const NavigatorFightersPane = ({
  height,
  onToggle,
}: SplitPaneChildProps) => {
  const dispatch = useAppDispatch();
  const fighters = useAppSelector(
    (state) => state.fightersDoc.present.fighters,
  );
  const unread = useAppSelector((state) => state.fightersView.unread);
  const selected = useAppSelector((state) => state.fightersView.selected);
  const [renameId, setRenameId] = useState("");

  const items: FighterItem[] = useMemo(
    () => [
      ...fighters.map(({ path, data }) => ({
        id: path,
        name: String(data.name || path),
      })),
      // Files the editor cannot open: shown, with the reason.
      ...unread
        .filter((u) => !fighters.some((f) => f.path === u.path))
        .map(({ path, error }) => ({
          id: path,
          name: path.replace(/^fighters\//, ""),
          warning: error,
        })),
    ],
    [fighters, unread],
  );

  const highlighted =
    fighters.find((f) => f.path === selected)?.path ?? fighters[0]?.path ?? "";

  const add = useCallback(
    (data: FighterData) => {
      const path = fighterPath(
        String(data.name || "fighter"),
        [...fighters, ...unread].map((f) => f.path),
      );
      dispatch(fightersActions.addFighter({ path, data }));
      dispatch(fightersViewActions.select(path));
      return path;
    },
    [dispatch, fighters, unread],
  );

  const onAdd = useCallback(async () => {
    const data = await API.ngpcraft.fighterTemplate();
    const name = l10n("FIGHTER_NEW_NAME");
    const path = add({
      ...data,
      name,
      id: freeFighterId(fighters.map((f) => f.data)),
    });
    setRenameId(path);
  }, [add, fighters]);

  const onRename = useCallback(
    (name: string) => {
      if (renameId && name.trim()) {
        dispatch(
          fightersActions.setFighterValue({
            path: renameId,
            at: ["name"],
            value: name.trim(),
          }),
        );
      }
      setRenameId("");
    },
    [dispatch, renameId],
  );

  const renderContextMenu = useCallback(
    (item: FighterItem) => {
      const fighter = fighters.find((f) => f.path === item.id);
      if (!fighter) {
        return undefined;
      }
      return [
        <MenuItem key="rename" onClick={() => setRenameId(item.id)}>
          {l10n("FIELD_RENAME")}
        </MenuItem>,
        <MenuItem
          key="copy"
          onClick={() =>
            add({
              ...copyOf(fighter.data),
              name: `${fighter.data.name ?? ""} 2`.trim(),
              id: freeFighterId(fighters.map((f) => f.data)),
            })
          }
        >
          {l10n("FIGHTER_DUPLICATE")}
        </MenuItem>,
        <MenuDivider key="div-delete" />,
        <MenuItem
          key="delete"
          onClick={() =>
            dispatch(fightersActions.removeFighter({ path: item.id }))
          }
        >
          {l10n("FIGHTER_DELETE")}
        </MenuItem>,
      ];
    },
    [add, dispatch, fighters],
  );

  return (
    <Pane style={{ height }}>
      <SplitPaneHeader
        onToggle={onToggle}
        collapsed={Math.floor(height ?? 0) <= COLLAPSED_SIZE}
        buttons={
          <Button
            variant="transparent"
            size="small"
            title={l10n("FIGHTER_ADD")}
            onClick={onAdd}
          >
            <PlusIcon />
          </Button>
        }
      >
        {l10n("NAV_FIGHTERS")}
      </SplitPaneHeader>
      <FlatList
        selectedId={highlighted}
        items={items}
        setSelectedId={(id) => dispatch(fightersViewActions.select(id))}
        height={(height ?? 0) - 30}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            setRenameId(highlighted);
          }
        }}
      >
        {({ item }) => (
          <EntityListItem
            type="actor"
            item={item}
            rename={renameId === item.id}
            onRename={onRename}
            onRenameCancel={() => setRenameId("")}
            renderContextMenu={renderContextMenu}
          />
        )}
      </FlatList>
    </Pane>
  );
};
