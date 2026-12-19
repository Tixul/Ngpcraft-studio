/*
 * NgpCraft: controls the tabs of the Fighters section share: a list bar
 * (choose an entry, add, copy, delete, move), the selects of an animation, a
 * move, a state, a command, and a grid of numbers named after their field.
 */
import React, { useMemo } from "react";
import styled from "styled-components";
import { SingleValue } from "react-select";
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import {
  FighterData,
  FighterRecord,
  listedAnimations,
  NORMAL_STATES,
  NumberKind,
  SCRIPTS_MAX,
  STATE_SCRIPT,
} from "shared/lib/ngpcraft/fighterData";
import { Select } from "ui/form/Select";
import { Label } from "ui/form/Label";
import { Button } from "ui/buttons/Button";
import {
  CaretDownIcon,
  CaretUpIcon,
  CopyIcon,
  PlusIcon,
  TrashIcon,
} from "ui/icons/Icons";
import { animationTitle, commandLabel } from "./fighterLabels";
import { FighterNumber } from "./FighterNumber";

interface Option {
  value: number;
  label: string;
}

export const Grid = styled.div<{ $columns?: number }>`
  display: grid;
  grid-template-columns: repeat(${(props) => props.$columns ?? 3}, 1fr);
  gap: 6px 8px;
  width: 100%;
`;

export const Wide = styled.div`
  grid-column: 1 / -1;
`;

export const Info = styled.div`
  font-size: 11px;
  opacity: 0.75;
  line-height: 1.4;
`;

const BarRow = styled.div`
  display: flex;
  align-items: center;
  gap: 2px;
  width: 100%;
  > :first-child {
    flex-grow: 1;
    min-width: 0;
  }
`;

const fieldLabel = (field: string) =>
  l10n(`FIGHTER_F_${field.toUpperCase()}` as L10NKey);

/** A Select over numbers, with the value kept when it is not in the list. */
export const NumberSelect = ({
  name,
  value,
  options,
  onChange,
}: {
  name: string;
  value: number;
  options: Option[];
  onChange: (value: number) => void;
}) => {
  const current = options.find((o) => o.value === value) ?? {
    value,
    label: String(value),
  };
  return (
    <Select
      name={name}
      value={current}
      options={options}
      onChange={(o: SingleValue<Option>) => o && onChange(o.value)}
    />
  );
};

export const LabelledSelect = ({
  name,
  label,
  ...props
}: {
  name: string;
  label: string;
  value: number;
  options: Option[];
  onChange: (value: number) => void;
}) => (
  <div style={{ minWidth: 0 }}>
    <Label htmlFor={name}>{label}</Label>
    <NumberSelect name={name} {...props} />
  </div>
);

export const useAnimationOptions = (data: FighterData, effects = false) =>
  useMemo(
    () =>
      listedAnimations(data)
        .filter((n) => (effects ? n >= 512 : n < 512))
        .map((n) => ({ value: n, label: animationTitle(data, n) })),
    [data, effects],
  );

export const useMoveOptions = (data: FighterData, none = false) =>
  useMemo(
    () => [
      ...(none ? [{ value: 0, label: l10n("FIELD_NONE") }] : []),
      ...data.moves.map((_, n) => ({
        value: n + 1,
        label: l10n("FIGHTER_MOVE_N", { n: n + 1 }),
      })),
    ],
    [data.moves, none],
  );

export const useStateOptions = (data: FighterData) =>
  useMemo(() => {
    const scripts = Object.keys(data.scripts ?? {})
      .map(Number)
      .filter((n) => n < SCRIPTS_MAX)
      .sort((a, b) => a - b);
    return [
      ...NORMAL_STATES.map(([value, name]) => ({
        value,
        label: l10n(`FIGHTER_STATE_${name}` as L10NKey),
      })),
      ...scripts.map((n) => ({
        value: STATE_SCRIPT + n,
        label: l10n("FIGHTER_STATE_SCRIPT", { n }),
      })),
    ];
  }, [data.scripts]);

/** The commands of `detect`: the bit a special or a mask uses, and its arrows. */
export const useDetectOptions = (data: FighterData) =>
  useMemo(
    () =>
      (data.detect ?? []).map((command, rank) => ({
        value: 1 << rank,
        label: commandLabel(command),
      })),
    [data.detect],
  );

/** Numbers of a record, named FIGHTER_F_<field>. */
export const RecordNumbers = ({
  name,
  record,
  kinds,
  fields,
  columns,
  onChange,
}: {
  name: string;
  record: FighterRecord;
  kinds: Record<string, NumberKind>;
  fields: string[];
  columns?: number;
  onChange: (field: string, value: number) => void;
}) => (
  <Grid $columns={columns}>
    {fields.map((field) => (
      <FighterNumber
        key={field}
        name={`${name}_${field}`}
        label={fieldLabel(field)}
        kind={kinds[field]}
        value={record[field]}
        onChange={(v) => onChange(field, v)}
      />
    ))}
  </Grid>
);

/** Choose an entry of a list, and change the list. numbered: other parts
 * use the place of an entry (moves, projectiles, commands): entries are only
 * added at the end and only the last one is deleted. */
export const ListBar = <T,>({
  name,
  items,
  selected,
  numbered,
  labelOf,
  make,
  onSelect,
  onChange,
}: {
  name: string;
  items: T[];
  selected: number;
  numbered?: boolean;
  labelOf: (item: T, index: number) => string;
  make: () => T;
  onSelect: (index: number) => void;
  onChange: (items: T[], select: number) => void;
}) => {
  const options = items.map((item, n) => ({
    value: n,
    label: labelOf(item, n),
  }));
  const current = items[selected];
  const swap = (to: number) => {
    const next = [...items];
    [next[selected], next[to]] = [next[to], next[selected]];
    onChange(next, to);
  };
  return (
    <BarRow>
      {items.length > 0 ? (
        <NumberSelect
          name={name}
          value={Math.min(selected, items.length - 1)}
          options={options}
          onChange={onSelect}
        />
      ) : (
        <Info>{l10n("FIGHTER_LIST_EMPTY")}</Info>
      )}
      <Button
        size="small"
        variant="transparent"
        title={l10n("FIGHTER_LIST_ADD")}
        onClick={() => onChange([...items, make()], items.length)}
      >
        <PlusIcon />
      </Button>
      <Button
        size="small"
        variant="transparent"
        title={l10n("FIGHTER_LIST_COPY")}
        disabled={current === undefined}
        onClick={() =>
          onChange(
            [...items, JSON.parse(JSON.stringify(current)) as T],
            items.length,
          )
        }
      >
        <CopyIcon />
      </Button>
      {!numbered && (
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_LIST_UP")}
          disabled={selected <= 0 || current === undefined}
          onClick={() => swap(selected - 1)}
        >
          <CaretUpIcon />
        </Button>
      )}
      {!numbered && (
        <Button
          size="small"
          variant="transparent"
          title={l10n("FIGHTER_LIST_DOWN")}
          disabled={selected >= items.length - 1}
          onClick={() => swap(selected + 1)}
        >
          <CaretDownIcon />
        </Button>
      )}
      <Button
        size="small"
        variant="transparent"
        title={
          numbered
            ? l10n("FIGHTER_LIST_DELETE_LAST")
            : l10n("FIGHTER_LIST_DELETE")
        }
        disabled={
          current === undefined || (numbered && selected !== items.length - 1)
        }
        onClick={() =>
          onChange(
            items.filter((_, n) => n !== selected),
            Math.max(0, selected - 1),
          )
        }
      >
        <TrashIcon />
      </Button>
    </BarRow>
  );
};
