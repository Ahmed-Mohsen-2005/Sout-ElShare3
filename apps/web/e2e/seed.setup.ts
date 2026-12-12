import { test, expect } from "@playwright/test";
import { SAMPLE_BRIEF } from "./fixtures";

// Seeds one approved v1 demo run with its report on the rules engine (seed 7) when the database is empty.
// Once `python -m scripts.seed_demo --if-empty` exists (#101) the web server seeds instead and this finds a run.
test("seed the demo run", async ({ request }) => {
  test.setTimeout(120_000);
  const runs = await (await request.get("/api/runs")).json();
  if (runs.length) return;
  const st = await (await request.post("/api/v1/pipeline", { data: { text: SAMPLE_BRIEF } })).json();
  expect(st.status).toBe("awaiting_approval");
  expect((await request.post(`/api/v1/studies/${st.study_id}/approve`, { data: {} })).ok()).toBeTruthy();
  expect((await request.post(`/api/v1/pipeline/${st.study_id}/resume`, { data: { engine: "rules", seed: 7 } })).ok()).toBeTruthy();
  await expect.poll(async () => (await (await request.get(`/api/v1/pipeline/${st.study_id}`)).json()).status,
    { timeout: 100_000, intervals: [1000] }).toBe("completed");
});
