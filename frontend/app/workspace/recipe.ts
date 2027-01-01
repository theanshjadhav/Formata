export type Step = {
  type: string;
  column: number;
  option: string;
  value: string;
  mapping: Record<string, string>;
};
export type Plan = { operations: Step[]; protected: number[] };

export type Recipe = { columns: string[]; plan: Plan };

export function readRecipe(data: unknown): Recipe {
  const recipe = data as Recipe & { engine: string };
  const columns = recipe?.columns;
  const plan = recipe?.plan;
  const valid = (i: number) =>
    Number.isInteger(i) && i >= 0 && i < columns.length;
  if (
    recipe?.engine !== "1.0" ||
    !Array.isArray(columns) ||
    !columns.length ||
    columns.length > 100 ||
    columns.some(
      (c) => typeof c !== "string" || !c.trim() || Array.from(c).length > 256,
    ) ||
    new Set(columns).size !== columns.length ||
    !Array.isArray(plan?.protected) ||
    !plan.protected.every(valid) ||
    !Array.isArray(plan.operations) ||
    plan.operations.length > 200 ||
    plan.operations.some(
      (step) =>
        !valid(step?.column) ||
        (step.type === "remove_exact_duplicates" && step.column !== 0),
    )
  )
    throw Error("Choose a valid Formata 1.0 recipe.");
  return recipe;
}

function words(name: string): string[] {
  return (
    name
      .normalize("NFKC")
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .toLowerCase()
      .match(/[\p{L}\p{N}]+/gu) ?? []
  );
}

export function suggest(columns: string[], names: string[]) {
  const tokens = names.map(words);
  return columns.map((column) => {
    const exact = names.indexOf(column);
    if (exact >= 0) return exact;
    const source = words(column);
    if (!source.length) return -1;
    const scores = tokens.map((target) => {
      if (source.join("") === target.join("")) return 1;
      const shared = new Set(source.filter((word) => target.includes(word)));
      return (2 * shared.size) / (source.length + target.length);
    });
    const best = Math.max(...scores);
    return best >= 0.6 && scores.indexOf(best) === scores.lastIndexOf(best)
      ? scores.indexOf(best)
      : -1;
  });
}

export function remap(recipe: Recipe, targets: number[], width: number): Plan {
  if (
    targets.length !== recipe.columns.length ||
    new Set(targets).size !== targets.length ||
    targets.some((i) => !Number.isInteger(i) || i < 0 || i >= width)
  )
    throw Error("Resolve column conflicts before importing.");
  return {
    ...recipe.plan,
    protected: recipe.plan.protected.map((i) => targets[i]),
    operations: recipe.plan.operations.map((step) => ({
      ...step,
      column:
        step.type === "remove_exact_duplicates" ? 0 : targets[step.column],
    })),
  };
}
