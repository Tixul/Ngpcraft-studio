/*
 * NgpCraft: the sidebar of the Fighters section: the name, then tabs as the
 * actor sidebar has them (a second row for the parts of a tab).
 */
import React from "react";
import styled from "styled-components";
import l10n from "shared/lib/lang/l10n";
import { useAppDispatch, useAppSelector } from "store/hooks";
import {
  FighterTab,
  fightersViewActions,
} from "store/features/fighters/fightersState";
import type { LoadedFighter } from "shared/lib/ngpcraft/fighterData";
import { Sidebar, SidebarColumn } from "ui/sidebars/Sidebar";
import { FormHeader } from "ui/form/layout/FormLayout";
import { EditableText } from "ui/form/EditableText";
import { StickyTabs, TabBar } from "ui/tabs/Tabs";
import { useFighterSetter } from "./fighterHooks";
import { FighterGeneralTab } from "./FighterGeneralTab";
import { FighterAnimationTab } from "./FighterAnimationTab";
import { FighterMovesTab, FighterShotsTab } from "./FighterMovesTab";
import { FighterCommandsTab } from "./FighterCommandsTab";
import { FighterAiTab, FighterScriptsTab } from "./FighterScriptsTab";

const File = styled.div`
  font-size: 10px;
  opacity: 0.6;
  padding: 0 10px 6px;
`;

type MainTab = "fighter" | "animation" | "moves" | "commands";

const MAIN_OF: Record<FighterTab, MainTab> = {
  fighter: "fighter",
  animation: "animation",
  moves: "moves",
  shots: "moves",
  commands: "commands",
  scripts: "commands",
  ai: "commands",
};

export const FighterSidebar = ({ fighter }: { fighter: LoadedFighter }) => {
  const dispatch = useAppDispatch();
  const tab = useAppSelector((state) => state.fightersView.tab);
  const animation = useAppSelector((state) => state.fightersView.animation);
  const step = useAppSelector((state) => state.fightersView.step);
  const set = useFighterSetter(fighter.path);
  const { data } = fighter;
  const main = MAIN_OF[tab];
  const setTab = (value: FighterTab) =>
    dispatch(fightersViewActions.setTab(value));
  const [scriptKind, setScriptKind] = React.useState<"scripts" | "poses">(
    "scripts",
  );

  const mainTabs: Record<MainTab, string> = {
    fighter: l10n("FIGHTER_TAB_FIGHTER"),
    animation: l10n("FIGHTER_TAB_ANIMATION"),
    moves: l10n("FIGHTER_TAB_MOVES"),
    commands: l10n("FIGHTER_TAB_COMMANDS"),
  };

  return (
    <Sidebar>
      <FormHeader>
        <EditableText
          name="fighterName"
          placeholder={l10n("FIGHTER_NEW_NAME")}
          value={String(data.name ?? "")}
          onChange={(e) => set(["name"], e.currentTarget.value)}
        />
      </FormHeader>
      <File>{fighter.path}</File>
      <SidebarColumn>
        <StickyTabs>
          <TabBar
            value={main}
            values={mainTabs}
            onChange={(value: MainTab) => setTab(value)}
          />
          {main === "moves" && (
            <TabBar
              variant="secondary"
              value={tab as "moves" | "shots"}
              values={{
                moves: l10n("FIGHTER_TAB_MOVES"),
                shots: l10n("FIGHTER_TAB_SHOTS"),
              }}
              onChange={setTab}
            />
          )}
          {main === "commands" && (
            <TabBar
              variant="secondary"
              value={tab as "commands" | "scripts" | "ai"}
              values={{
                commands: l10n("FIGHTER_TAB_COMMANDS"),
                scripts: l10n("FIGHTER_TAB_SCRIPTS"),
                ai: l10n("FIGHTER_TAB_AI"),
              }}
              onChange={setTab}
            />
          )}
          {tab === "scripts" && (
            <TabBar
              variant="secondary"
              value={scriptKind}
              values={{
                scripts: l10n("FIGHTER_TAB_SPECIAL_SCRIPTS"),
                poses: l10n("FIGHTER_TAB_POSES"),
              }}
              onChange={setScriptKind}
            />
          )}
        </StickyTabs>
        {tab === "fighter" && <FighterGeneralTab data={data} set={set} />}
        {tab === "animation" && (
          <FighterAnimationTab
            data={data}
            set={set}
            animation={animation}
            step={step}
          />
        )}
        {tab === "moves" && <FighterMovesTab data={data} set={set} />}
        {tab === "shots" && <FighterShotsTab data={data} set={set} />}
        {tab === "commands" && <FighterCommandsTab data={data} set={set} />}
        {tab === "scripts" && (
          <FighterScriptsTab data={data} set={set} kind={scriptKind} />
        )}
        {tab === "ai" && <FighterAiTab data={data} set={set} />}
      </SidebarColumn>
    </Sidebar>
  );
};
