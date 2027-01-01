import assert from "node:assert/strict";
import test from "node:test";
import { suggest, remap, readRecipe } from "../app/workspace/recipe.ts";

test("match reordered headers by name and unique shared words, never position", () => {
  assert.deepEqual(
    suggest(["Full Name", "ID", "Joined Date"], ["joined_date", "name", "ID"]),
    [1, 2, 0],
  );
  assert.deepEqual(
    suggest(["Name", "Phone"], ["First Name", "Last Name"]),
    [-1, -1],
  );
  assert.deepEqual(suggest(["ID", "id"], ["id", "ID"]), [1, 0]);
});

const recipe = {
  engine: "1.0",
  columns: ["Name", "ID"],
  plan: {
    protected: [1],
    operations: [
      { type: "trim_whitespace", column: 0 },
      { type: "remove_exact_duplicates", column: 0 },
    ],
  },
};
test("move protections and steps but keep duplicate removal dataset-wide", () => {
  const plan = remap(readRecipe(recipe), [1, 0], 2);
  assert.deepEqual(plan.protected, [0]);
  assert.deepEqual(
    plan.operations.map((s) => s.column),
    [1, 0],
  );
  assert.equal(recipe.plan.operations[0].column, 0);
});
test("reject unresolved, reused or invalid targets and malformed source indices", () => {
  for (const targets of [[-1, 1], [1, 1], [0, 2], [0]])
    assert.throws(() => remap(recipe, targets, 2));
  assert.throws(() =>
    readRecipe({ ...recipe, plan: { ...recipe.plan, protected: [2] } }),
  );
  assert.throws(() => readRecipe({ ...recipe, columns: ["a", "a"] }));
  assert.throws(() => readRecipe({ ...recipe, engine: "2.0" }));
});
