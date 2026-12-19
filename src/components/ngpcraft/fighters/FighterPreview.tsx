/*
 * NgpCraft: one step of a fighter's animation, drawn from the feet as the
 * engine compares it: the view of the sprite sheet (its first animation; the
 * effects sheet from animation 512 on), the body box (blue) and the attack
 * box (red), half sizes from their centre (FIGHTING.md "Les animations").
 * Drag the picture to move it (dx, dy), a box to move it, its corner to size it.
 *
 * Where the picture goes: the V3 turns a GB Studio tile (x, y) into
 * (x - canvasOriginX, -y - canvasOriginY) from the actor (sprites.py
 * compile_sprite), the engine draws it at the feet + (dx - 8, dy - 16)
 * (fight_scene.c) and compares the boxes at the feet. The 16 lines are the
 * same for every picture, body and projectiles: shown here as the boxes see it.
 */
import React, { useCallback, useEffect, useRef, useState } from "react";
import styled from "styled-components";
import { useAppSelector } from "store/hooks";
import {
  spriteAnimationSelectors,
  spriteSheetSelectors,
  spriteStateSelectors,
} from "store/features/entities/entitiesSelectors";
import { MetaspriteCanvas } from "components/sprites/preview/MetaspriteCanvas";
import {
  EFFECT_ANIMATION,
  FighterData,
  FighterStep,
  STEP_ATTACK,
  STEP_BODY,
  stepIndex,
  StepField,
  clampToKind,
  STEP_KINDS,
} from "shared/lib/ngpcraft/fighterData";
import l10n from "shared/lib/lang/l10n";

const Stage = styled.div`
  position: absolute;
  inset: 0;
  overflow: hidden;
  background-color: ${(props) => props.theme.colors.document.background};
  background-image:
    linear-gradient(
      45deg,
      rgba(128, 128, 128, 0.08) 25%,
      transparent 25%,
      transparent 75%,
      rgba(128, 128, 128, 0.08) 75%
    ),
    linear-gradient(
      45deg,
      rgba(128, 128, 128, 0.08) 25%,
      transparent 25%,
      transparent 75%,
      rgba(128, 128, 128, 0.08) 75%
    );
  background-size: 16px 16px;
  background-position:
    0 0,
    8px 8px;
  user-select: none;
`;

const Picture = styled.div`
  position: absolute;
  cursor: move;
  canvas {
    display: block;
    image-rendering: pixelated;
  }
`;

const Missing = styled.div`
  position: absolute;
  left: 10px;
  top: 10px;
  right: 10px;
  font-size: 11px;
  opacity: 0.7;
`;

/** The metasprite of view `image` of a sheet: the frames of its first animation. */
export const useSheetView = (sheetId: string | undefined, image: number) =>
  useAppSelector((state) => {
    const sheet = sheetId
      ? spriteSheetSelectors.selectById(state, sheetId)
      : undefined;
    const stateId = sheet?.states[0];
    const spriteState = stateId
      ? spriteStateSelectors.selectById(state, stateId)
      : undefined;
    const animationId = spriteState?.animations[0];
    const animation = animationId
      ? spriteAnimationSelectors.selectById(state, animationId)
      : undefined;
    return {
      sheet,
      metaspriteId: animation?.frames[image] ?? "",
      views: animation?.frames.length ?? 0,
    };
  });

type Drag =
  | { kind: "picture"; x: number; y: number; step: FighterStep }
  | {
      kind: "move" | "size";
      box: "b" | "a";
      x: number;
      y: number;
      step: FighterStep;
    };

interface FighterPreviewProps {
  data: FighterData;
  animation: number;
  step: FighterStep | undefined;
  zoom: number;
  onChange: (step: FighterStep) => void;
}

export const FighterPreview = ({
  data,
  animation,
  step,
  zoom,
  onChange,
}: FighterPreviewProps) => {
  const stageRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 400, height: 300 });
  const [drag, setDrag] = useState<Drag | undefined>();
  const effect = animation >= EFFECT_ANIMATION;
  const sheetId = effect ? data.effects : data.sprite;
  const value = (field: StepField) => step?.[stepIndex(field)] ?? 0;
  const { sheet, metaspriteId } = useSheetView(sheetId, value("image"));

  useEffect(() => {
    const element = stageRef.current;
    if (!element) {
      return;
    }
    const observer = new ResizeObserver(() =>
      setSize({ width: element.clientWidth, height: element.clientHeight }),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // The feet: in the middle, three quarters down.
  const feetX = Math.round(size.width / 2);
  const feetY = Math.round(size.height * 0.75);
  const px = (x: number) => feetX + x * zoom;
  const py = (y: number) => feetY + y * zoom;

  const withFields = useCallback(
    (from: FighterStep, fields: Partial<Record<StepField, number>>) => {
      const next = [...from];
      for (const [field, v] of Object.entries(fields)) {
        const f = field as StepField;
        next[stepIndex(f)] = clampToKind(v ?? 0, STEP_KINDS[f]);
      }
      return next;
    },
    [],
  );

  useEffect(() => {
    if (!drag) {
      return;
    }
    const onMove = (e: MouseEvent) => {
      const dx = Math.round((e.clientX - drag.x) / zoom);
      const dy = Math.round((e.clientY - drag.y) / zoom);
      const s = drag.step;
      const get = (field: StepField) => s[stepIndex(field)] ?? 0;
      if (drag.kind === "picture") {
        onChange(withFields(s, { ox: get("ox") + dx, oy: get("oy") + dy }));
      } else if (drag.kind === "move") {
        onChange(
          withFields(s, {
            [`${drag.box}x`]: get(`${drag.box}x` as StepField) + dx,
            [`${drag.box}y`]: get(`${drag.box}y` as StepField) + dy,
          }),
        );
      } else {
        // The corner: the box grows on both sides (half sizes).
        onChange(
          withFields(s, {
            [`${drag.box}w`]: Math.max(
              0,
              get(`${drag.box}w` as StepField) + dx,
            ),
            [`${drag.box}h`]: Math.max(
              0,
              get(`${drag.box}h` as StepField) + dy,
            ),
          }),
        );
      }
    };
    const onUp = () => setDrag(undefined);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [drag, onChange, withFields, zoom]);

  const startDrag =
    (kind: Drag["kind"], box?: "b" | "a") => (e: React.MouseEvent) => {
      if (!step || e.button !== 0) {
        return;
      }
      e.stopPropagation();
      e.preventDefault();
      setDrag(
        kind === "picture"
          ? { kind, x: e.clientX, y: e.clientY, step }
          : { kind, box: box ?? "b", x: e.clientX, y: e.clientY, step },
      );
    };

  const width = sheet?.canvasWidth ?? 0;
  const height = sheet?.canvasHeight ?? 0;
  const left =
    value("ox") - Math.max(0, width / 2 - 8) - (sheet?.canvasOriginX ?? 0) - 8;
  const top = value("oy") - height - (sheet?.canvasOriginY ?? 0) + 8;
  const flags = value("flags");

  const box = (b: "b" | "a", colour: string, on: boolean) => {
    const x = value(`${b}x` as StepField);
    const y = value(`${b}y` as StepField);
    const w = value(`${b}w` as StepField);
    const h = value(`${b}h` as StepField);
    if (!w && !h && !on) {
      return null;
    }
    return (
      <g opacity={on ? 1 : 0.35}>
        <rect
          x={px(x - w)}
          y={py(y - h)}
          width={Math.max(1, 2 * w * zoom)}
          height={Math.max(1, 2 * h * zoom)}
          fill={colour}
          fillOpacity={0.18}
          stroke={colour}
          strokeWidth={1}
          style={{ cursor: "move", pointerEvents: "all" }}
          onMouseDown={startDrag("move", b)}
        />
        <rect
          x={px(x + w) - 4}
          y={py(y + h) - 4}
          width={8}
          height={8}
          fill={colour}
          style={{ cursor: "nwse-resize", pointerEvents: "all" }}
          onMouseDown={startDrag("size", b)}
        />
      </g>
    );
  };

  return (
    <Stage ref={stageRef}>
      {metaspriteId && sheet && (
        <Picture
          style={{
            left: px(left),
            top: py(top),
            width: width * zoom,
            height: height * zoom,
          }}
          onMouseDown={startDrag("picture")}
        >
          <div
            style={{
              transform: `scale(${zoom})`,
              transformOrigin: "0 0",
              width,
              height,
            }}
          >
            <MetaspriteCanvas
              spriteSheetId={sheet.id}
              metaspriteId={metaspriteId}
            />
          </div>
        </Picture>
      )}
      <svg
        width={size.width}
        height={size.height}
        style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none" }}
      >
        <line
          x1={0}
          x2={size.width}
          y1={feetY}
          y2={feetY}
          stroke="#888"
          strokeDasharray="4 3"
        />
        <line
          x1={feetX}
          x2={feetX}
          y1={feetY - 6}
          y2={feetY + 6}
          stroke="#888"
        />
        {step && box("b", "#3b82f6", (flags & STEP_BODY) !== 0)}
        {step && box("a", "#ef4444", (flags & STEP_ATTACK) !== 0)}
      </svg>
      {!sheetId && (
        <Missing>
          {effect ? l10n("FIGHTER_NO_EFFECTS") : l10n("FIGHTER_NO_SPRITE")}
        </Missing>
      )}
      {!step && <Missing>{l10n("FIGHTER_NO_STEP")}</Missing>}
    </Stage>
  );
};
