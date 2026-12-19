/*
 * NgpCraft: a number of a fighter file, kept within the type fight.h gives
 * it (shared/lib/ngpcraft/fighterData.ts *_KINDS).
 */
import React, { useCallback } from "react";
import styled from "styled-components";
import { NumberInput } from "ui/form/NumberInput";
import { Label } from "ui/form/Label";
import {
  clampToKind,
  KIND_RANGES,
  NumberKind,
} from "shared/lib/ngpcraft/fighterData";

const Wrapper = styled.div`
  flex: 1 1 0;
  min-width: 0;
`;

interface FighterNumberProps {
  name: string;
  label?: string;
  title?: string;
  kind: NumberKind;
  value: number | undefined;
  onChange: (value: number) => void;
}

export const FighterNumber = ({
  name,
  label,
  title,
  kind,
  value,
  onChange,
}: FighterNumberProps) => {
  const [min, max] = KIND_RANGES[kind];
  const onChangeInput = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const text = e.currentTarget.value;
      if (text === "" || text === "-") {
        return;
      }
      onChange(clampToKind(Number(text), kind));
    },
    [kind, onChange],
  );
  return (
    <Wrapper title={title}>
      {label && <Label htmlFor={name}>{label}</Label>}
      <NumberInput
        id={name}
        name={name}
        value={value ?? 0}
        min={min}
        max={max}
        onChange={onChangeInput}
      />
    </Wrapper>
  );
};

/** Bits of a number as check boxes: [bit, label]. */
interface FighterBitsProps {
  name: string;
  value: number;
  bits: [number, string][];
  onChange: (value: number) => void;
}

const Bits = styled.div`
  display: flex;
  flex-wrap: wrap;
  gap: 2px 10px;
  label {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
  }
`;

export const FighterBits = ({
  name,
  value,
  bits,
  onChange,
}: FighterBitsProps) => (
  <Bits>
    {bits.map(([bit, label]) => (
      <label key={bit}>
        <input
          type="checkbox"
          name={`${name}_${bit}`}
          checked={(value & bit) === bit}
          onChange={(e) =>
            onChange(
              e.currentTarget.checked ? value | bit : value & ~bit & 0xffff,
            )
          }
        />
        {label}
      </label>
    ))}
  </Bits>
);
