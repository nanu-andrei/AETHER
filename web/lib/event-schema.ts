import { z } from "zod";

z.config({ jitless: true });

export const RunEventSchema = z.object({
  seq: z.number().int().min(1),
  event_id: z.string(),
  project_id: z.string(),
  run_id: z.string(),
  type: z.string(),
  stage_id: z.string().nullable().optional(),
  schema_version: z.number().int().min(1),
  payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
  dedupe_key: z.string(),
});

export type RunEvent = z.infer<typeof RunEventSchema>;
