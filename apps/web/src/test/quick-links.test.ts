import { expect, it } from "vitest";

import { FIELDS, n8nNode, sampleBody } from "@/features/quick-links";

it("el nodo de n8n es JSON pegable y envía los mismos campos que explica la pantalla", () => {
  const { nodes } = JSON.parse(n8nNode("https://racha.co/api/v1/hooks/rh_x/deal.won"));
  expect(nodes[0].parameters.url).toBe("https://racha.co/api/v1/hooks/rh_x/deal.won");
  const names = FIELDS.map(([name]) => name);
  for (const name of names) expect(nodes[0].parameters.jsonBody).toContain(`${name}: $json.${name}`);
  expect(Object.keys(JSON.parse(sampleBody()))).toEqual(names);
});
