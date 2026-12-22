import { useState } from "react";
import { suggest, remap, type Recipe, type Plan } from "./recipe";

export function RecipeMapping({
  recipe,
  names,
  onCancel,
  onConfirm,
}: {
  recipe: Recipe;
  names: string[];
  onCancel: () => void;
  onConfirm: (plan: Plan) => void;
}) {
  const [targets, setTargets] = useState(() => suggest(recipe.columns, names));
  const conflict = targets.map(
    (target, i) =>
      target >= 0 && targets.some((other, j) => other === target && i !== j),
  );
  const missing = targets.includes(-1);
  return (
    <div className="recipe-map">
      <h3>Match recipe columns</h3>
      <p>
        Check each suggested match. Confirming replaces your draft steps. Review
        a new preview before publishing.
      </p>
      {recipe.columns.map((column, i) => (
        <label key={column}>
          <span>
            {column}
            {recipe.plan.protected.includes(i) && " · Protected"}
          </span>
          <select
            aria-label={`Map ${column}`}
            aria-invalid={targets[i] < 0 || conflict[i]}
            value={targets[i]}
            onChange={(e) => {
              const next = [...targets];
              next[i] = Number(e.target.value);
              setTargets(next);
            }}
          >
            <option value={-1}>Choose a column</option>
            {names.map((name, j) => (
              <option value={j} key={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
      ))}
      {conflict.some(Boolean) && (
        <p role="alert">Choose a different column for each header.</p>
      )}
      {missing && (
        <p role="alert">
          {names.length < targets.length
            ? "This dataset has too few columns. Choose another recipe."
            : "Choose a match for each unresolved header."}
        </p>
      )}
      <button
        className="primary"
        disabled={missing || conflict.some(Boolean)}
        onClick={() => onConfirm(remap(recipe, targets, names.length))}
      >
        Confirm mapping
      </button>
      <button onClick={onCancel}>Cancel import</button>
    </div>
  );
}
