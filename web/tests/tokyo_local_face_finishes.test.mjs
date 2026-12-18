import test from "node:test";
import assert from "node:assert/strict";
import { localFaceMaskGLSL, TREE_TRUNK_FACES } from "../tokyo_material_finishes.js";

test("a visual instance inherits its default on unspecified faces", () => {
  assert.equal(localFaceMaskGLSL({default:"bark"}, "bark"), "true");
  assert.equal(localFaceMaskGLSL({default:"bark"}, "endGrain"), "false");
  assert.equal(localFaceMaskGLSL(TREE_TRUNK_FACES, "endGrain"),
    "(abs(vLocalPos.y) >= max(abs(vLocalPos.x), abs(vLocalPos.z)))");
});
test("a single override keeps opposite face distinct; misspelled selectors fail at author time", () => {
  assert.equal(localFaceMaskGLSL({default:"slate", east:"polish"}, "polish"),
    "(vLocalPos.x >= max(abs(vLocalPos.y), abs(vLocalPos.z)))");
  assert.throws(() => localFaceMaskGLSL({default:"wood", uup:"cut"}, "cut"), /uup/);
  assert.throws(() => localFaceMaskGLSL({up:"cut"}, "cut"), /default/);
});
