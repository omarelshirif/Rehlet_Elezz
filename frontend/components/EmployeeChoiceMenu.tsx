"use client";

import FilterMenu from "@/components/FilterMenu";

interface Props {
  label: string;
  /** What is chosen now; anything that isn't one of the choices reads as "all". */
  value: string | undefined;
  choices: readonly { value: string; label: string }[];
  onChoose: (value: string | undefined) => void;
}

/** A list filter with one answer out of a few: "الكل" and the choices, in a filter menu. */
export default function EmployeeChoiceMenu({ label, value, choices, onChoose }: Props) {
  const chosen = choices.find((choice) => choice.value === value);
  return (
    <FilterMenu label={label} summary={chosen?.label}>
      {(close) => (
        <div className="flex flex-col gap-1 p-2" role="radiogroup" aria-label={label}>
          {[{ value: undefined, label: "الكل" }, ...choices].map((choice) => {
            const selected = chosen ? chosen.value === choice.value : !choice.value;
            return (
              <button
                key={choice.label}
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => {
                  onChoose(choice.value);
                  close();
                }}
                className={`option ${selected ? "is-on" : ""}`}
              >
                {choice.label}
              </button>
            );
          })}
        </div>
      )}
    </FilterMenu>
  );
}
