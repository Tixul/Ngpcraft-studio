/*
 * NgpCraft: the fight of a FIGHTING scene, in the scene sidebar: the list of
 * the fighters a player can choose, the sheet of the messages and the places
 * of the bars. Stored in ngpcraft.json resources.<scene id>.fighting
 * (shared/lib/ngpcraft/fighting.ts). Who fights, the levels, the time and the
 * rounds are engine fields, shown by the gear next to the scene type.
 */
import React, { useCallback, useMemo, useState } from "react";
import styled from "styled-components";
import { SingleValue } from "react-select";
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import { useAppDispatch, useAppSelector } from "store/hooks";
import { actions as ngpcraftActions } from "store/features/ngpcraft/ngpcraftState";
import { sceneSelectors } from "store/features/entities/entitiesSelectors";
import { getNgpcResourceSetting } from "shared/lib/ngpcraft/projectExtension";
import {
  DEFAULT_HUD,
  FLOOR_DEFAULT,
  FLOOR_MARGIN,
  STAGE_MIN,
  FighterFile,
  FightingSetting,
  HUD_COLUMNS,
  HudBar,
  HudKey,
  HudPlace,
  hudRows,
  isFightingSetting,
  nextFighter,
  NGPC_FIGHTING_KEY,
  withHudElement,
  withHudValue,
} from "shared/lib/ngpcraft/fighting";
import { SpriteSheetSelectButton } from "components/forms/SpriteSheetSelectButton";
import { FormField, FormRow } from "ui/form/layout/FormLayout";
import { FormInfo } from "ui/form/FormInfo";
import { CheckboxField } from "ui/form/CheckboxField";
import { Input } from "ui/form/Input";
import { Select } from "ui/form/Select";
import { SliderField } from "ui/form/SliderField";
import { Button } from "ui/buttons/Button";
import { Alert } from "ui/alerts/Alert";
import { useSecondBackground } from "./useSecondBackground";

const EMPTY: FightingSetting = { fighters: [] };

const HUD_LABELS: [HudKey, L10NKey][] = [
  ["energy", "FIELD_NGPC_FIGHT_HUD_ENERGY"],
  ["gauge", "FIELD_NGPC_FIGHT_HUD_GAUGE"],
  ["time", "FIELD_NGPC_FIGHT_HUD_TIME"],
  ["level", "FIELD_NGPC_FIGHT_HUD_LEVEL"],
  ["marks", "FIELD_NGPC_FIGHT_HUD_MARKS"],
  ["names", "FIELD_NGPC_FIGHT_HUD_NAMES"],
  ["portraits", "FIELD_NGPC_FIGHT_HUD_PORTRAITS"],
];

const Column = styled.div`
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  font-size: 11px;
`;

const Row = styled.div`
  display: flex;
  align-items: center;
  gap: 4px;
`;

const Index = styled.span`
  width: 14px;
  text-align: right;
  opacity: 0.7;
`;

const Grow = styled.div`
  flex: 1 1 auto;
  min-width: 0;
`;

const SmallInput = styled(Input)`
  width: 44px;
  flex: 0 0 44px;
`;

const ColorInput = styled.input`
  width: 24px;
  height: 20px;
  padding: 0;
  border: 0;
  background: transparent;
`;

interface ColorFieldProps {
  title: string;
  value: string;
  onChange: (value: string) => void;
}

// The picker sends a change per mouse move: stored once, when it closes.
const ColorField = ({ title, value, onChange }: ColorFieldProps) => {
  const [draft, setDraft] = useState<string | undefined>();
  return (
    <ColorInput
      type="color"
      title={title}
      value={`#${draft ?? value}`}
      onChange={(e) => setDraft(e.currentTarget.value.slice(1))}
      onBlur={() => {
        if (draft && draft !== value) {
          onChange(draft);
        }
        setDraft(undefined);
      }}
    />
  );
};

interface PlaceFieldsProps {
  hudKey: HudKey;
  place: HudPlace | HudBar;
  side?: number;
  onChange: (patch: Partial<HudBar>) => void;
}

const PlaceFields = ({ hudKey, place, side, onChange }: PlaceFieldsProps) => {
  const rows = hudRows(hudKey);
  const whole = (text: string, min: number, max: number) =>
    Math.max(min, Math.min(max, Math.round(Number(text) || 0)));
  // A row between the bars' rows goes to the nearest one, on the way it moves.
  const toRow = (text: string) => {
    const wanted = Number(text) || 0;
    const ordered = wanted < place.y ? [...rows].reverse() : rows;
    const next = ordered.find((r) =>
      wanted < place.y ? r <= wanted : r >= wanted,
    );
    return next ?? place.y;
  };
  return (
    <Row>
      <Index>{side === undefined ? "" : side + 1}</Index>
      x
      <SmallInput
        type="number"
        min={0}
        max={HUD_COLUMNS - 1}
        value={place.x}
        onChange={(e) =>
          onChange({ x: whole(e.currentTarget.value, 0, HUD_COLUMNS - 1) })
        }
      />
      y
      <SmallInput
        type="number"
        min={rows[0]}
        max={rows[rows.length - 1]}
        value={place.y}
        onChange={(e) => onChange({ y: toRow(e.currentTarget.value) })}
      />
      {"w" in place ? (
        <>
          ↔
          <SmallInput
            type="number"
            min={1}
            max={HUD_COLUMNS - place.x}
            value={place.w}
            onChange={(e) =>
              onChange({
                w: whole(e.currentTarget.value, 1, HUD_COLUMNS - place.x),
              })
            }
          />
          <ColorField
            title={l10n("FIELD_NGPC_FIGHT_HUD_FULL")}
            value={place.full}
            onChange={(full) => onChange({ full })}
          />
          <ColorField
            title={l10n("FIELD_NGPC_FIGHT_HUD_EMPTY")}
            value={place.empty}
            onChange={(empty) => onChange({ empty })}
          />
        </>
      ) : (
        hudKey !== "portraits" &&
        // One colour for both sides (V3 fighting.py).
        side !== 1 && (
          <ColorField
            title={l10n("FIELD_NGPC_FIGHT_HUD_COLOR")}
            value={place.color ?? "ffffff"}
            onChange={(color) => onChange({ color })}
          />
        )
      )}
    </Row>
  );
};

interface FighterOption {
  value: string;
  label: string;
}

interface NgpcFightingProps {
  sceneId: string;
}

export const NgpcFighting = ({ sceneId }: NgpcFightingProps) => {
  const dispatch = useAppDispatch();
  const stored = useAppSelector((state) =>
    getNgpcResourceSetting(
      state.ngpcraft.extension,
      sceneId,
      NGPC_FIGHTING_KEY,
    ),
  );
  const second = useSecondBackground(sceneId);
  // A fight has no actor and no trigger: the V3 refuses them.
  const hasActors = useAppSelector((state) => {
    const scene = sceneSelectors.selectById(state, sceneId);
    return !!scene && scene.actors.length + scene.triggers.length > 0;
  });
  const sceneWidth = useAppSelector(
    (state) => (sceneSelectors.selectById(state, sceneId)?.width ?? 0) * 8,
  );
  const sceneHeight = useAppSelector(
    (state) => (sceneSelectors.selectById(state, sceneId)?.height ?? 0) * 8,
  );
  // The V3 wants a background of 160x160 at least; the floor goes lower
  // only when the background is taller than that.
  const stageTooSmall = sceneWidth < STAGE_MIN || sceneHeight < STAGE_MIN;
  const floorMax = Math.max(FLOOR_DEFAULT, sceneHeight - FLOOR_MARGIN);
  const setting = isFightingSetting(stored) ? stored : EMPTY;
  // The fighters of the project, as the Fighters section edits them.
  const loadedFighters = useAppSelector(
    (state) => state.fightersDoc.present.fighters,
  );
  const files: FighterFile[] = useMemo(
    () =>
      loadedFighters.map(({ path, data }) => ({
        path,
        name: String(data.name || path.replace(/^.*\/|\.json$/g, "")),
      })),
    [loadedFighters],
  );

  const save = useCallback(
    (value: FightingSetting) => {
      dispatch(
        ngpcraftActions.setResourceSetting({
          resourceId: sceneId,
          key: NGPC_FIGHTING_KEY,
          value,
        }),
      );
    },
    [dispatch, sceneId],
  );

  const options: FighterOption[] = useMemo(
    () => (files ?? []).map((f) => ({ value: f.path, label: f.name })),
    [files],
  );

  const added = nextFighter(setting, files ?? []);
  // The first fighter brings the usual bars with it.
  const onAdd = () =>
    added &&
    save({
      ...setting,
      fighters: [...setting.fighters, added],
      hud: setting.hud ?? DEFAULT_HUD,
    });

  return (
    <>
      {hasActors && (
        <FormRow>
          <Alert variant="warning">{l10n("FIELD_NGPC_FIGHT_ACTORS")}</Alert>
        </FormRow>
      )}
      {stageTooSmall && (
        <FormRow>
          <Alert variant="warning">
            {l10n("FIELD_NGPC_FIGHT_SMALL_STAGE", {
              width: sceneWidth,
              height: sceneHeight,
            })}
          </Alert>
        </FormRow>
      )}
      {!second && (
        <FormRow>
          <Alert variant="warning">{l10n("FIELD_NGPC_FIGHT_NO_PLANE")}</Alert>
        </FormRow>
      )}
      <FormRow>
        <FormField
          name="ngpcFighters"
          label={l10n("FIELD_NGPC_FIGHT_FIGHTERS")}
        >
          <Column>
            {setting.fighters.map((fighter, index) => (
              <Row key={fighter}>
                <Index>{index}</Index>
                <Grow>
                  <Select
                    value={
                      options.find((o) => o.value === fighter) ?? {
                        value: fighter,
                        label: fighter,
                      }
                    }
                    options={options.filter(
                      (o) =>
                        o.value === fighter ||
                        !setting.fighters.includes(o.value),
                    )}
                    onChange={(o: SingleValue<FighterOption>) =>
                      o &&
                      save({
                        ...setting,
                        fighters: setting.fighters.map((f, i) =>
                          i === index ? o.value : f,
                        ),
                      })
                    }
                  />
                </Grow>
                {index > 0 && (
                  <Button
                    size="small"
                    variant="transparent"
                    title={l10n("FIELD_NGPC_FIGHT_FIGHTER_UP")}
                    onClick={() => {
                      const next = [...setting.fighters];
                      next.splice(index - 1, 0, ...next.splice(index, 1));
                      save({ ...setting, fighters: next });
                    }}
                  >
                    ↑
                  </Button>
                )}
                <Button
                  size="small"
                  variant="transparent"
                  title={l10n("FIELD_REMOVE")}
                  onClick={() =>
                    save({
                      ...setting,
                      fighters: setting.fighters.filter((_, i) => i !== index),
                    })
                  }
                >
                  ✕
                </Button>
              </Row>
            ))}
            {files?.length === 0 && (
              <div>{l10n("FIELD_NGPC_FIGHT_FIGHTERS_NONE")}</div>
            )}
            {added && (
              <Button size="small" onClick={onAdd}>
                {l10n("FIELD_NGPC_FIGHT_FIGHTER_ADD")}
              </Button>
            )}
          </Column>
        </FormField>
      </FormRow>
      <FormRow>
        <FormInfo>{l10n("FIELD_NGPC_FIGHT_FIGHTERS_INFO")}</FormInfo>
      </FormRow>
      <FormRow>
        <FormField
          name="ngpcFightMessages"
          label={l10n("FIELD_NGPC_FIGHT_MESSAGES")}
        >
          <SpriteSheetSelectButton
            name="ngpcFightMessages"
            value={setting.messages}
            includeInfo
            optional
            optionalLabel={l10n("FIELD_NONE")}
            onChange={(id) => {
              const next = { ...setting };
              if (id) {
                next.messages = id;
              } else {
                delete next.messages;
              }
              save(next);
            }}
          />
        </FormField>
      </FormRow>
      <FormRow>
        <FormField name="ngpcFightFloor" label={l10n("FIELD_NGPC_FIGHT_FLOOR")}>
          {floorMax > FLOOR_DEFAULT ? (
            <SliderField
              name="ngpcFightFloor"
              value={setting.floor}
              placeholder={FLOOR_DEFAULT}
              min={FLOOR_DEFAULT}
              max={floorMax}
              onChange={(floor) => {
                const next = { ...setting };
                if (floor === undefined || floor === FLOOR_DEFAULT) {
                  delete next.floor;
                } else {
                  next.floor = Math.round(floor);
                }
                save(next);
              }}
            />
          ) : (
            // No other line fits in this background: nothing to choose.
            <Input
              id="ngpcFightFloor"
              value={setting.floor ?? FLOOR_DEFAULT}
              disabled
              readOnly
            />
          )}
        </FormField>
      </FormRow>
      <FormRow>
        <FormInfo>{l10n("FIELD_NGPC_FIGHT_FLOOR_DESC")}</FormInfo>
      </FormRow>
      <FormRow>
        <FormField name="ngpcFightHud" label={l10n("FIELD_NGPC_FIGHT_HUD")}>
          <Column>
            {HUD_LABELS.map(([key, label]) => {
              const element = setting.hud?.[key];
              const places = Array.isArray(element)
                ? element
                : element
                  ? [element]
                  : [];
              return (
                <React.Fragment key={key}>
                  <CheckboxField
                    name={`ngpcFightHud_${key}`}
                    label={l10n(label)}
                    checked={!!element}
                    onChange={(e) =>
                      save(
                        withHudElement(setting, key, e.currentTarget.checked),
                      )
                    }
                  />
                  {places.map((place, side) => (
                    <PlaceFields
                      key={side}
                      hudKey={key}
                      place={place}
                      side={places.length > 1 ? side : undefined}
                      onChange={(patch) =>
                        save(
                          withHudValue(setting, key, side === 1 ? 1 : 0, patch),
                        )
                      }
                    />
                  ))}
                </React.Fragment>
              );
            })}
          </Column>
        </FormField>
      </FormRow>
      <FormRow>
        <FormInfo>{l10n("FIELD_NGPC_FIGHT_HUD_INFO")}</FormInfo>
      </FormRow>
    </>
  );
};
