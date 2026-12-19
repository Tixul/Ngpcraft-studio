/*
 * NgpCraft: the Fighters section (View > Fighters, Ctrl+9): the fighters of
 * FIGHTING scenes, laid out as the Sprites section: the fighters and their
 * animations on the left, the step drawn from the feet in the middle with the
 * steps below, the numbers on the right. Saved with the project; "Play" uses
 * the fighters as they are here, saved or not.
 */
import React, {
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import styled, { ThemeContext } from "styled-components";
import debounce from "lodash/debounce";
import l10n from "shared/lib/lang/l10n";
import useResizable from "ui/hooks/use-resizable";
import useWindowSize from "ui/hooks/use-window-size";
import {
  SplitPaneHorizontalDivider,
  SplitPaneVerticalDivider,
} from "ui/splitpane/SplitPaneDivider";
import SplitPaneVerticalContainer, {
  SplitPaneLayout,
} from "ui/splitpane/SplitPaneVerticalContainer";
import { SplitPaneHeader } from "ui/splitpane/SplitPaneHeader";
import { ZoomButton } from "ui/buttons/ZoomButton";
import editorActions from "store/features/editor/editorActions";
import { fightersViewActions } from "store/features/fighters/fightersState";
import { clampSidebarWidth } from "renderer/lib/window/sidebar";
import { useAppDispatch, useAppSelector } from "store/hooks";
import { FighterStep, stepIndex } from "shared/lib/ngpcraft/fighterData";
import { NavigatorFightersPane } from "./NavigatorFightersPane";
import { NavigatorFighterAnimationsPane } from "./NavigatorFighterAnimationsPane";
import { FighterPreview } from "./FighterPreview";
import { FighterTimeline } from "./FighterTimeline";
import { FighterSidebar } from "./FighterSidebar";
import { useFighterSetter, useSelectedFighter } from "./fighterHooks";
import { animationTitle } from "./fighterLabels";

const Wrapper = styled.div`
  display: flex;
  width: 100%;
`;

const Empty = styled.div`
  padding: 30px;
  max-width: 460px;
  line-height: 1.5;
  font-size: 13px;
`;

const ZoomBar = styled.div`
  position: absolute;
  right: 10px;
  top: 10px;
  z-index: 1;
`;

const defaultPaneLayout: SplitPaneLayout[] = [
  { type: "fixed", size: 180 },
  { type: "fill", initialMinSize: 200 },
];

const ZOOMS = [1, 2, 3, 4, 6, 8];
// The engine counts steps in ticks of 1/60 s.
const TICK_MS = 1000 / 60;

const FightersPage = () => {
  const dispatch = useAppDispatch();
  const themeContext = useContext(ThemeContext);
  const fighter = useSelectedFighter();
  const set = useFighterSetter(fighter?.path);
  const animation = useAppSelector((state) => state.fightersView.animation);
  const selectedStep = useAppSelector((state) => state.fightersView.step);
  const worldSidebarWidth = useAppSelector(
    (state) => state.editor.worldSidebarWidth,
  );
  const navigatorSidebarWidth = useAppSelector(
    (state) => state.editor.navigatorSidebarWidth,
  );
  const windowSize = useWindowSize();
  const windowWidth = windowSize.width || 0;
  const windowHeight = windowSize.height || 0;
  const [zoom, setZoom] = useState(3);
  const [playing, setPlaying] = useState(false);
  const [playStep, setPlayStep] = useState(0);

  const [leftPaneWidth, , startLeftPaneResize] = useResizable({
    initialSize: navigatorSidebarWidth,
    direction: "right",
    minSize: 200,
    maxSize: Math.max(201, windowWidth - 500),
  });
  const [rightPaneWidth, , onResizeRight] = useResizable({
    initialSize: worldSidebarWidth,
    direction: "left",
    minSize: 280,
    maxSize: Math.max(281, windowWidth - 400),
  });
  const [timelineHeight, setTimelineHeight, onResizeTimeline] = useResizable({
    initialSize: 140,
    direction: "top",
    minSize: 30,
    maxSize: windowHeight - 100,
  });

  const storeWidths = useRef(
    debounce((left: number, right: number) => {
      dispatch(editorActions.resizeWorldSidebar(clampSidebarWidth(right)));
      dispatch(editorActions.resizeNavigatorSidebar(left));
    }, 100),
  );
  useEffect(
    () => storeWidths.current(leftPaneWidth, rightPaneWidth),
    [leftPaneWidth, rightPaneWidth],
  );

  const anim = fighter?.data.animations[animation];
  const frames = useMemo(() => anim?.frames ?? [], [anim]);
  const shown = playing ? playStep : selectedStep;
  const step: FighterStep | undefined = frames[shown];

  // Play: each step for its number of ticks.
  useEffect(() => {
    if (!playing || frames.length === 0) {
      return;
    }
    const loop = !!anim?.loop;
    const duration = Math.max(1, frames[playStep]?.[stepIndex("dur")] ?? 1);
    const timer = window.setTimeout(() => {
      if (playStep + 1 < frames.length) {
        setPlayStep(playStep + 1);
      } else if (loop) {
        setPlayStep(0);
      } else {
        setPlaying(false);
      }
    }, duration * TICK_MS);
    return () => window.clearTimeout(timer);
  }, [anim, frames, playStep, playing]);

  useEffect(() => {
    setPlaying(false);
  }, [animation, fighter?.path]);

  const onPlay = useCallback((on: boolean) => {
    setPlayStep(0);
    setPlaying(on);
  }, []);

  const onChangeStep = useCallback(
    (next: FighterStep) =>
      set(["animations", animation, "frames", shown], next),
    [animation, set, shown],
  );

  const zoomIndex = ZOOMS.indexOf(zoom);

  return (
    <Wrapper>
      <div
        style={{
          width: leftPaneWidth,
          background: themeContext?.colors.sidebar.background,
          overflow: "hidden",
          position: "relative",
        }}
      >
        <SplitPaneVerticalContainer
          height={windowHeight - 38}
          defaultLayout={defaultPaneLayout}
        >
          <NavigatorFightersPane />
          {fighter && (
            <NavigatorFighterAnimationsPane data={fighter.data} set={set} />
          )}
        </SplitPaneVerticalContainer>
      </div>
      <SplitPaneHorizontalDivider onMouseDown={startLeftPaneResize} />
      <div
        style={{
          flex: "1 1 0",
          minWidth: 0,
          overflow: "hidden",
          background: themeContext?.colors.background,
          color: themeContext?.colors.text,
          height: windowHeight - 38,
          position: "relative",
          display: "flex",
          flexDirection: "column",
        }}
      >
        {!fighter && (
          <Empty>
            <p>{l10n("FIGHTER_EMPTY")}</p>
            <p>{l10n("FIGHTER_EMPTY_INFO")}</p>
          </Empty>
        )}
        {fighter && (
          <>
            <div style={{ flexGrow: 1, position: "relative" }}>
              <ZoomBar>
                <ZoomButton
                  zoom={zoom * 100}
                  size="small"
                  title={l10n("TOOLBAR_ZOOM_RESET")}
                  titleIn={l10n("TOOLBAR_ZOOM_IN")}
                  titleOut={l10n("TOOLBAR_ZOOM_OUT")}
                  onZoomIn={() =>
                    setZoom(ZOOMS[Math.min(ZOOMS.length - 1, zoomIndex + 1)])
                  }
                  onZoomOut={() => setZoom(ZOOMS[Math.max(0, zoomIndex - 1)])}
                  onZoomReset={() => setZoom(3)}
                />
              </ZoomBar>
              <FighterPreview
                data={fighter.data}
                animation={animation}
                step={step}
                zoom={zoom}
                onChange={onChangeStep}
              />
            </div>
            <SplitPaneVerticalDivider onMouseDown={onResizeTimeline} />
            <SplitPaneHeader
              onToggle={() => setTimelineHeight(timelineHeight > 30 ? 30 : 140)}
              collapsed={timelineHeight <= 30}
            >
              {l10n("FIGHTER_STEPS")}: {animationTitle(fighter.data, animation)}
            </SplitPaneHeader>
            {timelineHeight > 30 && (
              <div style={{ height: timelineHeight - 30 }}>
                <FighterTimeline
                  data={fighter.data}
                  animation={animation}
                  selected={shown}
                  playing={playing}
                  onSelect={(n) => {
                    setPlaying(false);
                    dispatch(fightersViewActions.selectStep(n));
                  }}
                  onPlay={onPlay}
                  onChangeFrames={(next, select) => {
                    set(["animations", animation, "frames"], next);
                    dispatch(fightersViewActions.selectStep(select));
                  }}
                  onChangeLoop={(loop) =>
                    set(["animations", animation, "loop"], loop || undefined)
                  }
                />
              </div>
            )}
          </>
        )}
      </div>
      <SplitPaneHorizontalDivider onMouseDown={onResizeRight} />
      <div
        style={{
          width: rightPaneWidth,
          background: themeContext?.colors.sidebar.background,
          height: "100%",
          overflow: "hidden",
          position: "relative",
        }}
      >
        {fighter && <FighterSidebar key={fighter.path} fighter={fighter} />}
      </div>
    </Wrapper>
  );
};

export default FightersPage;
